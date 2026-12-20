from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator


def _restore_utc(value: object) -> object:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class HealthDay(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    steps: int | None
    sleep_secs: int | None
    sleep_score: float | None
    resting_hr: float | None
    avg_sleeping_hr: float | None
    source: Literal["intervals"]
    synced_at: AwareDatetime

    _synced_at_utc = field_validator("synced_at", mode="before")(
        classmethod(lambda cls, value: _restore_utc(value))
    )


class HealthSyncStatus(BaseModel):
    configured: bool
    state: Literal["not_configured", "ready", "no_data", "error", "auth_failed"]
    last_attempt_at: AwareDatetime | None
    last_success_at: AwareDatetime | None
    last_error: str | None
    data_through_date: str | None

    _times_utc = field_validator(
        "last_attempt_at", "last_success_at", mode="before",
    )(classmethod(lambda cls, value: _restore_utc(value)))


class HealthResponse(BaseModel):
    status: HealthSyncStatus
    days: list[HealthDay]


class HealthSyncResponse(BaseModel):
    status: HealthSyncStatus
    synced_count: int
