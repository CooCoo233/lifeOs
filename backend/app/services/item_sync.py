"""V18 simulator sync: item settings, settings-level conversion, thresholds.

Entity kinds map to the simulator's child items: ``habit`` -> ``habits``,
``plan`` -> legacy daily ``plans``, ``task`` -> ``tasks``. Long-term plans
(``project_plans``) and goals are parents, referenced by the logical foreign
keys ``longterm_id`` / ``goal_id``.

Conversion is settings-level only: the entity row, its history and its
check-ins stay in the original table. ``entity_migrated`` is always False so
clients cannot mistake this for a real entity migration.
"""

from datetime import UTC, date
from json import loads

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import utc_now
from app.models import Goal, Habit, HabitCheckin, ItemSettings, Plan, PlanPhase, ProjectPlan, Task
from app.schemas.item_sync import ItemSettingsUpdate
from app.services.entities import owned_entity
from app.services.transactions import api_write

_MODELS = {"habit": Habit, "plan": Plan, "task": Task}
_CONVERT_NOTE = (
    "仅设置层转换：item_settings.item_kind 已更新且设置跟随，"
    "实体行与历史仍保留在原表，未做实体表迁移。"
)


def _entity_kind(db: Session, owner: int, item_id: str) -> str | None:
    for kind, model in _MODELS.items():
        found = db.scalar(select(model.id).where(
            model.id == item_id, model.user_id == owner, model.deleted_at.is_(None),
        ))
        if found is not None:
            return kind
    return None


def _resolve(db: Session, owner: int, path_kind: str, item_id: str) -> tuple[str, ItemSettings | None]:
    """Return (entity table kind, settings row) or raise 404 without leaking."""
    settings = db.get(ItemSettings, item_id)
    if settings is not None and settings.user_id != owner:
        raise HTTPException(404, "资源不存在")
    entity_kind = _entity_kind(db, owner, item_id)
    if entity_kind is None:
        raise HTTPException(404, "资源不存在")
    if settings is None and entity_kind != path_kind:
        raise HTTPException(404, "资源不存在")
    if settings is not None and path_kind not in (settings.item_kind, entity_kind):
        raise HTTPException(404, "资源不存在")
    return entity_kind, settings


def settings_resource(item_id: str, entity_kind: str, settings: ItemSettings | None) -> dict:
    if settings is None:
        return {
            "item_id": item_id, "item_kind": entity_kind, "expectation_kind": "manual",
            "expectation_from": None, "expectation_until": None, "daily_target": None,
            "unit": None, "multi": False, "goal_id": None, "longterm_id": None,
            "frequency": {"type": "daily", "count": 1, "interval_days": None},
            "habit_type": "one_step",
            "updated_at": None, "persisted": False,
        }
    return {
        "item_id": settings.item_id, "item_kind": settings.item_kind,
        "expectation_kind": settings.expectation_kind,
        "expectation_from": settings.expectation_from,
        "expectation_until": settings.expectation_until,
        "daily_target": settings.daily_target, "unit": settings.unit,
        "multi": bool(settings.multi), "goal_id": settings.goal_id,
        "longterm_id": settings.longterm_id,
        "frequency": {
            "type": settings.frequency_type,
            "count": 1 if settings.frequency_type == "interval" else settings.frequency_value,
            "interval_days": settings.frequency_value
            if settings.frequency_type == "interval" else None,
        },
        "habit_type": settings.habit_type,
        "updated_at": (settings.updated_at.replace(tzinfo=UTC)
                       if settings.updated_at is not None and settings.updated_at.tzinfo is None
                       else settings.updated_at),
        "persisted": True,
    }


def get_settings(db: Session, owner: int, kind: str, item_id: str) -> dict:
    entity_kind, settings = _resolve(db, owner, kind, item_id)
    return settings_resource(item_id, entity_kind, settings)


def _owned_parent(db: Session, owner: int, model, key: str | None, label: str) -> None:
    if key is not None and db.scalar(select(model.id).where(
        model.id == key, model.user_id == owner, model.deleted_at.is_(None),
    )) is None:
        raise HTTPException(404, label)


