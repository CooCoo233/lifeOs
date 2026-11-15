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


class HistorySnapshotResource(HistorySnapshotData):
    id: UUID
    date: date
    created_at: AwareDatetime
    schema_version: Literal[1]

    @field_validator("created_at", mode="before")
    @classmethod
    def restore_sqlite_utc(cls, value: object) -> object:
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
