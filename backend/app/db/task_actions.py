"""Transactional Task state changes and operation receipts."""

from datetime import UTC, datetime
from hashlib import sha256
from json import dumps, loads
from typing import Any, Literal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.portability_v16 import is_imported_event
from app.db.task_entities_v11 import epoch_microseconds
from app.core.business_time import as_utc, business_day, utc_now
from app.models.task import AuditEvent, Task


TaskAction = Literal["complete", "reopen", "skip", "restore-skip", "soft-delete", "restore-from-trash"]


class TaskActionConflict(ValueError):
    """The action no longer matches its operation ID, revision, or target state."""


def task_request_hash(
    task_id: str, action: TaskAction, expected_revision: int, target_event_id: str | None = None,
    restored_life: str | None = None, habit_ids: tuple[str, ...] | None = None, *,
    occurrence_restore: bool = False, new_name: str | None = None,
) -> str:
    values = [task_id, action, expected_revision, target_event_id, restored_life]
    if new_name:
        values.append(new_name)
    if occurrence_restore:
        values.append("occurrences")
    if habit_ids is not None:
        values.append(habit_ids)
    return sha256(dumps(values, separators=(",", ":")).encode()).hexdigest()


def replay_task_action(db: Session, user_id: int, operation_id: str, request_hash: str) -> dict[str, Any] | None:
    previous = db.get(AuditEvent, operation_id)
    if previous is None:
        return None
    if previous.user_id != user_id or previous.request_hash != request_hash or is_imported_event(db, operation_id):
        raise TaskActionConflict("操作 ID 已使用。")
    return loads(previous.result_json)


def apply_legacy_status(
    db: Session, task: Task, status: Literal["todo", "doing", "done"], *, now: datetime,
) -> None:
    """Current v1 tasks API: map todo/doing/done onto life/outcome inside the caller's write transaction."""
    if task.status is None or task.deleted_at is not None:
        raise TaskActionConflict("此任务需要新版客户端处理。")
    if status == task.status:
        return
    if status == "done":
        apply_task_action(db, task, "complete", operation_id=str(uuid4()), expected_revision=task.revision, now=now)
        return
    life = "not_started" if status == "todo" else "in_progress"
    if task.outcome == "completed":
        apply_task_action(
            db, task, "reopen", operation_id=str(uuid4()), expected_revision=task.revision,
            target_event_id=task.current_completion_id, restored_life=life, now=now,
        )
    else:
        task.life = life
        task.revision += 1


def _state(task: Task) -> dict[str, Any]:
    return {
        "title": task.title,
        "life": task.life,
        "outcome": task.outcome,
        "revision": task.revision,
        "due": task.due.isoformat() if task.due is not None else None,
        "scheduled_date": task.scheduled_date,
        "completed_at": task.completed_at,
        "completion_time_known": task.completion_time_known,
        "current_completion_id": task.current_completion_id,
        "deleted_at": task.deleted_at,
    }


def apply_task_action(
    db: Session, task: Task, action: TaskAction, *, operation_id: str, expected_revision: int,
    target_event_id: str | None = None, restored_life: Literal["not_started", "in_progress"] | None = None,
    now: datetime | None = None, occurrence_restore: bool = False,
    habit_ids: tuple[str, ...] | None = None, habit_results: list[dict[str, Any]] | None = None,
    new_name: str | None = None,
) -> dict[str, Any]:
    """Write one action and its audit evidence. The caller owns BEGIN IMMEDIATE and commit."""
    request_hash = task_request_hash(task.id, action, expected_revision, target_event_id, restored_life, habit_ids,
                                     occurrence_restore=occurrence_restore, new_name=new_name)
    previous = replay_task_action(db, task.user_id, operation_id, request_hash)
    if previous is not None:
        return previous
    if task.revision != expected_revision:
        raise TaskActionConflict("任务版本已改变。")
    if (task.deleted_at is not None) != (action == "restore-from-trash"):
        raise TaskActionConflict("任务回收状态已改变。")

    now = as_utc(now) if now is not None else utc_now()
    recorded_at = epoch_microseconds(now)
    business_date = business_day(now).isoformat()
    before = _state(task)
    after = {**before, "revision": task.revision + 1}
    related = None
    if action in ("complete", "skip"):
        if task.outcome not in ("open", "pending"):
            raise TaskActionConflict("任务当前结果不允许执行该操作。")
        if action == "complete":
            after.update(outcome="completed", completed_at=recorded_at, completion_time_known=1,
                         current_completion_id=operation_id)
        else:
            after["outcome"] = "skipped"
    elif action == "reopen":
        if task.outcome != "completed" or not target_event_id or target_event_id != task.current_completion_id:
            raise TaskActionConflict("当前完成事件已改变。")
        related = target_event_id
        after.update(outcome="open", completed_at=None, completion_time_known=0, current_completion_id=None)
        if restored_life is not None:
            after["life"] = restored_life
    elif action == "restore-skip":
        if task.outcome != "skipped" or restored_life not in ("not_started", "in_progress"):
            raise TaskActionConflict("恢复已跳过任务时须给出有效的目标状态。")
        related = db.scalar(
            select(AuditEvent.id)
            .where(AuditEvent.user_id == task.user_id, AuditEvent.subject_key == task.id,
                   AuditEvent.event_type == "task.skip")
            .order_by(func.json_extract(AuditEvent.after_json, "$.revision").desc()).limit(1),
        )
        if related is None:
            raise TaskActionConflict("找不到此任务的跳过事件。")
        after.update(outcome="open", life=restored_life)
    elif action == "soft-delete":
        after["deleted_at"] = recorded_at
    elif action == "restore-from-trash":
        after["deleted_at"] = None
        if new_name:
            after["title"] = new_name
    else:
        raise ValueError("未知 Task 操作。")

    result: dict[str, Any] = {"event_id": operation_id, "task_revision": after["revision"], "business_date": business_date}
    if habit_results is not None:
        result["habit_results"] = habit_results
    if action == "complete":
        result["completed_at"] = now.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")

    event = AuditEvent(
        id=operation_id, user_id=task.user_id, event_type=f"task.{action}", subject_kind="task", subject_key=task.id,
        business_date=business_date, recorded_at=recorded_at, actor_kind="user", request_hash=request_hash,
        result_json=dumps(result), before_json=dumps(before), after_json=dumps(after), related_event_id=related,
    )
    db.add(event)
    db.flush([event])
    for field, value in after.items():
        if value != before[field]:
            setattr(task, field, value)
    task.updated_at = now
    db.flush([task])
    return result
