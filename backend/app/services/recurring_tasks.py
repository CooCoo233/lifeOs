"""Transactional recurring templates. Every execution is an existing Task."""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from json import dumps, loads
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.orm import Session

from app.db.task_actions import apply_task_action
from app.db.task_entities_v11 import epoch_microseconds
from app.models import AuditEvent, Task, TaskOccurrence, TaskTemplate, TaskTemplateRevision
from app.schemas.recurrence import GenerateOccurrences, TemplateCreate, TemplateEdit
from app.core.business_time import business_day, utc_now
from app.services.audit import RULE_FIELDS, TASK_FIELDS, template_state
from app.services.transactions import api_write
from app.services.recurrence_calendar import Slot, recurrence_slot


_RULE_EVENTS = {"create", "edit"}
_logger = logging.getLogger(__name__)


def _template(db: Session, user_id: int, template_id: str, *, include_deleted: bool = False) -> TaskTemplate:
    row = db.scalar(select(TaskTemplate).where(TaskTemplate.id == template_id, TaskTemplate.user_id == user_id))
    if row is None or (row.deleted_at is not None and not include_deleted):
        raise HTTPException(404, "周期模板不存在")
    return row


def _template_resource(template: TaskTemplate) -> dict:
    return {"id": template.id, "revision": template.revision, **template_state(template)}


def _history(db: Session, template: TaskTemplate, through: date | None = None) -> list[TaskTemplateRevision]:
    query = select(TaskTemplateRevision).where(
        TaskTemplateRevision.template_id == template.id,
        TaskTemplateRevision.user_id == template.user_id,
    )
    if through is not None:
        query = query.where(TaskTemplateRevision.effective_on <= through.isoformat())
    return list(db.scalars(query.order_by(TaskTemplateRevision.revision.desc())))


def record_template_revision(db: Session, template: TaskTemplate, event: str, effective_on: date, now: datetime) -> None:
    db.add(TaskTemplateRevision(
        user_id=template.user_id, template_id=template.id, revision=template.revision, event=event,
        effective_on=effective_on.isoformat(), recorded_at=epoch_microseconds(now),
        snapshot=dumps(template_state(template), ensure_ascii=False),
    ))
    db.flush()


def _rows(db: Session, template: TaskTemplate, *conditions: ColumnElement[bool]) -> list[tuple[TaskOccurrence, Task]]:
    return [tuple(row) for row in db.execute(select(TaskOccurrence, Task).join(
        Task, (TaskOccurrence.task_id == Task.id) & (TaskOccurrence.user_id == Task.user_id),
    ).where(TaskOccurrence.template_id == template.id, TaskOccurrence.user_id == template.user_id,
            *conditions))]


def _occurrence_resource(occurrence: TaskOccurrence, task: Task) -> dict:
    return {
        "task_id": task.id, "template_id": occurrence.template_id, "slot_key": occurrence.slot_key,
        "template_revision": occurrence.template_revision, "rule_snapshot": loads(occurrence.rule_snapshot),
        "instance_overridden": bool(occurrence.instance_overridden), "revision": task.revision,
        "life": task.life, "outcome": task.outcome, "scheduled_date": task.scheduled_date,
        "due": task.due, "completed_at": task.completed_at, "deleted_at": task.deleted_at,
        **{field: getattr(task, field) for field in TASK_FIELDS},
    }


def _snapshot(rule: dict, slot: Slot) -> str:
    assert slot.day is not None
    return dumps({**{key: rule[key] for key in RULE_FIELDS}, "slot_key": slot.key,
                  "slot_date": slot.day.isoformat(), "period_start": slot.start.isoformat(),
                  "period_end": slot.end.isoformat()}, ensure_ascii=False)


def _retired_periods(db: Session, template: TaskTemplate, *conditions: ColumnElement[bool]) -> list[dict]:
    return [loads(value)["occurrence"] for value in db.scalars(select(AuditEvent.result_json).where(
        AuditEvent.user_id == template.user_id, AuditEvent.event_type == "entity.purge",
        func.json_extract(AuditEvent.result_json, "$.occurrence.template_id") == template.id,
        *conditions,
    ))]


def mark_instance_override(db: Session, task: Task) -> None:
    """Protect actual edits made through the existing Task API too."""
    occurrence = db.get(TaskOccurrence, task.id)
    if occurrence is not None:
        occurrence.instance_overridden = 1


