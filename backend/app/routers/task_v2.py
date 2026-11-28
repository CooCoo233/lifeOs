"""Task V2 reads and metadata writes. State commands share the existing action route."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_v2
from app.dependencies import CurrentUser, Database, no_store
from app.routers.common import CONDITIONAL_WRITE_RESPONSES, PRIVATE_API_RESPONSES
from app.routers.core_api import Limit, Offset
from app.schemas.common import WorkDate
from app.schemas.task_v2 import DayPlan, Status, TaskCreateV2, TaskCreationOptions, TaskEditV2, TaskResourceV2
from app.services import task_v2 as service
from app.services.core_api import active
from app.db.transactions import begin_read_snapshot


router = APIRouter(prefix="/v2",dependencies=[Depends(no_store)],tags=["V2 tasks"],
                   responses=PRIVATE_API_RESPONSES)


@router.get("/tasks")
def tasks(user: CurrentUser,db: Database,status: Status | None = None,due: WorkDate | None = None,
          scheduled_date: WorkDate | None = None,limit: Limit = 50,offset: Offset = 0) -> list[TaskResourceV2]:
    return service.list_tasks(db,user.id,status=status,due=due,scheduled_date=scheduled_date,limit=limit,offset=offset)


@router.get("/tasks/{key}")
def task(key: str,user: CurrentUser,db: Database) -> TaskResourceV2:
    return service.resource(active(db,user.id,"tasks",key))


@router.post("/tasks",status_code=201, responses=CREATE_RESPONSES)
def create_task(data: TaskCreateV2,user: CurrentUser,db: Database, keys: CreateKey = None) -> TaskResourceV2:
    if keys is None and (data.habit_ids or data.completion is not None):
        raise HTTPException(422, "关联习惯或直接创建为已完成须提供 Idempotency-Key")
    # Preserve the old fingerprint, including defaults, for existing ordinary creation receipts.
    payload = data.model_dump(mode="json", exclude={"habit_ids", "completion"})
    if data.habit_ids:
        payload["habit_ids"] = sorted(data.habit_ids)
    if data.completion is not None:
        payload["completion"] = {"business_date": data.completion.business_date.isoformat(),
                                 "selected_habit_ids": sorted(data.completion.selected_habit_ids)}
    return create_v2(db, user.id, keys, "tasks", payload,
                     lambda: service.build_create(db, user.id, data), TaskResourceV2)


@router.get("/task-creation-options", response_model=TaskCreationOptions)
def task_creation_options(user: CurrentUser, db: Database) -> dict:
    begin_read_snapshot(db)
    return service.creation_options(db, user.id)


@router.patch("/tasks/{key}",responses=CONDITIONAL_WRITE_RESPONSES)
def edit_task(key: str,data: TaskEditV2,user: CurrentUser,db: Database) -> TaskResourceV2:
    return service.edit(db,user.id,key,data)


@router.get("/daily-plan",response_model=DayPlan,response_model_exclude_none=False)
def daily_plan(date: WorkDate,user: CurrentUser,db: Database,view: Literal["pending","all"] = "pending") -> dict:
    begin_read_snapshot(db)
    return service.daily_plan(db,user.id,date,view=view)
