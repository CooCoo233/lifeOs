from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import WorkDate
from app.schemas.task import TaskPriority, TaskStatus


class HistorySnapshotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: WorkDate


class SnapshotHabit(BaseModel):
    id: str
    name: str
    note: str | None = None
    created_on: date = Field(alias="createdAt")
    completed: bool
    streak: int


class SnapshotPlan(BaseModel):
    id: str
    date: date
    title: str
    time: str | None = None
    done: bool


class SnapshotTask(BaseModel):
    id: str
    title: str
    due: date
    note: str | None = None
    priority: TaskPriority
    status: TaskStatus


class SnapshotDailyRecord(BaseModel):
    date: date
    habits: list[SnapshotHabit]
    plans: list[SnapshotPlan]
    tasks: list[SnapshotTask]


class SnapshotCompletion(BaseModel):
    done: int
    total: int
    rate: int


class SnapshotSummary(BaseModel):
    habits: SnapshotCompletion
    plans: SnapshotCompletion
    tasks: SnapshotCompletion
    overall: SnapshotCompletion


class HistorySnapshotData(BaseModel):
    record: SnapshotDailyRecord
    summary: SnapshotSummary


class _SnapshotIdentity(BaseModel):
    id: UUID
    date: date
    created_at: AwareDatetime

    @field_validator("created_at", mode="before")
    @classmethod
    def restore_sqlite_utc(cls, value: object) -> object:
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class HistorySnapshotResource(HistorySnapshotData, _SnapshotIdentity):
    schema_version: Literal[1]


class SnapshotTaskV2(BaseModel):
    id: str
    title: str
    note: str | None
    priority: TaskPriority
    life: Literal["not_started", "in_progress", "on_hold", "archived"]
    outcome: Literal["open", "pending", "completed", "skipped"]
    due: date | None
    scheduled_date: date | None
    arrangement_date: date | None
    arrangement_time: str | None
    completed_at: AwareDatetime | None
    completion_time_known: bool


class SnapshotTaskCompletionV2(BaseModel):
    event_id: str
    task_id: str
    title: str | None
    business_date: date
    completed_at: AwareDatetime


class SnapshotPlanCompletionV2(BaseModel):
    done: int | None
    total: int | None
    rate: int | None
    unknown_count: int | None
    reason: Literal["legacy_no_event", "historical_plan_membership_unknown"] | None = None


class SnapshotDailyRecordV2(BaseModel):
    date: date
    habits: list[SnapshotHabit]
    plans: list[SnapshotPlan]
    tasks: list[SnapshotTaskV2]
    due_task_ids: list[str]
    completions: list[SnapshotTaskCompletionV2]


class SnapshotSummaryV2(BaseModel):
    habits: SnapshotCompletion
    plans: SnapshotCompletion
    task_plan: SnapshotPlanCompletionV2
    recorded_task_completions: int


class HistorySnapshotResourceV2(_SnapshotIdentity):
    schema_version: Literal[2]
    formula_version: Literal[1]
    record: SnapshotDailyRecordV2
    summary: SnapshotSummaryV2


class HistorySnapshotResourceV3(_SnapshotIdentity):
    schema_version: Literal[3]
    formula_version: Literal[1]
    record: SnapshotDailyRecordV2
    summary: SnapshotSummaryV2
    task_paths: dict[str, list[dict]] | None
    path_knowledge: Literal["at_capture", "known", "unknown"]
    daily_history: dict