def list_templates(db: Session, user_id: int) -> list[dict]:
    return [_template_resource(row) for row in db.scalars(select(TaskTemplate).where(
        TaskTemplate.user_id == user_id, TaskTemplate.deleted_at.is_(None),
    ).order_by(TaskTemplate.anchor_date, TaskTemplate.id))]


def get_template(db: Session,user_id: int,template_id: str) -> dict:
    return _template_resource(_template(db,user_id,template_id))


def list_occurrences(db: Session, user_id: int, template_id: str) -> list[dict]:
    rows = _rows(db, _template(db, user_id, template_id, include_deleted=True))
    return sorted((_occurrence_resource(occurrence, task) for occurrence, task in rows),
                  key=lambda row: (row["rule_snapshot"]["slot_date"], row["task_id"]))


def _generate(
    db: Session, template: TaskTemplate, start: date, end: date, now: datetime,
) -> dict:
    history = [(row, loads(row.snapshot)) for row in _history(db, template, end)]
    candidates = []
    for ordinal in range(start.toordinal(), end.toordinal() + 1):
        day = date.fromordinal(ordinal)
        on = day.isoformat()
        definition = next(((row, rule) for row, rule in history
                           if row.effective_on <= on and row.event in _RULE_EVENTS), None)
        if definition is None:
            continue
        revision, rule = definition
        anchor = date.fromisoformat(rule["anchor_date"])
        slot = recurrence_slot(rule["frequency"], anchor, day)
        if slot.day == day and day >= anchor and (rule["end_date"] is None or on <= rule["end_date"]):
            candidates.append((on, revision, rule, slot))

    def in_window(payload, slot_key):
        nominal = func.json_extract(payload, "$.slot_date").between(start.isoformat(), end.isoformat())
        if not candidates:
            return nominal
        return or_(
            nominal, slot_key.in_([slot.key for _, _, _, slot in candidates]),
            and_(func.json_extract(payload, "$.period_start") <= latest,
                 func.json_extract(payload, "$.period_end") >= earliest),
        )

    if candidates:
        earliest = min(slot.start.isoformat() for _, _, _, slot in candidates)
        latest = max(slot.end.isoformat() for _, _, _, slot in candidates)
    allocated = {occ.slot_key: (occ, task) for occ, task in _rows(
        db, template, in_window(TaskOccurrence.rule_snapshot, TaskOccurrence.slot_key),
    )}
    periods = [loads(occ.rule_snapshot) for occ, _ in allocated.values()]
    retired_payload = func.json_extract(AuditEvent.result_json, "$.occurrence")
    retired = _retired_periods(db, template, in_window(retired_payload, func.json_extract(retired_payload, "$.slot_key")))
    retired_keys = {period["slot_key"] for period in retired}
    periods.extend(retired)
    matches, created, returned = [], [], set()
    for occ, task in allocated.values():
        nominal = date.fromisoformat(loads(occ.rule_snapshot)["slot_date"])
        if start <= nominal <= end:
            matches.append(_occurrence_resource(occ, task))
            returned.add(task.id)
    # A manual request may include past active days but never fills a paused interval.
    for on, revision, rule, slot in candidates:
        if slot.key in retired_keys:
            continue
        if slot.key in allocated:
            occ, task = allocated[slot.key]
        else:
            lifecycle = next((state for row, state in history
                              if row.effective_on <= on and row.event != "edit"), None)
            if (template.state != "active" or template.deleted_at is not None or lifecycle is None
                    or lifecycle["state"] != "active" or lifecycle["deleted_at"] is not None):
                continue
            if any(period["frequency"] != rule["frequency"] and period["period_start"] <= slot.end.isoformat()
                   and period["period_end"] >= slot.start.isoformat() for period in periods):
                continue
            task = Task(user_id=template.user_id, scheduled_date=on, created_at=now, updated_at=now,
                        **{field: rule[field] for field in TASK_FIELDS})
            db.add(task)
            db.flush()
            occ = TaskOccurrence(user_id=template.user_id, task_id=task.id, template_id=template.id,
                                 slot_key=slot.key, template_revision=revision.revision,
                                 rule_snapshot=_snapshot(rule, slot))
            db.add(occ)
            db.flush()
            allocated[slot.key] = (occ, task)
            periods.append(loads(occ.rule_snapshot))
            created.append(task.id)
        if task.id not in returned:
            matches.append(_occurrence_resource(occ, task))
            returned.add(task.id)
    matches.sort(key=lambda row: (row["rule_snapshot"]["slot_date"], row["task_id"]))
    return {"occurrences": matches, "created_task_ids": created}


