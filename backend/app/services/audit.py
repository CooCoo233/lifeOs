"""Immutable operation receipts and the shared audit state projection."""

from datetime import date, datetime
from hashlib import sha256
from json import dumps
from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.history_v14 import _WATCH
from app.db.task_entities_v11 import epoch_microseconds
from app.models import AuditEvent, Task, TaskTemplate


def fingerprint(*values: object) -> str:
    return sha256(dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def record_event(
    db: Session, user_id: int, event_type: str, kind: str, subject: str, day: date, now: datetime,
    before: dict | None, after: dict, result: dict, *, operation_id: str | None = None, request_hash: str | None = None,
    actor_kind: str = "user",
) -> str:
    operation_id = operation_id or str(uuid4())
    db.add(AuditEvent(
        id=operation_id, user_id=user_id, event_type=event_type, subject_kind=kind, subject_key=subject,
        business_date=day.isoformat(), recorded_at=epoch_microseconds(now), actor_kind=actor_kind,
        request_hash=request_hash or fingerprint(event_type, subject, day.isoformat(), after),
        result_json=dumps(result), before_json=dumps(before) if before is not None else None, after_json=dumps(after),
    ))
    db.flush()
    return operation_id


TASK_FIELDS = ("title", "description", "note", "priority")
RULE_FIELDS = (*TASK_FIELDS, "frequency", "anchor_date", "end_date")


def template_state(template: TaskTemplate) -> dict:
    return {field: getattr(template, field) for field in (*RULE_FIELDS, "state", "deleted_at")}


def _value(value):
    return value.isoformat() if isinstance(value, date) else value


def snapshot_entity(row) -> dict:
    # Keep the established v14 field projection for old audit consumers and receipts.
    fields = _WATCH.get(row.__tablename__)
    if fields is None:
        return {"id": row.id, "revision": row.revision, **template_state(row)}
    result = {field: _value(getattr(row, field)) for field in fields}
    if isinstance(row, Task):
        result.update(completed_at=row.completed_at, completion_time_known=bool(row.completion_time_known))
    return {**result, "revision": row.revision}
