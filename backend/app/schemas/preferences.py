from datetime import UTC, datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

WeekStart = Annotated[int, Field(strict=True, ge=0, le=1)]


class PreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: WeekStart


class PreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    week_start: WeekStart
    updated_at: AwareDatetime | None

    @field_validator("updated_at", mode="before")
    @classmethod
    def restore_sqlite_utc(cls, value: object) -> object:
        """SQLite 读回的无时区时间按写入约定视为 UTC。"""
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
