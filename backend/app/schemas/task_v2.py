"""V2 Task resources and current day-plan projection."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import WorkDate
from app.schemas.core_api import Command, Description, Key, Life, Name, Revision
from app.schemas.plan import PlanResponse
from app.schemas.task import TaskPriority, TaskResponse

Outcome = Literal["open","pending","completed","skipped"]
Status = Literal["not_started","in_progress","completed","skipped","on_hold","archived"]


class TaskFieldsV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Name
    priority: TaskPriority = "medium"
    note: Description | None = None
    description: Description | None = None
    due: WorkDate | None = None
    scheduled_date: WorkDate | None = None
    category_id: Key | None = None


class TaskCompletionOnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    business_date: WorkDate
    selected_habit_ids: list[Key] = Field(max_length=100)


class TaskCreateV2(TaskFieldsV2):
    habit_ids: list[Key] = Field(default_factory=list, max_length=100)
    completion: TaskCompletionOnCreate | None = None

    @field_validator("habit_ids")
    @classmethod
    def unique_habits(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("关联习惯不得重复")
        return ids

    @model_validator(mode="after")
    def check_completion(self):
        if self.completion is not None:
            ids = self.completion.selected_habit_ids
            if len(set(ids)) != len(ids) or not set(ids).issubset(self.habit_ids):
                raise ValueError("本次打卡的习惯须来自已选关联习惯且不得重复")
        return self


class CreationHabitOption(BaseModel):
    habit_id: str
    name: str
    eligible: bool


class TaskCreationOptions(BaseModel):
    business_date: WorkDate
    habits: list[CreationHabitOption]


class TaskEditV2(TaskFieldsV2):
    title: Name | None = None
    priority: TaskPriority | None = None
    expected_revision: Revision

    @model_validator(mode="after")
    def check_updates(self):
        if len(self.model_fields_set) < 2 or any(getattr(self,field) is None
                for field in self.model_fields_set & {"title","priority"}):
            raise ValueError("请提供有效的任务更改项")
        return self


class TaskLifeAction(Command):
    action: Literal["start","hold","archive","resume"]


class TaskResourceV2(TaskResponse):
    status: Status
    life: Life
    outcome: Outcome
    revision: int
    description: str | None
    scheduled_date: date | None
    category_id: str | None
    completed_at: AwareDatetime | None
    completion_time_known: bool
    pending_confirmation: bool
    available_actions: list[str]


class DayTask(BaseModel):
    task: TaskResourceV2
    sources: list[Literal["scheduled","arrangement"]]
    arrangement_id: str | None
    time: str | None
    pending: bool


class DayPlan(BaseModel):
    date: date
    tasks: list[DayTask]
    legacy_plans: list[PlanResponse]
