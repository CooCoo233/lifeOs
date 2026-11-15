from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select, update

from app.dependencies import CurrentUser, Database, no_store
from app.models import Task
from app.routers.common import VALIDATION_ERROR_STATUS, validation_error_doc
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate

router = APIRouter(
    prefix="/tasks", tags=["tasks"], responses={VALIDATION_ERROR_STATUS: validation_error_doc()},
)


@router.get("", dependencies=[Depends(no_store)])
def list_tasks(user: CurrentUser, db: Database) -> list[TaskResponse]:
    """列出当前用户的所有任务，包含未安排截止日期的任务。"""
    tasks = db.scalars(select(Task).where(Task.user_id == user.id).order_by(Task.created_at, Task.id))
    return [TaskResponse.model_validate(task) for task in tasks]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, user: CurrentUser, db: Database) -> TaskResponse:
    """保存任务，归属和审计时间取自服务端。"""
    now = datetime.now(UTC)
    task = Task(
        user_id=user.id, title=data.title, priority=data.priority, status=data.status,
        due=data.due, note=data.note or None, created_at=now, updated_at=now,
    )
    db.add(task)
    db.flush()
    result = TaskResponse.model_validate(task)
    db.commit()
    return result


@router.patch("/{task_id}", responses={404: {"description": "任务不存在"}})
def update_task(task_id: str, data: TaskUpdate, user: CurrentUser, db: Database) -> TaskResponse:
    """只更新本人任务中明确提供的字段。"""
    changes = data.model_dump(exclude_unset=True)
    if "note" in changes:
        changes["note"] = changes["note"] or None
    task = db.scalar(
        update(Task)
        .where(Task.id == task_id, Task.user_id == user.id)
        .values(**changes, updated_at=datetime.now(UTC))
        .returning(Task)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    result = TaskResponse.model_validate(task)
    db.commit()
    return result


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, responses={404: {"description": "任务不存在"}})
def delete_task(task_id: str, user: CurrentUser, db: Database) -> Response:
    """只删除本人任务，对不存在或其他用户的任务均返回 404。"""
    deleted_id = db.scalar(
        delete(Task).where(Task.id == task_id, Task.user_id == user.id).returning(Task.id)
    )
    if deleted_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
