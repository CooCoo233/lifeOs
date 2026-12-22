"""Explicit public commands for immutable history and final recovery."""

from typing import Literal, Self

from pydantic import UUID4, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import PlanPhaseAssignment, WorkDate
from app.schemas.habit import HabitCompletion, DailyHabitStats


EntityKind = Literal["goals","milestones","plans","phases","tasks","habits","task-templates",
                     "occurrences","arrangements","legacy-plans"]


class PlanTaskUpdate(PlanPhaseAssignment):
    """Assign a Task to a phase of its linked plan."""


class EdgeResource(BaseModel):
    goal_id: str | None = None
    milestone_id: str | None = None
    plan_id: str | None = None
    task_id: str | None = None
    habit_id: str | None = None
    name: str
    status: str
    phase_id: str | None


class PurgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID4
    expected_revision: int = Field(ge=1, strict=True)


class RestoreRequest(PurgeRequest):
    """Restore only the deletion observed at expected_revision.

    new_name is required when an alive item of the same kind already uses
    the recycled item's name, so restore never silently duplicates it.
    """

    new_name: str | None = Field(default=None, min_length=1, max_length=40)


class ArrangementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str = Field(min_length=1)
    arrangement_date: WorkDate
    time: str | None = Field(default=None,pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")


class ArrangementEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1,strict=True)
    arrangement_date: WorkDate | None = None
    time: str | None = Field(default=None,pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")

    @model_validator(mode="after")
    def validate_edit(self) -> Self:
        if ("arrangement_date" in self.model_fields_set and self.arrangement_date is None
                or len(self.model_fields_set)<2):
            raise ValueError("请提供有效的安排日期或时刻")
        return self


class ArrangementResource(BaseModel):
    id: str
    task_id: str
    arrangement_date: WorkDate
    time: str | None
    revision: int


class HistoryEventResource(BaseModel):
    event_id: str
    subject_kind: str
    subject_key: str
    event_type: str
    business_date: WorkDate
    recorded_at: AwareDatetime
    actor_kind: Literal["system","user","migration"]
    actor_user_id: int | None
    source: Literal["local","external"] = "local"
    before: dict | None
    after: dict
    result: dict
    related_event_id: str | None
    knowledge: Literal["unknown","observed","recorded"]


class HistoryEventsResource(BaseModel):
    items: list[HistoryEventResource]
    next_cursor: str | None
    coverage: Literal["recorded_events_only"]


class ProgressResource(BaseModel):
    kind: Literal["goal","plan"]
    id: str
    name: str
    life: str
    confirmation: str
    formula_version: int
    timezone: Literal["Asia/Shanghai"]
    completion: HabitCompletion
    contributions: list[dict]
    plan_context: list[dict]
    habits: list[dict]


class ProgressSnapshotResource(ProgressResource):
    snapshot_id: str
    as_of_date: WorkDate
    captured_at: AwareDatetime
    schema_version: int


class DailyPlanCompletion(BaseModel):
    done: int | None
    total: int | None
    rate: int | None
    unknown_count: int | None
    reason: str | None


class DailySummaryResource(BaseModel):
    source: Literal["live"]
    formula_version: int
    date: WorkDate
    coverage_started_at: AwareDatetime
    habits: DailyHabitStats
    recorded_task_completions: int
    actual_completion_count: dict
    completions: list[dict]
    knowledge: Literal["known","at_capture","unknown"]
    planned_tasks: list[dict] | None
    due_tasks: list[dict] | None
    arrangements: list[dict] | None
    task_paths: dict[str,list[dict]] | None
    task_plan: DailyPlanCompletion
