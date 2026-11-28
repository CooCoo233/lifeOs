"""Requests for V1.0 Habit relations and completion actions."""

from typing import Annotated, Literal

from pydantic import UUID4, BaseModel, ConfigDict, Field, StrictInt, field_validator

from app.schemas.habit import HabitCheckinUpdate
from app.schemas.common import PlanPhaseAssignment, WorkDate
from app.schemas.task_v2 import TaskLifeAction


class PlanHabitUpdate(PlanPhaseAssignment):
    """Assign a Habit to a phase of its linked plan."""


class _TaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: UUID4
    expected_revision: Annotated[StrictInt, Field(ge=1)]

    @field_validator("selected_habit_ids", "undo_habit_ids", check_fields=False)
    @classmethod
    def unique_habits(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids) or any(not item for item in ids):
            raise ValueError("习惯 ID 不得重复或为空")
        return ids


class CompleteTask(_TaskAction):
    action: Literal["complete"]
    selected_habit_ids: list[str]


class ReopenTask(_TaskAction):
    action: Literal["reopen"]
    target_completion_id: UUID4
    undo_habit_ids: list[str] = Field(default_factory=list)


class SkipTask(_TaskAction):
    action: Literal["skip"]


class RestoreSkippedTask(_TaskAction):
    action: Literal["restore-skip"]
    restored_life: Literal["not_started", "in_progress"]


CompletionAction = Annotated[
    CompleteTask | ReopenTask | SkipTask | RestoreSkippedTask | TaskLifeAction, Field(discriminator="action"),
]


class ManualCheckin(HabitCheckinUpdate):
    operation_id: UUID4


class LinkedHabit(BaseModel):
    habit_id: str
    name: str
    status: Literal["draft","active","paused","archived","deleted"]


class PlanLinkedHabit(LinkedHabit):
    plan_id: str
    phase_id: str | None


class TaskLinkedHabit(LinkedHabit):
    task_id: str


class TaskHabitResult(BaseModel):
    habit_id: str
    status: Literal["generated","supported","reverted","retained"]
    business_date: WorkDate
    reason: str | None = None


class TaskActionReceipt(BaseModel):
    event_id: UUID4
    task_revision: int
    business_date: WorkDate
    completed_at: str | None = None
    habit_results: list[TaskHabitResult] | None = None


class _RejectedHabit(BaseModel):
    habit_id: str
    status: Literal["rejected"]
    reason: str


class _RejectedHabits(BaseModel):
    message: str
    habit_results: list[_RejectedHabit]


class TaskActionValidationError(BaseModel):
    detail: str | _RejectedHabits
