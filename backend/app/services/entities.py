"""Resolve account-scoped entities for lifecycle and relationship services."""

from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DailyPlanArrangement, Goal, Habit, Milestone, Plan, PlanPhase, ProjectPlan, Task, TaskOccurrence, TaskTemplate


MODELS = {
    "goals": Goal, "milestones": Milestone, "plans": ProjectPlan, "phases": PlanPhase, "tasks": Task,
    "habits": Habit, "task-templates": TaskTemplate, "arrangements": DailyPlanArrangement, "legacy-plans": Plan,
}


Model = TypeVar("Model")


def find_owned(db: Session, model: type[Model], owner: int, key: str, *,
                      include_deleted: bool = False) -> Model | None:
    query = select(model).where(model.user_id == owner, model.id == key)
    if not include_deleted:
        query = query.where(model.deleted_at.is_(None))
    return db.scalar(query)


def owned_entity(db: Session, owner: int, kind: str, key: str, *, include_deleted: bool = True):
    model = MODELS.get(kind)
    if model is None and kind != "occurrences":
        raise HTTPException(404, "资源类型不存在")
    row = find_owned(db, model or Task, owner, key, include_deleted=include_deleted)
    if row is None or (kind == "occurrences" and db.get(TaskOccurrence, key) is None):
        raise HTTPException(404, "资源不存在")
    return row