def put_settings(db: Session, owner: int, kind: str, item_id: str, data: ItemSettingsUpdate) -> dict:
    with api_write(db):
        entity_kind, settings = _resolve(db, owner, kind, item_id)
        _owned_parent(db, owner, Goal, data.goal_id, "目标不存在")
        _owned_parent(db, owner, ProjectPlan, data.longterm_id, "长期计划不存在")
        values = data.model_dump(mode="json")
        values["multi"] = int(values["multi"])
        frequency = values.pop("frequency")
        values["frequency_type"] = frequency["type"]
        values["frequency_value"] = (
            frequency["interval_days"] if frequency["type"] == "interval" else frequency["count"]
        )
        if settings is None:
            settings = ItemSettings(item_id=item_id, user_id=owner, item_kind=entity_kind)
            db.add(settings)
        for field, value in values.items():
            setattr(settings, field, value)
        settings.updated_at = utc_now()
        db.flush()
        return settings_resource(item_id, entity_kind, settings)


def convert_item(db: Session, owner: int, kind: str, item_id: str, target_kind: str) -> dict:
    with api_write(db):
        entity_kind, settings = _resolve(db, owner, kind, item_id)
        from_kind = settings.item_kind if settings is not None else entity_kind
        if settings is None:
            settings = ItemSettings(item_id=item_id, user_id=owner, item_kind=target_kind,
                                    updated_at=utc_now())
            db.add(settings)
        elif settings.item_kind != target_kind:
            settings.item_kind = target_kind
            settings.updated_at = utc_now()
        db.flush()
        return {
            "item_id": item_id, "from_kind": from_kind, "to_kind": target_kind,
            "entity_migrated": False, "note": _CONVERT_NOTE,
            "settings": settings_resource(item_id, entity_kind, settings),
        }


def _sources(row) -> list[dict]:
    if not row.threshold_sources:
        return []
    try:
        parsed = loads(row.threshold_sources)
    except ValueError:
        return []
    return [item for item in parsed if isinstance(item, dict)] if isinstance(parsed, list) else []


def threshold_progress(db: Session, owner: int, collection: str, key: str) -> dict:
    """Cumulative progress from actual check-ins only; expected never counts.

    ``count`` counts actual days; ``sum`` adds each source's ``amount_per``
    per actual day when set, otherwise the recorded check-in ``value``
    (a missing value contributes 0). Plan/task sources have no check-in
    history in this schema version and contribute 0, reported in ``note``.
    ``include_history=false`` counts from ``threshold_since`` when stored,
    else the phase start / goal start as the documented fallback window.
    """
    row = owned_entity(db, owner, collection, key, include_deleted=False)
    if row.include_history:
        window_from = None
    elif row.threshold_since:
        window_from = date.fromisoformat(row.threshold_since)
    elif isinstance(row, PlanPhase):
        window_from = date.fromisoformat(row.start_date)
    else:
        goal = db.get(Goal, row.goal_id)
        window_from = date.fromisoformat(goal.start_date) if goal is not None else None

    breakdown, unsupported = [], False
    for source in _sources(row):
        kind, source_id = source.get("kind"), source.get("id")
        count, total = 0, 0.0
        if kind == "habit" and isinstance(source_id, str):
            query = select(func.count(), func.coalesce(func.sum(HabitCheckin.value), 0.0)).where(
                HabitCheckin.user_id == owner, HabitCheckin.habit_id == source_id,
                HabitCheckin.state == "actual", HabitCheckin.completed.is_(True),
            )
            if window_from is not None:
                query = query.where(HabitCheckin.checkin_date >= window_from)
            count, recorded = db.execute(query).one()
            amount_per = source.get("amount_per")
            total = float(amount_per) * count if isinstance(amount_per, (int, float)) else float(recorded)
        else:
            unsupported = True
        current = float(count) if row.threshold_kind != "sum" else total
        breakdown.append({"kind": kind, "id": source_id, "count": count,
                          "total": total, "current": current})

    current = sum(item["current"] for item in breakdown)
    target = row.threshold_value
    return {
        "id": row.id, "threshold_kind": row.threshold_kind, "threshold_value": target,
        "threshold_unit": row.threshold_unit, "threshold_since": row.threshold_since,
        "include_history": bool(row.include_history), "manual_done": bool(row.manual_done),
        "window_from": window_from.isoformat() if window_from else None, "current": current, "target": target,
        "reached": bool(row.manual_done) or (target is not None and current >= target),
        "sources": breakdown,
        "note": "plan/task 来源暂无打卡历史，未计入累计；expected 不计入。" if unsupported else None,
    }
