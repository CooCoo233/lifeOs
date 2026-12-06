from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator, model_validator

from app.schemas.common import WorkDate as HabitDate


HabitStatus = Literal["active", "paused", "archived"]
Frequency = Literal["daily", "weekly"]
HabitName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
HabitNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
WeeklyTarget = Annotated[int, Field(strict=True, ge=1, le=7)]


def _attach_utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class RuleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: HabitName | None = None
    note: HabitNote | None = None
    status: HabitStatus | None = None
    frequency_kind: Frequency | None = None
    weekly_target: WeeklyTarget | None = None

    @model_validator(mode="after")
    def require_configured_values(self) -> "RuleChange":
        if any(getattr(self, key) is None and key in self.model_fields_set
               for key in ("name", "status", "frequency_kind")):
            raise ValueError("规则名称、状态和频率不能显式为空")
        return self


class HabitFields(RuleChange):
    effective_from: HabitDate | None = None


class HabitCreate(HabitFields):
    model_config = ConfigDict(extra="ignore")  # Unknown create fields are ignored; createdAt is not applied.

    name: HabitName
    created_on: HabitDate | None = Field(
        default=None, alias="createdAt",
        description="可随请求提交；服务端不使用该值，created_on 固定为上海业务日",
    )


class EffectiveDate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_from: HabitDate | None = None


class RuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    effective_from: date
    name: str
    note: str | None
    status: HabitStatus
    frequency_kind: Frequency
    weekly_target: int | None
    created_at: datetime | None

    _utc_timestamp = field_validator("created_at")(_attach_utc)


class HabitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    note: str | None
    created_on: date = Field(serialization_alias="createdAt")
    status: HabitStatus | Literal["draft"] | None = None
    current_rule: RuleResponse | None = None
    scheduled_rule: RuleResponse | None = None


class HabitCheckinUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completed: StrictBool


class HabitCheckinResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    habit_id: str = Field(serialization_alias="habitId")
    checkin_date: date = Field(serialization_alias="date")
    completed: bool = True


class AuditedCheckin(HabitCheckinResponse):
    created_at: datetime | None
    updated_at: datetime | None

    _utc_timestamps = field_validator("created_at", "updated_at")(_attach_utc)


class HabitCompletion(BaseModel):
    done: int
    total: int
    rate: int | None


class DailyHabitItem(BaseModel):
    habit_id: str
    created_at_date: date = Field(serialization_alias="createdAt")
    rule: RuleResponse
    completed: bool
    streak: int


class DailyHabitStats(BaseModel):
    date: date
    items: list[DailyHabitItem]
    completion: HabitCompletion


class WeeklyHabitProgress(BaseModel):
    habit_id: str
    week_start: date
    start_date: date
    end_date: date
    partial: bool
    rule_changed: bool
    rule: RuleResponse
    target: int
    done: int
    completed_dates: list[date]


class HabitRangeStats(BaseModel):
    days: list[DailyHabitStats]
    completion: HabitCompletion
