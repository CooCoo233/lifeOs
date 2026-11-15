from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from app.schemas.common import WorkDate

TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
TaskNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
TaskPriority = Literal["high", "medium", "low"]
TaskStatus = Literal["todo", "doing", "done"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    priority: TaskPriority = "medium"
    status: TaskStatus = "todo"
    due: WorkDate | None = None
    note: TaskNote | None = None


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due: WorkDate | None = None
    note: TaskNote | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        for field in self.model_fields_set & {"title", "priority", "status"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} 不能为空")
        return self


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    priority: TaskPriority
    status: TaskStatus
    due: date | None
    note: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def restore_sqlite_utc(cls, value: object) -> object:
        """SQLite 返回不带时区的时间；服务端写入约定为 UTC。"""
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