def build_create_template(db: Session, user_id: int, data: TemplateCreate) -> dict:
    now = utc_now()
    today = business_day(now)
    row = TaskTemplate(user_id=user_id, **data.model_dump(mode="json"))
    db.add(row)
    db.flush()
    record_template_revision(db, row, "create", today, now)
    _generate(db, row, today, today, now)
    return _template_resource(row)


def build_generate_occurrences(db: Session, user_id: int, template_id: str, data: GenerateOccurrences) -> dict:
    row = _template(db, user_id, template_id)
    now = utc_now()
    today = business_day(now)
    start = data.start_date or today
    end = data.end_date or start
    if not 0 <= (end - start).days <= 365:
        raise HTTPException(422, "生成区间须为正向且最多包含 366 天")
    return _generate(db, row, start, end, now)


def _set_state(db: Session, row: TaskTemplate, target: str, now: datetime) -> dict:
    today = business_day(now)
    if row.state != target:
        row.state = target
        row.revision += 1
        event = {"active": "resume", "paused": "pause", "archived": "archive"}[target]
        record_template_revision(db, row, event, today + timedelta(days=1) if target == "active" else today, now)
    return _template_resource(row)


def _edit_result(row: TaskTemplate, modified: list[str], preserved: list[str], **details: object) -> dict:
    return {"template": _template_resource(row), "modified_task_ids": modified, "preserved_task_ids": preserved,
            "modified_count": len(modified), "preserved_count": len(preserved), **details}


def edit_template(db: Session, user_id: int, template_id: str, edit: TemplateEdit) -> dict:
    with api_write(db):
        row = _template(db, user_id, template_id)
        if row.revision != edit.expected_revision:
            raise HTTPException(409, "周期模板版本已改变")
        now = utc_now()
        today = business_day(now)
        changes = edit.model_dump(exclude_unset=True, exclude={
            "scope", "expected_revision", "boundary_task_id", "expected_task_revision",
        })
        if "state" in changes:
            return _set_state(db, row, changes["state"], now)
        rows = _rows(db, row)
        boundary = next(((occ, task) for occ, task in rows if occ.task_id == edit.boundary_task_id), None)
        if edit.boundary_task_id is not None and boundary is None:
            raise HTTPException(404, "边界执行不存在")
        if edit.scope == "current":
            occ, task = boundary
            if task.deleted_at is not None:
                raise HTTPException(404, "执行已软删除")
            if edit.expected_task_revision is not None and task.revision != edit.expected_task_revision:
                raise HTTPException(409,"周期执行版本已改变")
            if "scheduled_date" in changes and changes["scheduled_date"] is not None:
                changes["scheduled_date"] = changes["scheduled_date"].isoformat()
            changed = any(getattr(task, key) != value for key, value in changes.items())
            if changed:
                for field, value in changes.items():
                    setattr(task, field, value)
                occ.instance_overridden = 1
                task.revision += 1
                task.updated_at = now
            return _edit_result(row, [task.id] if changed else [], [] if changed else [task.id],
                                occurrence=_occurrence_resource(occ, task))

        for name in ("anchor_date", "end_date"):
            if name in changes and changes[name] is not None:
                changes[name] = changes[name].isoformat()
        if not any(getattr(row, field) != value for field, value in changes.items()):
            return _edit_result(row, [], sorted(task.id for _, task in rows))
        updated_rule = {**template_state(row), **changes}
        if updated_rule["end_date"] is not None and updated_rule["end_date"] < updated_rule["anchor_date"]:
            raise HTTPException(422, "结束日不能早于锚点")
        boundary_day = date.fromisoformat(loads(boundary[0].rule_snapshot)["slot_date"]) if boundary else today
        effective_on = max(today, boundary_day)
        current_rule = next(
            item for item in _history(db, row)
            if item.event in _RULE_EVENTS and item.effective_on <= effective_on.isoformat()
        )
        periods = [loads(occ.rule_snapshot) for occ, _ in rows] + _retired_periods(db,row)
        if updated_rule["frequency"] != loads(current_rule.snapshot)["frequency"] and periods:
            last_slot_end = max(date.fromisoformat(period["period_end"]) for period in periods)
            if last_slot_end == date.max:
                raise HTTPException(409, "已有周期槽延伸到支持的最后日期")
            effective_on = max(effective_on, last_slot_end + timedelta(days=1))
        for field, value in changes.items():
            setattr(row, field, value)
        row.revision += 1
        record_template_revision(db, row, "edit", effective_on, now)
        modified = _sync_future(db, row, rows, today, effective_on, now) if edit.scope != "future" else set()
        if effective_on == today and row.state == "active":
            _generate(db, row, today, today, now)
        return _edit_result(row, sorted(modified), sorted(task.id for _, task in rows if task.id not in modified),
                            effective_on=effective_on)


