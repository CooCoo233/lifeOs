"""Requests for recurring rules and their generated executions."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import WorkDate
from app.schemas.task import TaskNote, TaskPriority, TaskTitle
from app.services.recurrence_calendar import Frequency


class TemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    description: TaskNote | None = None
    note: TaskNote | None = None
    priority: TaskPriority = "medium"
    frequency: Frequency
    anchor_date: WorkDate
    end_date: WorkDate | None = None

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.end_date is not None and self.end_date < self.anchor_date:
            raise ValueError("结束日不能早于锚点")
        return self


class TemplateEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Literal["current", "current_and_generated_unfinished", "future"]
    expected_revision: int = Field(ge=1, strict=True)
    boundary_task_id: str | None = None
    expected_task_revision: int | None = Field(default=None,ge=1,strict=True)
    title: TaskTitle | None = None
    description: TaskNote | None = None
    note: TaskNote | None = None
    priority: TaskPriority | None = None
    frequency: Frequency | None = None
    anchor_date: WorkDate | None = None
    end_date: WorkDate | None = None
    state: Literal["active", "paused", "archived"] | None = None
    scheduled_date: WorkDate | None = None
    due: WorkDate | None = None

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        changes = self.model_fields_set - {"scope", "expected_revision", "boundary_task_id", "expected_task_revision"}
        if self.expected_task_revision is not None and self.scope != "current":
            raise ValueError("执行版本仅用于单次编辑")
        if not changes:
            raise ValueError("须指定要修改的字段")
        if self.scope != "future" and not self.boundary_task_id:
            raise ValueError("须指定本模板的边界执行 ID")
        for field in changes & {"title", "priority", "frequency", "anchor_date", "state"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} 不能为空")
        if self.scope == "current":
            if changes & {"frequency", "anchor_date", "end_date", "state"}:
                raise ValueError("单次编辑不能变更模板规则")
        elif changes & {"scheduled_date", "due"}:
            raise ValueError("单次日期仅可在单次编辑中修改")
        if "state" in changes and (self.scope != "future" or changes != {"state"} or self.boundary_task_id):
            raise ValueError("暂停、恢复和归档须单独提交")
        return self


class GenerateOccurrences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: WorkDate | None = None
    end_date: WorkDate | None = None


class TemplateResource(BaseModel):
    id: str
    revision: int
    title: str
    description: str | None
    note: str | None
    priority: TaskPriority
    frequency: Frequency
    anchor_date: WorkDate
    end_date: WorkDate | None
    state: Literal["active","paused","archived"]
    deleted_at: int | None
