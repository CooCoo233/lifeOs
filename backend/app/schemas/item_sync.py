"""V18 simulator sync contracts: item settings, conversion, threshold progress."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.common import WorkDate
from app.schemas.core_api import Key, ThresholdKind, ThresholdSource

ItemKind = Literal["habit", "plan", "task"]
FrequencyType = Literal["daily", "weekly", "monthly", "interval"]
HabitType = Literal["one_step", "continuous"]
# Inclusive frequency_value bounds per type. ``interval`` accepts 1 on the
# wire and normalises it to daily/1, so stored interval values start at 2.
FREQUENCY_LIMITS: dict[str, tuple[int, int]] = {
    "daily": (1, 3), "weekly": (1, 20), "monthly": (1, 31), "interval": (1, 30),
}


class FrequencySetting(BaseModel):
    """Wire shape ``frequency{type,count,interval_days}`` (mobile contract).

    ``count`` is times per day/week/month for daily/weekly/monthly;
    ``interval`` uses ``interval_days`` (every N days, count fixed at 1)
    and N=1 normalises to daily/1. Stored as frequency_type/value columns.
    """

    model_config = ConfigDict(extra="forbid")

    type: FrequencyType = "daily"
    count: Annotated[int, Field(strict=True)] = 1
    interval_days: Annotated[int, Field(strict=True)] | None = None

    @model_validator(mode="after")
    def verify_range(self) -> "FrequencySetting":
        if self.type == "interval":
            if self.count != 1:
                raise ValueError("interval 频率的 count 固定为 1")
            low, high = FREQUENCY_LIMITS["interval"]
            if self.interval_days is None or not low <= self.interval_days <= high:
                raise ValueError(f"interval_days 须在 {low}..{high} 之间")
            if self.interval_days == 1:
                self.type, self.interval_days = "daily", None  # every 1 day is daily
        else:
            if self.interval_days is not None:
                raise ValueError("非 interval 频率不能带 interval_days")
            low, high = FREQUENCY_LIMITS[self.type]
            if not low <= self.count <= high:
                raise ValueError(f"{self.type} 频率 count 须在 {low}..{high} 之间")
        return self

    @property
    def stored_value(self) -> int:
        return self.interval_days if self.type == "interval" else self.count
ExpectationKind = Literal["manual", "long", "staged"]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class ItemSettingsUpdate(BaseModel):
    """Full-replace settings body (PUT). Omitted fields reset to defaults.

    Expectation tiers: ``manual`` carries no dates, ``long`` has no end date,
    ``staged`` requires ``expectation_until``. Inconsistent combinations are
    rejected (422) instead of being silently truncated.
    """

    model_config = ConfigDict(extra="forbid")

    expectation_kind: ExpectationKind = "manual"
    expectation_from: WorkDate | None = None
    expectation_until: WorkDate | None = None
    daily_target: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    unit: Unit | None = None
    multi: bool = Field(default=False, strict=True)
    goal_id: Key | None = None
    longterm_id: Key | None = None
    frequency: FrequencySetting = FrequencySetting()
    habit_type: HabitType = "one_step"

    @model_validator(mode="after")
    def verify_expectation_window(self) -> "ItemSettingsUpdate":
        if self.expectation_kind == "manual" and (self.expectation_from or self.expectation_until):
            raise ValueError("手动预期不能带起止日期")
        if self.expectation_kind == "long" and self.expectation_until:
            raise ValueError("长期预期不能带结束日期")
        if self.expectation_kind == "staged" and self.expectation_until is None:
            raise ValueError("阶段预期必须带结束日期")
        if self.expectation_from and self.expectation_until \
                and self.expectation_until < self.expectation_from:
            raise ValueError("预期结束日期不能早于开始日期")
        return self


class ItemSettingsResource(BaseModel):
    item_id: str
    item_kind: ItemKind
    expectation_kind: ExpectationKind
    expectation_from: WorkDate | None
    expectation_until: WorkDate | None
    daily_target: float | None
    unit: str | None
    multi: bool
    goal_id: str | None
    longterm_id: str | None
    frequency: FrequencySetting
    habit_type: HabitType
    updated_at: datetime | None
    # False when no row exists yet and defaults are being returned.
    persisted: bool


class ItemConvertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_kind: ItemKind


class ItemConvertResource(BaseModel):
    item_id: str
    from_kind: ItemKind
    to_kind: ItemKind
    # Honest limit: only the settings layer moves; the entity row stays in its
    # original table (habits/plans/tasks have incompatible histories).
    entity_migrated: bool = False
    note: str
    settings: ItemSettingsResource


class ThresholdSourceProgress(BaseModel):
    kind: ItemKind
    id: str
    count: int
    total: float
    current: float


class ThresholdProgressResource(BaseModel):
    id: str
    threshold_kind: ThresholdKind | None
    threshold_value: float | None
    threshold_unit: str | None
    threshold_since: WorkDate | None
    include_history: bool
    manual_done: bool
    window_from: WorkDate | None
    current: float
    target: float | None
    reached: bool
    sources: list[ThresholdSourceProgress]
    note: str | None = None
