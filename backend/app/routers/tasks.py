from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.task_actions import TaskActionConflict, apply_legacy_status, apply_task_action
from app.dependencies import CurrentUser, Database, no_store
from app.models import Task
from app.routers.common import VALIDATION_ERROR_STATUS, validation_error_doc
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_resource
from app.services.habit_linkage import completion_candidates
from app.core.business_time import business_day
from app.services.entities import find_owned
from app.services.transactions import api_write
from app.services.recurring_tasks import mark_instance_override

router = APIRouter(
    prefix="/tasks", tags=["tasks"], responses={VALIDATION_ERROR_STATUS: validation_error_doc()},
)
_UPGRADE_REQUIRED = "此任务状态需要新版客户端处理"


@contextmanager
def _write_transaction(db: Session) -> Iterator[None]:
    try:
        with api_write(db, busy_detail="数据库暂时繁忙，请稍后重试", retry_after="1"):
            yield
    except TaskActionConflict as error:
        raise HTTPException(409, str(error)) from None


def _active_task(db: Session, user_id: int, task_id: str) -> Task:
    task = find_owned(db, Task, user_id, task_id)
    if task is None:
        raise HTTPException(404, "任务不存在")
    if task.status is None:
        raise HTTPException(409, _UPGRADE_REQUIRED)
    return task


@router.get("", dependencies=[Depends(no_store)], responses={409: {"description": _UPGRADE_REQUIRED}})
def list_tasks(user: CurrentUser, db: Database) -> list[TaskResponse]:
    """列出当前用户的所有任务，包含未安排截止日期的任务。"""
    tasks = db.scalars(select(Task).where(Task.user_id == user.id, Task.deleted_at.is_(None))
                       .order_by(Task.created_at, Task.id)).all()
    if any(task.status is None for task in tasks):
        raise HTTPException(409, _UPGRADE_REQUIRED, headers={"Cache-Control": "no-store"})
    return [TaskResponse.model_validate(task) for task in tasks]


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=TaskResponse,
    responses=CREATE_RESPONSES,
)
def create_task(data: TaskCreate, user: CurrentUser, db: Database, keys: CreateKey = None) -> TaskResponse | Response:
    """保存任务，归属和审计时间取自服务端。"""
    user_id = user.id
    payload = data.model_dump(mode="json")
    note = data.note or None
    payload["note"] = note

    def build() -> TaskResponse:
        now = datetime.now(UTC)
        task = Task(
            user_id=user_id, title=data.title, priority=data.priority,
            life="in_progress" if data.status == "doing" else "not_started",
            due=data.due, note=note, created_at=now, updated_at=now,
        )
        db.add(task)
        db.flush()
        if data.status == "done":
            apply_legacy_status(db, task, data.status, now=now)
        return TaskResponse.model_validate(task)

    if keys is None:
        with _write_transaction(db):
            return build()
    return create_resource(db, user_id, "tasks.create", keys, payload, build)


@router.patch("/{task_id}", responses={404: {"description": "任务不存在"}, 409: {"description": _UPGRADE_REQUIRED}})
def update_task(task_id: str, data: TaskUpdate, user: CurrentUser, db: Database) -> TaskResponse:
    """只更新本人任务中明确提供的字段。"""
    changes = data.model_dump(exclude_unset=True)
    if "note" in changes:
        changes["note"] = changes["note"] or None
    requested_status = changes.pop("status", None)
    user_id = user.id
    with _write_transaction(db):
        task = _active_task(db, user_id, task_id)
        now = datetime.now(UTC)
        previous_revision = task.revision
        previous_status = task.status
        if requested_status == "done" and previous_status != "done" and any(
            item["eligible"] for item in completion_candidates(db,user_id,task.id,business_day(now))
        ):
            raise HTTPException(409,"该任务须在新版客户端确认联动习惯")
        changed = any(getattr(task, key) != value for key, value in changes.items())
        for key, value in changes.items():
            setattr(task, key, value)
        if requested_status is not None:
            apply_legacy_status(db, task, requested_status, now=now)
        if changed and task.revision == previous_revision:
            task.revision += 1
        if changed or task.status != previous_status:
            mark_instance_override(db, task)
        task.updated_at = now
        result = TaskResponse.model_validate(task)
    return result


@router.delete(
    "/{task_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "任务不存在"}, 409: {"description": _UPGRADE_REQUIRED}},
)
def delete_task(task_id: str, user: CurrentUser, db: Database) -> Response:
    """只删除本人任务，对不存在或其他用户的任务均返回 404。"""
    user_id = user.id
    with _write_transaction(db):
        task = _active_task(db, user_id, task_id)
        apply_task_action(db, task, "soft-delete", operation_id=str(uuid4()), expected_revision=task.revision,
                          now=datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
