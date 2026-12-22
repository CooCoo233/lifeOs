"""Intervals.icu wellness sync.

Security boundary: the API key is read only from the backend environment,
sent only to the fixed official HTTPS origin, and never logged, persisted,
or returned. Only whitelisted fields are stored; raw responses are discarded.
"""

import base64
import json
import logging
import math
import os
import ssl
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.business_time import as_utc, business_day, utc_now
from app.db.transactions import immediate_transaction
from app.models.health import HealthDaily, HealthSyncState
from app.models.user import User
from app.schemas.health import HealthDay, HealthResponse, HealthSyncResponse, HealthSyncStatus

_logger = logging.getLogger(__name__)

_ENDPOINT = "https://intervals.icu/api/v1/athlete/0/wellness"
_FIELDS = "id,steps,sleepSecs,sleepScore,restingHR,avgSleepingHR"
_TIMEOUT_SECONDS = 15
_MAX_RESPONSE_BYTES = 256 * 1024
_MAX_RECORDS = 31
_SYNC_WINDOW_DAYS = 7
_BACKFILL_DAYS = 90
# 30-day chunks keep each response well under the size/record caps.
_BACKFILL_CHUNK_DAYS = 30
_MANUAL_SYNC_COOLDOWN = timedelta(minutes=5)
_locks_guard = threading.Lock()
_user_locks: dict[int, threading.Lock] = {}


