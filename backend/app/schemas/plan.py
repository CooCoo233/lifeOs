from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from app.schemas.common import WorkDate

PlanTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
PlanTime = Annotated[str, StringConstraints(min_length=5, max_length=5, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]


class PlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_date: WorkDate = Field(alias="date")
    title: PlanTitle
    time: PlanTime | None = None


class PlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: PlanTitle | None = None
    time: PlanTime | None = None
    done: StrictBool | None = None
    # ADR 0004: optional. Omit for last-write-wins; a value is an optimistic lock.
    expected_revision: Annotated[int, Field(ge=1, strict=True)] | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> Self:
        changes = self.model_fields_set - {"expected_revision"}
        if not changes:
            raise ValueError("至少提供一个要修改的字段")
        if "expected_revision" in self.model_fields_set and self.expected_revision is None:
            raise ValueError("版本号不能为空")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("标题不能为空")
        if "done" in self.model_fields_set and self.done is None:
            raise ValueError("完成状态不能为空")
        return self


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    plan_date: date = Field(serialization_alias="date")
    title: str
    time: str | None = None
    done: bool
    revision: int
