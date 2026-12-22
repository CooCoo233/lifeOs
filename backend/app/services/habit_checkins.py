"""One daily check-in result with independent, immutable sources.

V18 states: ``actual`` (really done), ``expected`` (预期， hollow default),
``missed`` (recorded miss) and ``skipped`` (planned exception). ``completed``
remains the source projection and is true exactly for ``actual``, so legacy
completed-based statistics count actual check-ins only. Future days may only
be marked ``skipped`` (or have that exception withdrawn back to
``expected``); past days cannot be changed into ``skipped``.
"""

from datetime import date, datetime
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.task_actions import TaskActionConflict, replay_task_action
from app.models import HabitCheckin, HabitCheckinSource
from app.services.checkin_progress import habit_progress, resolve_progress
from app.schemas.habit import AuditedCheckin, CheckinState
from app.services import habit_rules as rules
from app.services.audit import fingerprint, record_event
from app.services.transactions import api_write


def active_sources(db: Session, user_id: int, habit_id: str, day: date) -> list[HabitCheckinSource]:
    return list(db.scalars(select(HabitCheckinSource).where(
        HabitCheckinSource.user_id == user_id, HabitCheckinSource.habit_id == habit_id,
        HabitCheckinSource.checkin_date == day, HabitCheckinSource.released_by.is_(None),
    ).order_by(HabitCheckinSource.kind, HabitCheckinSource.source_event_id)))


def current_checkin(row: HabitCheckin | None, habit_id: str, day: date) -> dict:
    """Current server state for error bodies. A missing row has revision 0."""
    if row is None:
        return {"habitId": habit_id, "date": day.isoformat(), "completed": False,
                "state": None, "value": None, "revision": 0, "exists": False}
    payload = {
        "habitId": row.habit_id, "date": row.checkin_date.isoformat(),
        "completed": bool(row.completed), "state": row.state, "value": row.value,
        "exists": True,
    }
    if hasattr(row, "revision"):
        payload["revision"] = row.revision
    else:
        payload["revision"] = None
    return payload


def checkin_row(db: Session, user_id: int, habit_id: str, day: date, now: datetime) -> HabitCheckin:
    row = db.get(HabitCheckin, (habit_id, day))
    if row is None:
        row = HabitCheckin(habit_id=habit_id, user_id=user_id, checkin_date=day, completed=False,
                           state="missed", created_at=now, updated_at=now)
        db.add(row)
        db.flush()
    return row


def _refresh_projection(db: Session, row: HabitCheckin, now: datetime) -> None:
    was_completed = row.completed
    db.flush()
    db.refresh(row)
    if row.completed != was_completed:
        row.updated_at = now
        db.flush()


def add_source(
    db: Session, row: HabitCheckin, event_id: str, kind: Literal["task", "manual"], effect: str, now: datetime,
) -> None:
    db.add(HabitCheckinSource(source_event_id=event_id, habit_id=row.habit_id, checkin_date=row.checkin_date,
                              user_id=row.user_id, kind=kind, effect=effect))
    _refresh_projection(db, row, now)
    if row.completed and row.state != "actual":
        row.state = "actual"
        row.updated_at = now
        db.flush()


def release_sources(
    db: Session, row: HabitCheckin, sources: list[HabitCheckinSource], event_id: str, now: datetime,
) -> None:
    for source in sources:
        source.released_by = event_id
    _refresh_projection(db, row, now)
    # A caller that already set expected/skipped keeps it; a plain cancel of an
    # actual check-in becomes a recorded miss.
    if not row.completed and row.state == "actual":
        row.state = "missed"
        row.updated_at = now
        db.flush()


