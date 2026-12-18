"""Public V2 contracts for existing planning entities."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AliasChoices, UUID4, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.common import WorkDate


Life = Literal["not_started", "in_progress", "on_hold", "archived"]
Confirmation = Literal["active", "pending", "completed"]
CoreActionName = Literal["start", "pause", "archive", "resume", "evaluate", "confirm", "decline", "snooze"]


def _trim_name(value: object) -> object:
    """Use the same edge whitespace as the core tables' name checks."""
    return value.strip() if isinstance(value, str) else value


Name = Annotated[str, StringConstraints(min_length=1,max_length=40,pattern=r"^[^\x00]+$"),
                 BeforeValidator(_trim_name)]
Description = Annotated[str, StringConstraints(max_length=60,pattern=r"^[^\x00]*$")]
Key = Annotated[str, StringConstraints(min_length=1,max_length=36)]
Revision = Annotated[int, Field(ge=1,strict=True)]
MAX_PHASE_POSITION = 2**63 - 1

ThresholdKind = Literal["count", "sum"]
ThresholdUnit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class ThresholdSource(BaseModel):
    """One cumulative source; ``amount_per`` is the simulator's amountPer."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    kind: Literal["habit", "plan", "task"]
    id: Key
    amount_per: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = Field(
        default=None, validation_alias=AliasChoices("amount_per", "amountPer"),
    )


class _ThresholdFields(BaseModel):
    """v18 threshold pass-through shared by milestone/phase create and edit."""

    threshold_kind: ThresholdKind | None = None
    threshold_value: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    threshold_unit: ThresholdUnit | None = None
    threshold_sources: Annotated[list[ThresholdSource], Field(max_length=50)] | None = None
    threshold_since: WorkDate | None = None
    include_history: bool = Field(default=False, strict=True)
    manual_done: bool = Field(default=False, strict=True)


class _ThresholdEditFields(BaseModel):
    threshold_kind: ThresholdKind | None = None
    threshold_value: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    threshold_unit: ThresholdUnit | None = None
    threshold_sources: Annotated[list[ThresholdSource], Field(max_length=50)] | None = None
    threshold_since: WorkDate | None = None
    include_history: bool | None = Field(default=None, strict=True)
    manual_done: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def verify_threshold_flags(self):
        for field in ("include_history", "manual_done"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能置空")
        return self


class _ThresholdResource(BaseModel):
    threshold_kind: ThresholdKind | None = None
    threshold_value: float | None = None
    threshold_unit: str | None = None
    threshold_sources: list[ThresholdSource] | None = None
    threshold_since: WorkDate | None = None
    include_history: bool = False
    manual_done: bool = False


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID4
    expected_revision: Revision


class CoreAction(Command):
    action: CoreActionName
    remind_on: WorkDate | None = None

    @model_validator(mode="after")
    def verify_reminder(self):
        if "remind_on" in self.model_fields_set and self.action != "snooze":
            raise ValueError("只有稍后提醒可指定提醒日期")
        return self


class MilestoneAction(Command):
    action: Literal["confirm", "reopen"]


class _Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class GoalCreate(_Create):
    description: Description | None = None
    time_type: Literal["long","short","custom"] = "long"
    start_date: WorkDate | None = None
    target_date: WorkDate | None = None
    category_id: Key | None = None


class PlanCreate(_Create):
    description: Description | None = None
    kind: Literal["staged","ongoing","temporary"]
    start_date: WorkDate
    end_date: WorkDate | None = None
    category_id: Key | None = None
    enable_phases: bool = Field(default=False,strict=True)


class MilestoneCreate(_ThresholdFields, _Create):
    description: Description | None = None
    expected_on: WorkDate | None = None


class PhaseCreate(_ThresholdFields, _Create):
    start_date: WorkDate
    end_date: WorkDate | None = None
    position: int = Field(
        default_factory=int, ge=0, le=MAX_PHASE_POSITION, strict=True, description="省略时追加到计划末尾",
    )


class _Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: Revision
    name: Name | None = None

    @model_validator(mode="after")
    def verify_changes(self):
        for field in self.model_fields_set & {"name","kind","time_type","position","start_date"}:
            if getattr(self,field) is None:
                raise ValueError(f"{field} 不能置空")
        if len(self.model_fields_set) < 2:
            raise ValueError("请提供更改字段")
        return self


class GoalEdit(_Edit):
    description: Description | None = None
    time_type: Literal["long","short","custom"] | None = None
    start_date: WorkDate | None = None
    target_date: WorkDate | None = None
    category_id: Key | None = None


class PlanEdit(_Edit):
    description: Description | None = None
    kind: Literal["staged","ongoing","temporary"] | None = None
    start_date: WorkDate | None = None
    end_date: WorkDate | None = None
    category_id: Key | None = None


class PhaseEdit(_ThresholdEditFields, _Edit):
    start_date: WorkDate | None = None
    end_date: WorkDate | None = None
    position: int | None = Field(default=None,ge=0,le=MAX_PHASE_POSITION,strict=True)


class MilestoneEdit(_ThresholdEditFields, _Edit):
    description: Description | None = None
    expected_on: WorkDate | None = None


class _Named(BaseModel):
    id: str
    revision: int
    name: str
    completed_at: datetime | None
    available_actions: list[str]


class _State(_Named):
    life: Life
    confirmation: Confirmation
    start_date: WorkDate
    remind_on: WorkDate | None
    confirmation_eligible: bool
    reminder_due: bool


class GoalResource(_State):
    description: str | None
    time_type: Literal["long","short","custom"]
    target_date: WorkDate | None
    category_id: str | None
    completed_on: WorkDate | None
    needs_review: bool


class PlanResource(_State):
    description: str | None
    kind: Literal["staged","ongoing","temporary"]
    end_date: WorkDate | None
    category_id: str | None
    default_phase_id: str | None = None


class PhaseResource(_ThresholdResource, _State):
    plan_id: str
    end_date: WorkDate | None
    position: int


class MilestoneResource(_ThresholdResource, _Named):
    goal_id: str
    description: str | None
    expected_on: WorkDate | None
    completed: bool


class CoreReceipt(BaseModel):
    event_id: UUID4
    id: str
    revision: int
    action: str
    business_date: WorkDate


class CategoryOption(BaseModel):
    id: str
    name: str
    system_key: str | None
