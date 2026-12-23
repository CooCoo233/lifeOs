"""Authenticated V1.0 Habit links, check-in sources and completion commands."""

from json import loads

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import UUID4

from app.db.portability_v16 import is_imported_event
from app.dependencies import CurrentUser, Database, no_store
from app.models import AuditEvent
from app.routers.common import CONDITIONAL_WRITE_RESPONSES, PRIVATE_API_RESPONSES
from app.schemas.habit import HabitDate
from app.schemas.habit_linkage import (
    CompleteTask, CompletionAction, ManualCheckin, PlanHabitUpdate, PlanLinkedHabit, ReopenTask, RestoreSkippedTask,
    TaskActionReceipt, TaskActionValidationError, TaskLinkedHabit,
)
from app.schemas.task_v2 import TaskLifeAction
from app.services.core_api import command
from app.services.habit_checkins import manual_checkin
from app.services.habit_linkage import (
    change_relation, completion_options, list_relations, task_completion_action, task_skip_action,
)

router = APIRouter(prefix="/v2", dependencies=[Depends(no_store)],responses=PRIVATE_API_RESPONSES)


@router.get("/plans/{plan_id}/habits",response_model=list[PlanLinkedHabit])
def plan_habits(plan_id: str, user: CurrentUser, db: Database) -> list[dict]:
    return list_relations(db, user.id, "plan", plan_id)


@router.put("/plans/{plan_id}/habits/{habit_id}", status_code=204)
def link_plan_habit(plan_id: str, habit_id: str, data: PlanHabitUpdate, user: CurrentUser, db: Database) -> Response:
    change_relation(db, user.id, "plan", plan_id, habit_id, linked=True, **data.model_dump(exclude_unset=True))
    return Response(status_code=204)


@router.delete("/plans/{plan_id}/habits/{habit_id}", status_code=204)
def unlink_plan_habit(plan_id: str, habit_id: str, user: CurrentUser, db: Database) -> Response:
    change_relation(db, user.id, "plan", plan_id, habit_id, linked=False)
    return Response(status_code=204)


@router.get("/tasks/{task_id}/habits",response_model=list[TaskLinkedHabit])
def task_habits(task_id: str, user: CurrentUser, db: Database) -> list[dict]:
    return list_relations(db, user.id, "task", task_id)


@router.put("/tasks/{task_id}/habits/{habit_id}", status_code=204)
def link_task_habit(task_id: str, habit_id: str, user: CurrentUser, db: Database) -> Response:
    change_relation(db, user.id, "task", task_id, habit_id, linked=True)
    return Response(status_code=204)


@router.delete("/tasks/{task_id}/habits/{habit_id}", status_code=204)
def unlink_task_habit(task_id: str, habit_id: str, user: CurrentUser, db: Database) -> Response:
    change_relation(db, user.id, "task", task_id, habit_id, linked=False)
    return Response(status_code=204)


@router.get("/tasks/{task_id}/completion-options")
def get_completion_options(task_id: str, user: CurrentUser, db: Database) -> dict:
    return completion_options(db, user.id, task_id)


@router.post("/tasks/{task_id}/actions",response_model=TaskActionReceipt,response_model_exclude_unset=True,
             responses={**CONDITIONAL_WRITE_RESPONSES,
                        422:{"model":TaskActionValidationError,"description":"请求参数无效"}})
def complete_or_reopen(task_id: str, data: CompletionAction, user: CurrentUser, db: Database) -> dict:
    if isinstance(data,TaskLifeAction):
        return command(db,user.id,"tasks",task_id,data)
    if isinstance(data, CompleteTask):
        return task_completion_action(db, user.id, task_id, "complete", str(data.operation_id),
                                      data.expected_revision, data.selected_habit_ids)
    if isinstance(data, ReopenTask):
        return task_completion_action(db, user.id, task_id, "reopen", str(data.operation_id),
                                      data.expected_revision, data.undo_habit_ids, str(data.target_completion_id))
    return task_skip_action(db, user.id, task_id, data.action, str(data.operation_id), data.expected_revision,
                            data.restored_life if isinstance(data, RestoreSkippedTask) else None)


@router.get("/operations/{operation_id}")
def operation_receipt(operation_id: UUID4, user: CurrentUser, db: Database) -> dict:
    event = db.get(AuditEvent, str(operation_id))
    if (event is None or event.user_id != user.id or event.actor_kind == "migration"
            or is_imported_event(db, str(operation_id))):
        raise HTTPException(404, "操作不存在")
    receipt = loads(event.result_json)
    if isinstance(receipt, dict) and isinstance(receipt.get("checkin"), dict):
        from app.services.habit_checkins import with_current
        return with_current(db, user.id, receipt, replayed=True)
    return receipt


@router.put("/habits/{habit_id}/checkins/{day}")
def update_habit_checkin(habit_id: str, day: HabitDate, data: ManualCheckin, user: CurrentUser, db: Database) -> dict:
    _, result = manual_checkin(db, user.id, habit_id, day, data.resolved_completed,
                               operation_id=str(data.operation_id), state=data.state,
                               value=data.value, value_set="value" in data.model_fields_set,
                               completed_sent="completed" in data.model_fields_set,
                               expected_revision=data.expected_revision)
    return result