def _sync_future(
    db: Session, row: TaskTemplate, rows: list[tuple[TaskOccurrence, Task]], today: date,
    effective_on: date, now: datetime,
) -> set[str]:
    rule = template_state(row)
    anchor = date.fromisoformat(row.anchor_date)
    previously_completed = set(db.scalars(select(AuditEvent.subject_key).where(
        AuditEvent.user_id == row.user_id, AuditEvent.event_type == "task.complete",
        exists(select(1).where(TaskOccurrence.task_id == AuditEvent.subject_key,
                               TaskOccurrence.template_id == row.id)),
    )))
    updated = set()
    for occ, task in rows:
        old = loads(occ.rule_snapshot)
        if (task.deleted_at is not None or task.life != "not_started" or task.outcome != "open"
                or occ.instance_overridden or task.id in previously_completed or task.scheduled_date is None
                or task.scheduled_date <= today.isoformat() or old["slot_date"] < effective_on.isoformat()):
            continue
        slot = recurrence_slot(row.frequency, anchor, date.fromisoformat(old["slot_date"]))
        if (slot.key != occ.slot_key or slot.day is None or slot.day <= today or slot.day < max(anchor, effective_on)
                or (row.end_date is not None and slot.day.isoformat() > row.end_date)):
            continue
        for field in TASK_FIELDS:
            setattr(task, field, rule[field])
        task.scheduled_date = slot.day.isoformat()
        task.updated_at = now
        task.revision += 1
        occ.template_revision = row.revision
        occ.rule_snapshot = _snapshot(rule, slot)
        updated.add(task.id)
    return updated


def trash_template(db: Session, user_id: int, template_id: str) -> None:
    with api_write(db):
        row = _template(db, user_id, template_id)
        now = utc_now()
        today = business_day(now)
        row.deleted_at = epoch_microseconds(now)
        row.revision += 1
        record_template_revision(db, row, "delete", today, now)


def trash_occurrence(db: Session, user_id: int, task_id: str) -> None:
    with api_write(db):
        task = db.scalar(select(Task).join(
            TaskOccurrence, (TaskOccurrence.task_id == Task.id) & (TaskOccurrence.user_id == Task.user_id),
        ).where(Task.user_id == user_id, Task.id == task_id))
        if task is None or task.deleted_at is not None:
            raise HTTPException(404, "周期执行不存在")
        apply_task_action(db, task, "soft-delete", operation_id=str(uuid4()),
                          expected_revision=task.revision, now=utc_now())


class RecurrenceBatchError(RuntimeError):
    """All templates were attempted, but at least one needs a same-day retry."""


def generate_due_templates(session_factory: Callable[[], Session], now: datetime) -> int:
    """Generate today's eligible slots, rechecking each owner and template under its own lock."""
    today = business_day(now)
    with session_factory() as db:
        ids = db.execute(select(TaskTemplate.id, TaskTemplate.user_id).where(
            TaskTemplate.state == "active", TaskTemplate.deleted_at.is_(None),
        )).all()
    count = failures = 0
    for template_id, user_id in ids:
        try:
            with session_factory() as db, api_write(db):
                template = db.scalar(select(TaskTemplate).where(
                    TaskTemplate.id == template_id, TaskTemplate.user_id == user_id,
                    TaskTemplate.state == "active", TaskTemplate.deleted_at.is_(None),
                ))
                created = len(_generate(db, template, today, today, now)["created_task_ids"]) if template else 0
        except Exception as error:
            failures += 1
            _logger.warning("单个周期模板生成失败（%s）", type(error).__name__)
        else:
            count += created
    if failures:
        # The scheduler will retry this day. Already committed slots remain idempotent.
        raise RecurrenceBatchError(f"{failures} 个周期模板待重试")
    return count
