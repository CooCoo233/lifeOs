"""Scheduled Intervals health sync: startup + every two hours.

Standard-library asyncio task only; no extra scheduler dependency. Each user
has an independent due time and failure count, so one user's backoff never
delays or duplicates another user's sync. The per-user lock inside
``sync_health`` also prevents overlap with a manual sync.
"""

import asyncio
import logging
import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db import database
from app.models.health import HealthSyncState
from app.services.health import (
    HealthRateLimited,
    HealthSyncError,
    health_configured,
    resolve_health_owner_user_id,
    sync_health,
)

_logger = logging.getLogger(__name__)

SYNC_INTERVAL_SECONDS = 2 * 60 * 60
_BACKOFF_BASE_SECONDS = 5 * 60
_BACKOFF_MAX_SECONDS = SYNC_INTERVAL_SECONDS


class HealthSyncScheduler:
    """Due-time scheduler; ``run_once`` is synchronous and unit-testable."""

    def __init__(
        self,
        *,
        interval_seconds: float = SYNC_INTERVAL_SECONDS,
        session_factory: Callable[[], Session] | None = None,
        sync_fn: Callable[[Session, int], object] = sync_health,
        configured_fn: Callable[[], bool] = health_configured,
    ) -> None:
        self._interval = interval_seconds
        self._session_factory = session_factory or (lambda: database.SessionLocal())
        self._sync_fn = sync_fn
        self._configured_fn = configured_fn
        self._next_due: dict[int, float] = {}
        self._failures: dict[int, int] = {}

    def run_once(self, now: float | None = None) -> float:
        """Sync the configured health owner only; return seconds until next due."""
        now = time.monotonic() if now is None else now
        with self._session_factory() as db:
            owner_id = resolve_health_owner_user_id(db)
        if owner_id is None:
            # Missing/illegal/unknown owner: fail closed, never fall back to all users.
            _logger.warning("Intervals 定时同步跳过：所有者配置无效")
            return self._interval
        if not self._configured_fn():
            # No key: stay quietly unconfigured, never record fake attempts.
            return self._interval
        if self._next_due.get(owner_id, now) <= now:
            self._sync_user(owner_id, now)
        upcoming = [due for due in self._next_due.values() if due > now]
        if not upcoming:
            return self._interval
        return max(1.0, min(upcoming) - now)

    def _sync_user(self, user_id: int, now: float) -> None:
        with self._session_factory() as db:
            state = db.get(HealthSyncState, user_id)
            if state is not None and state.last_error == "auth_failed":
                # Authorization is broken; stop automatic retries until a
                # manual sync succeeds and clears the state.
                self._next_due[user_id] = now + self._interval
                return
            try:
                self._sync_fn(db, user_id)
            except HealthRateLimited as limited:
                # Manual sync just ran (or is running): retry after cooldown
                # instead of duplicating the upstream call.
                self._next_due[user_id] = now + max(1, limited.retry_after_seconds)
            except HealthSyncError as error:
                if error.code == "auth_failed":
                    self._failures.pop(user_id, None)
                    self._next_due[user_id] = now + self._interval
                    return
                failures = self._failures.get(user_id, 0) + 1
                self._failures[user_id] = failures
                backoff = min(
                    _BACKOFF_MAX_SECONDS,
                    _BACKOFF_BASE_SECONDS * 2 ** (failures - 1),
                )
                self._next_due[user_id] = now + backoff
                _logger.warning(
                    "Intervals 定时同步退避 code=%s failures=%d", error.code, failures,
                )
            except Exception as error:  # noqa: BLE001 - scheduler must survive
                failures = self._failures.get(user_id, 0) + 1
                self._failures[user_id] = failures
                self._next_due[user_id] = now + min(
                    _BACKOFF_MAX_SECONDS,
                    _BACKOFF_BASE_SECONDS * 2 ** (failures - 1),
                )
                _logger.warning(
                    "Intervals 定时同步异常 error_type=%s", type(error).__name__,
                )
            else:
                self._failures.pop(user_id, None)
                self._next_due[user_id] = now + self._interval

    async def run_forever(self, stop: asyncio.Event) -> None:
        """Sync immediately on startup, then wake at each user's due time."""
        while not stop.is_set():
            try:
                delay = await asyncio.to_thread(self.run_once)
            except Exception as error:  # noqa: BLE001 - never crash the app
                _logger.warning(
                    "Intervals 定时同步调度异常 error_type=%s", type(error).__name__,
                )
                delay = self._interval
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay)
            except TimeoutError:
                continue
