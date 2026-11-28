"""Beijing business dates and explicit UTC conversion for SQLite timestamps."""

from datetime import UTC, date, datetime, timedelta, timezone

BUSINESS_TIME_ZONE = "Asia/Shanghai"
SHANGHAI = timezone(timedelta(hours=8), BUSINESS_TIME_ZONE)


def utc_now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """Naive SQLite datetimes are stored as UTC, never as the server's wall time."""
    return value.replace(tzinfo=UTC) if value.utcoffset() is None else value.astimezone(UTC)


def business_local(value: datetime) -> datetime:
    return as_utc(value).astimezone(SHANGHAI)


def business_day(now: datetime | None = None) -> date:
    return business_local(now if now is not None else utc_now()).date()