def manual_checkin(
    db: Session, user_id: int, habit_id: str, day: date, completed: bool, *,
    operation_id: str | None = None, state: CheckinState | None = None,
    value: float | None = None, value_set: bool = False, completed_sent: bool | None = None,
) -> tuple[HabitCheckin | None, dict | None]:
    """Legacy clients send {completed}; v18 clients may add state/value."""
    target: CheckinState = state or ("actual" if completed else "missed")
    if completed_sent is None:
        completed_sent = state is None
    with api_write(db):
        # Keep the pre-v18 fingerprint for legacy bodies so old receipts replay.
        request_hash = (
            fingerprint("manual_checkin", habit_id, day.isoformat(), completed)
            if state is None and not value_set
            else fingerprint("manual_checkin", habit_id, day.isoformat(), completed,
                             target, value if value_set else "unset")
        )
        if operation_id is not None:
            try:
                replay = replay_task_action(db, user_id, operation_id, request_hash)
            except TaskActionConflict as exc:
                raise HTTPException(409, str(exc)) from None
            if replay is not None:
                return None, replay
        rules.owned_habit(db, user_id, habit_id)
        now = rules.utc_now()
        today = rules.business_day(now)
        if day < rules.restored_on(db, user_id, habit_id).get(habit_id, date.min):
            raise HTTPException(422, "不能在习惯恢复前补记打卡")
        rule = rules.rule_on(rules.habit_rules(db, habit_id), day)
        if rule is None or rule.status != "active":
            raise HTTPException(422, "该日期没有已启用的习惯规则")
        existing = db.get(HabitCheckin, (habit_id, day))
        if day > today:
            # Future: only a planned exception, or withdrawing it to expected.
            withdrawing = existing is not None and existing.state == "skipped" and target == "expected"
            legacy_withdraw = state is None and not completed and existing is not None \
                and existing.state == "skipped"
            if legacy_withdraw:
                target, withdrawing = "expected", True
            if target != "skipped" and not withdrawing:
                raise HTTPException(422, "未来日期只允许设置跳过（计划例外）")
            if value_set and value is not None:
                raise HTTPException(422, "未来日期不能记录数值")
        elif day < today and target == "skipped":
            raise HTTPException(422, "过去日期不能改成跳过")
        existing_before = db.get(HabitCheckin, (habit_id, day))
        profile = habit_progress(db, user_id, habit_id)
        if day <= today and profile.kind != "one_step":
            snapshot = current_checkin(existing_before, habit_id, day)
            target, value, value_set = resolve_progress(
                db, user_id, habit_id, day, profile,
                completed=completed, completed_sent=completed_sent, state=state,
                value=value, value_set=value_set,
                current_completed=bool(existing_before.completed) if existing_before is not None else False,
                current_value=existing_before.value if existing_before is not None else None,
                current=snapshot,
            )
        row = checkin_row(db, user_id, habit_id, day, now)
        current = active_sources(db, user_id, habit_id, day)
        add_manual = target == "actual" and not any(source.kind == "manual" for source in current)
        cancel = target != "actual" and bool(current)
        changed = row.state != target or (value_set and row.value != value)
        if add_manual or cancel or changed or operation_id is not None:
            event_id = operation_id or str(uuid4())
            effect = "supported" if row.completed else "generated"
            if add_manual:
                # Predict the frozen projection. The source trigger applies it when the row is inserted.
                projected = [{"source_event_id": s.source_event_id, "kind": s.kind, "effect": s.effect}
                             for s in current]
                projected.append({"source_event_id": event_id, "kind": "manual", "effect": effect})
            else:
                projected = ([{"source_event_id": s.source_event_id, "kind": s.kind, "effect": s.effect}
                              for s in current] if target == "actual" else [])
            projected.sort(key=lambda source: (source["kind"], source["source_event_id"]))
            after = AuditedCheckin.model_validate(row).model_dump(mode="json", by_alias=True)
            after["completed"] = target == "actual"
            after["state"] = target
            if value_set:
                after["value"] = value
            if row.completed != (target == "actual") or changed:
                after["updated_at"] = now.isoformat().replace("+00:00", "Z")
            result = {"operation_id": event_id, "business_date": day.isoformat(), "checkin": after,
                      "sources": projected, "released_source_ids": [s.source_event_id for s in current] if cancel else []}
            record_event(
                db, user_id, "habit.checkin" if target == "actual" else "habit.cancel",
                "habit", habit_id, day, now,
                {"completed": row.completed, "state": row.state, "value": row.value},
                {"completed": target == "actual", "state": target,
                 "value": value if value_set else row.value,
                 "manual_source_created": add_manual},
                result, operation_id=event_id, request_hash=request_hash,
            )
            if changed:
                row.state = target
                if value_set:
                    row.value = value
                row.updated_at = now
                db.flush()
            if add_manual:
                add_source(db, row, event_id, "manual", effect, now)
            elif cancel:
                release_sources(db, row, current, event_id, now)
        else:
            result = None
        db.expunge(row)
        return row, result