class HealthSyncError(Exception):
    """Sanitized sync failure; ``code`` is safe to persist and return."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class HealthRateLimited(HealthSyncError):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate_limited")
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class _Record:
    day: date
    steps: int | None
    sleep_secs: int | None
    sleep_score: float | None
    resting_hr: float | None
    avg_sleeping_hr: float | None


def _api_key() -> str | None:
    key = os.getenv("INTERVALS_API_KEY", "").strip()
    if not key or len(key) > 512 or any(ord(char) < 33 or ord(char) == 127 for char in key):
        return None
    return key


def _parse_health_owner_id() -> int | None:
    """Read LIFEOS_HEALTH_OWNER_USER_ID; None means missing or illegal format.

    Ownership is resolved before the API key is read. Multi-value, non-decimal,
    zero, negative, and non-digit forms all fail closed.
    """
    raw = os.getenv("LIFEOS_HEALTH_OWNER_USER_ID", "")
    if raw is None:
        return None
    value = raw.strip()
    if not value or any(ch in value for ch in " ,;/") or not value.isdigit():
        return None
    owner_id = int(value)
    if owner_id < 1 or str(owner_id) != value:
        return None
    return owner_id


def resolve_health_owner_user_id(db: Session) -> int | None:
    """Return the configured owner users.id, or None when config fails closed."""
    owner_id = _parse_health_owner_id()
    if owner_id is None:
        return None
    if db.get(User, owner_id) is None:
        return None
    return owner_id


def health_sync_allowed(db: Session, user_id: int) -> bool:
    """True only when deploy key and owner id both authorize this account."""
    owner_id = resolve_health_owner_user_id(db)
    if owner_id is None or owner_id != user_id:
        return False
    return _api_key() is not None


def health_configured() -> bool:
    """Whether a usable API key is present, without exposing it.

    Scheduler gate only; per-user ownership is checked separately before sync.
    """
    return _api_key() is not None


def _user_lock(user_id: int) -> threading.Lock:
    with _locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN202
        return None


def _fetch_wellness(api_key: str, oldest: date, newest: date) -> object:
    """Fetch whitelisted wellness fields from the fixed official origin."""
    query = urlencode({
        "oldest": oldest.isoformat(),
        "newest": newest.isoformat(),
        "fields": _FIELDS,
    })
    token = base64.b64encode(f"API_KEY:{api_key}".encode()).decode("ascii")
    request = Request(
        f"{_ENDPOINT}?{query}",
        headers={
            "Authorization": f"Basic {token}",
            "Accept": "application/json",
            "User-Agent": "LifeOS/1.0",
        },
        method="GET",
    )
    opener = build_opener(
        _NoRedirect(),
        HTTPSHandler(context=ssl.create_default_context()),
    )
    try:
        with opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise HealthSyncError("upstream_error")
            content_type = response.headers.get_content_type()
            if content_type != "application/json":
                raise HealthSyncError("invalid_response")
            body = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        # Do not read or log the upstream body; it is not needed and may
        # contain account details.
        if error.code in (401, 403):
            raise HealthSyncError("auth_failed") from None
        raise HealthSyncError("upstream_error") from None
    except (URLError, TimeoutError, ssl.SSLError, OSError):
        raise HealthSyncError("network_error") from None
    if len(body) > _MAX_RESPONSE_BYTES:
        raise HealthSyncError("invalid_response")
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HealthSyncError("invalid_response") from None


def _number(value: object, *, integer: bool, low: float, high: float) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HealthSyncError("invalid_response")
    if not math.isfinite(value) or not low <= value <= high:
        raise HealthSyncError("invalid_response")
    if integer:
        if int(value) != value:
            raise HealthSyncError("invalid_response")
        return int(value)
    return float(value)


def _parse_records(payload: object, oldest: date, newest: date) -> list[_Record]:
    if not isinstance(payload, list) or len(payload) > _MAX_RECORDS:
        raise HealthSyncError("invalid_response")
    records: list[_Record] = []
    seen: set[date] = set()
    for item in payload:
        if not isinstance(item, dict):
            raise HealthSyncError("invalid_response")
        raw_day = item.get("id")
        if not isinstance(raw_day, str):
            raise HealthSyncError("invalid_response")
        try:
            day = date.fromisoformat(raw_day)
        except ValueError:
            raise HealthSyncError("invalid_response") from None
        if day.isoformat() != raw_day or not oldest <= day <= newest or day in seen:
            raise HealthSyncError("invalid_response")
        seen.add(day)
        records.append(_Record(
            day=day,
            steps=_number(item.get("steps"), integer=True, low=0, high=1_000_000),  # type: ignore[arg-type]
            sleep_secs=_number(item.get("sleepSecs"), integer=True, low=0, high=172_800),  # type: ignore[arg-type]
            sleep_score=_number(item.get("sleepScore"), integer=False, low=0, high=100),  # type: ignore[arg-type]
            resting_hr=_number(item.get("restingHR"), integer=False, low=20, high=250),  # type: ignore[arg-type]
            avg_sleeping_hr=_number(item.get("avgSleepingHR"), integer=False, low=20, high=250),  # type: ignore[arg-type]
        ))
    return sorted(records, key=lambda record: record.day)


def _state_row(db: Session, user_id: int) -> HealthSyncState | None:
    return db.get(HealthSyncState, user_id)


def _status(db: Session, user_id: int, *, has_data: bool) -> HealthSyncStatus:
    configured = health_sync_allowed(db, user_id)
    row = _state_row(db, user_id)
    if row is not None and row.last_error == "auth_failed":
        state = "auth_failed"
    elif not configured:
        state = "not_configured"
    elif row is not None and row.last_error:
        state = "error"
    elif has_data:
        state = "ready"
    else:
        state = "no_data"
    return HealthSyncStatus(
        configured=configured,
        state=state,  # type: ignore[arg-type]
        last_attempt_at=row.last_attempt_at if row else None,
        last_success_at=row.last_success_at if row else None,
        last_error=row.last_error if row else None,
        data_through_date=row.data_through_date if row else None,
    )


def get_health(db: Session, user_id: int, days: int) -> HealthResponse:
    rows = db.execute(
        select(HealthDaily)
        .where(HealthDaily.user_id == user_id)
        .order_by(HealthDaily.date.desc())
        .limit(days)
    ).scalars().all()
    return HealthResponse(
        status=_status(db, user_id, has_data=bool(rows)),
        days=[HealthDay.model_validate(row) for row in rows],
    )


def _record_failure(db: Session, user_id: int, code: str, attempted_at: datetime) -> None:
    with immediate_transaction(db, reset_read=True):
        row = _state_row(db, user_id)
        if row is None:
            row = HealthSyncState(user_id=user_id)
            db.add(row)
        row.last_attempt_at = attempted_at
        row.last_error = code


def sync_health(
    db: Session, user_id: int, *, backfill: bool = False,
) -> HealthSyncResponse:
    """Sync health data for one user.

    The initial 90-day backfill runs automatically only when the user has
    no health rows yet (or a previous backfill failed partway, so it can
    resume); afterwards, and for users who already have data, it runs only
    when explicitly requested via ``backfill=True``. Normal syncs pull the
    last seven business days.
    """
    lock = _user_lock(user_id)
    if not lock.acquire(blocking=False):
        raise HealthRateLimited(60)
    try:
        return _sync_health_locked(db, user_id, backfill=backfill)
    finally:
        lock.release()


def _upsert_records(
    db: Session, user_id: int, records: list[_Record], attempted_at: datetime,
) -> None:
    with immediate_transaction(db, reset_read=True):
        for record in records:
            row = db.get(HealthDaily, (user_id, record.day.isoformat()))
            if row is None:
                row = HealthDaily(
                    user_id=user_id,
                    date=record.day.isoformat(),
                    source="intervals",
                    synced_at=attempted_at,
                )
                db.add(row)
            # Missing upstream values stay NULL and never erase known data.
            for field in ("steps", "sleep_secs", "sleep_score", "resting_hr", "avg_sleeping_hr"):
                value = getattr(record, field)
                if value is not None:
                    setattr(row, field, value)
            row.source = "intervals"
            row.synced_at = attempted_at


def _sync_health_locked(
    db: Session, user_id: int, *, backfill: bool,
) -> HealthSyncResponse:
    attempted_at = utc_now()
    # Ownership must pass before the deploy key is read or any upstream call.
    owner_id = resolve_health_owner_user_id(db)
    if owner_id is None or owner_id != user_id:
        # Fail closed before any database write: ownership has not passed.
        _logger.warning("Intervals 健康同步拒绝：所有者配置无效或账号不匹配")
        raise HealthSyncError("not_configured")
    api_key = _api_key()
    if api_key is None:
        _logger.warning("Intervals 健康同步拒绝：API key 未配置")
        _record_failure(db, user_id, "not_configured", attempted_at)
        raise HealthSyncError("not_configured")

    existing_state = _state_row(db, user_id)
    if existing_state is not None and existing_state.last_attempt_at is not None:
        elapsed = attempted_at - as_utc(existing_state.last_attempt_at)
        if elapsed < _MANUAL_SYNC_COOLDOWN:
            retry = max(1, int((_MANUAL_SYNC_COOLDOWN - elapsed).total_seconds()))
            raise HealthRateLimited(retry)
    has_rows = db.execute(
        select(HealthDaily.date).where(HealthDaily.user_id == user_id).limit(1)
    ).first() is not None
    backfill_done = (
        existing_state is not None
        and existing_state.backfill_completed_at is not None
    )
    # Resume an interrupted backfill: marker unset but a failure is recorded
    # after partial chunks were stored. Users with data and no failure keep
    # the 7-day increment unless backfill is explicitly requested.
    interrupted = (
        not backfill_done and has_rows and existing_state is not None
        and existing_state.last_error not in (None, "not_configured")
        and existing_state.last_success_at is None
    )
    do_backfill = backfill or (not backfill_done and (not has_rows or interrupted))
    db.rollback()

    newest = business_day(attempted_at)
    if do_backfill:
        start = newest - timedelta(days=_BACKFILL_DAYS - 1)
        windows = []
        cursor = start
        while cursor <= newest:
            end = min(cursor + timedelta(days=_BACKFILL_CHUNK_DAYS - 1), newest)
            windows.append((cursor, end))
            cursor = end + timedelta(days=1)
    else:
        windows = [(newest - timedelta(days=_SYNC_WINDOW_DAYS - 1), newest)]

    synced_count = 0
    latest_day: str | None = None
    for oldest, end in windows:
        try:
            records = _parse_records(
                _fetch_wellness(api_key, oldest, end), oldest, end,
            )
        except HealthSyncError as error:
            # Earlier chunks stay stored; the unset marker lets the next
            # sync resume the backfill without duplicating rows.
            _record_failure(db, user_id, error.code, attempted_at)
            _logger.warning("Intervals 健康同步失败 code=%s", error.code)
            raise
        _upsert_records(db, user_id, records, attempted_at)
        synced_count += len(records)
        if records:
            latest_day = records[-1].day.isoformat()

    with immediate_transaction(db, reset_read=True):
        state = _state_row(db, user_id)
        if state is None:
            state = HealthSyncState(user_id=user_id)
            db.add(state)
        state.last_attempt_at = attempted_at
        state.last_success_at = attempted_at
        state.last_error = None
        if do_backfill:
            state.backfill_completed_at = attempted_at
        if latest_day is not None and (
            state.data_through_date is None or latest_day > state.data_through_date
        ):
            state.data_through_date = latest_day

    has_data = db.execute(
        select(HealthDaily.date).where(HealthDaily.user_id == user_id).limit(1)
    ).first() is not None
    _logger.info(
        "Intervals 健康同步完成 count=%d backfill=%s", synced_count, do_backfill,
    )
    return HealthSyncResponse(
        status=_status(db, user_id, has_data=has_data),
        synced_count=synced_count,
    )
