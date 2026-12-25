"""Intervals health sync with mocked upstream and isolated SQLite only."""

import os
import threading
import time
import unittest
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.db import migrations
from app.db.database import create_db_engine
from app.db.migrations import CURRENT_VERSION, migrate, require_current_schema
from app.main import create_app
from app.models import HealthDaily, User
from app.models.health import HealthSyncState
from app.services.health import HealthSyncError, sync_health
from app.services.health_scheduler import HealthSyncScheduler
from tests.access_tokens import issue_access_token
from tests.run_isolated import prepare_fixture

FAKE_KEY = "fake-intervals-key-for-tests-only"
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)  # 20:00 Asia/Shanghai


class HealthMigrationTests(unittest.TestCase):
    def test_v18_upgrades_to_v19_health_tables(self) -> None:
        # Dispose before TemporaryDirectory cleanup. On Windows, SQLite keeps the
        # file locked while the engine pool holds connections; exiting a
        # TemporaryDirectory context before dispose raises WinError 32.
        work = TemporaryDirectory(prefix="lifeos-v19-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        with patch.object(migrations, "CURRENT_VERSION", 18):
            self.assertEqual(migrate(engine), 18)
        self.assertEqual(CURRENT_VERSION, 23)
        self.assertEqual(migrate(engine), CURRENT_VERSION)
        require_current_schema(engine)
        self.assertEqual(migrate(engine), CURRENT_VERSION)
        with engine.connect() as connection:
            tables = {
                row[0] for row in connection.exec_driver_sql(
                    "SELECT name FROM sqlite_schema WHERE type='table'"
                )
            }
        self.assertTrue({"health_daily", "health_sync_state"} <= tables)


class HealthIntervalsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("health-test-password")

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-health-api-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path.resolve())
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash)
                     for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner_id = users[0].id
            self.other_id = users[1].id
            self.owner = self.bearer(issue_access_token(db, users[0].id))
            self.other = self.bearer(issue_access_token(db, users[1].id))
        self.lifecycle = ExitStack()
        self.addCleanup(self.lifecycle.close)
        self.client = self.lifecycle.enter_context(self.running_app(self.engine))
        self.now = NOW
        self.enterContext(patch(
            "app.services.health.utc_now", side_effect=lambda: self.now,
        ))
        # Owner id is deploy config; tests that need the key add INTERVALS_API_KEY explicitly.
        self.enterContext(patch.dict(os.environ, {
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }))

    @staticmethod
    @contextmanager
    def running_app(engine: Engine) -> Iterator[TestClient]:
        with patch.multiple(
            "app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine),
        ):
            with TestClient(create_app()) as client:
                yield client

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def sync(self, payload, headers=None):
        def filtered(_key, oldest, newest):
            if not isinstance(payload, list):
                return payload
            return [
                item for item in payload
                if isinstance(item, dict)
                and oldest.isoformat() <= str(item.get("id")) <= newest.isoformat()
            ] or payload[:0] if all(
                isinstance(item, dict) and str(item.get("id")) >= "2026-09-20"
                for item in payload
            ) else payload

        with patch.dict(os.environ, {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }), patch(
            "app.services.health._fetch_wellness", side_effect=filtered,
        ) as fetch:
            response = self.client.post(
                "/api/me/health/sync", headers=headers or self.owner,
            )
        return response, fetch

    def advance_past_cooldown(self) -> None:
        self.now += timedelta(minutes=6)

    def test_unauthenticated_access_is_rejected(self) -> None:
        self.assertEqual(self.client.get("/api/me/health").status_code, 401)
        self.assertEqual(self.client.post("/api/me/health/sync").status_code, 401)

    def test_unconfigured_is_explicit_and_never_fake_success(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            status = self.client.get("/api/me/health", headers=self.owner)
            sync = self.client.post("/api/me/health/sync", headers=self.owner)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["status"]["state"], "not_configured")
        self.assertFalse(status.json()["status"]["configured"])
        self.assertEqual(sync.status_code, 409)
        self.assertNotIn(FAKE_KEY, sync.text)

    def test_sync_idempotent_missing_null_and_empty_never_overwrites(self) -> None:
        payload = [
            {"id": "2026-12-17", "steps": 8000, "sleepSecs": 27000,
             "sleepScore": 88, "restingHR": 62, "avgSleepingHR": 58.5,
             "weight": 999, "unexpected": "discard-me"},
            {"id": "2026-12-18", "steps": None, "sleepSecs": None},
        ]
        response, fetch = self.sync(payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["synced_count"], 2)
        self.assertEqual(response.json()["status"]["state"], "ready")
        self.assertNotIn(FAKE_KEY, response.text)
        self.assertEqual(fetch.call_count, 3)  # 90-day backfill chunks
        self.assertEqual(fetch.call_args.args[0], FAKE_KEY)

        self.advance_past_cooldown()
        payload[0]["steps"] = None
        payload[0]["sleepScore"] = None
        response, _ = self.sync(payload)
        self.assertEqual(response.status_code, 200, response.text)

        with Session(self.engine) as db:
            count = db.execute(select(func.count()).select_from(HealthDaily)).scalar_one()
            self.assertEqual(count, 2)
        body = self.client.get("/api/me/health?days=7", headers=self.owner).json()
        by_date = {day["date"]: day for day in body["days"]}
        self.assertEqual(by_date["2026-12-17"]["steps"], 8000)
        self.assertEqual(by_date["2026-12-17"]["sleep_score"], 88.0)
        self.assertIsNone(by_date["2026-12-18"]["steps"])
        self.assertIsNone(by_date["2026-12-18"]["sleep_secs"])
        self.assertNotIn("weight", by_date["2026-12-17"])
        self.assertNotIn("unexpected", by_date["2026-12-17"])

        other = self.client.get("/api/me/health", headers=self.other).json()
        self.assertEqual(other["days"], [])

    def test_manual_sync_rate_limit(self) -> None:
        payload = [{"id": "2026-12-18", "steps": 100}]
        self.assertEqual(self.sync(payload)[0].status_code, 200)
        limited, fetch = self.sync(payload)
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited.headers)
        fetch.assert_not_called()

    def test_auth_and_network_failures_keep_old_data_and_sanitize_logs(self) -> None:
        self.assertEqual(self.sync([{"id": "2026-12-18", "steps": 123}])[0].status_code, 200)
        for code, state in (("auth_failed", "auth_failed"), ("network_error", "error")):
            with self.subTest(code=code):
                self.advance_past_cooldown()
                env = {
                    "INTERVALS_API_KEY": FAKE_KEY,
                    "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
                }
                with patch.dict(os.environ, env), patch(
                    "app.services.health._fetch_wellness",
                    side_effect=HealthSyncError(code),
                ), self.assertLogs("app.services.health", level="WARNING") as logs:
                    response = self.client.post("/api/me/health/sync", headers=self.owner)
                self.assertEqual(response.status_code, 502)
                self.assertNotIn(FAKE_KEY, response.text)
                self.assertNotIn(FAKE_KEY, "\n".join(logs.output))
                with patch.dict(os.environ, env):
                    body = self.client.get("/api/me/health", headers=self.owner).json()
                self.assertEqual(body["status"]["state"], state)
                self.assertEqual(body["status"]["last_error"], code)
                self.assertEqual(body["days"][0]["steps"], 123)

    def test_invalid_upstream_payload_is_rejected_without_writes(self) -> None:
        for payload in (
            {"id": "2026-12-18"},
            [{"id": "2026-02-30", "steps": 1}],
            [{"id": "2026-12-18", "steps": True}],
            [{"id": "2026-12-18", "sleepScore": 101}],
            [{"id": "2026-09-01", "steps": 1}],
        ):
            with self.subTest(payload=payload):
                self.advance_past_cooldown()
                response, _ = self.sync(payload)
                self.assertEqual(response.status_code, 502)
        with Session(self.engine) as db:
            count = db.execute(select(func.count()).select_from(HealthDaily)).scalar_one()
        self.assertEqual(count, 0)


class HealthSchedulerTests(unittest.TestCase):
    """Scheduled sync against isolated SQLite with a mocked upstream."""

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-health-sched-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path.resolve())
        with Session(self.engine) as db, db.begin():
            user = User(username="owner", password_hash=hash_password("x-password-1"))
            db.add(user)
            db.flush()
            self.user_id = user.id
        self.factory = sessionmaker(bind=self.engine)
        self.scheduler = HealthSyncScheduler(session_factory=self.factory)
        self.now = NOW
        self.enterContext(patch(
            "app.services.health.utc_now", side_effect=lambda: self.now,
        ))
        self.enterContext(patch.dict(os.environ, {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.user_id),
        }))

    def test_interval_trigger_and_no_early_resync(self) -> None:
        with patch(
            "app.services.health._fetch_wellness",
            side_effect=lambda _k, o, n: (
                [{"id": "2026-12-18", "steps": 100}]
                if o.isoformat() <= "2026-12-18" <= n.isoformat() else []
            ),
        ) as fetch:
            delay = self.scheduler.run_once(now=1000.0)
            self.assertEqual(fetch.call_count, 3)  # initial 90-day backfill
            self.assertEqual(delay, 2 * 60 * 60)
            self.scheduler.run_once(now=1000.0 + 3600)
            self.assertEqual(fetch.call_count, 3)  # not due yet
            self.now += timedelta(hours=2, minutes=1)
            self.scheduler.run_once(now=1000.0 + 2 * 3600)
            self.assertEqual(fetch.call_count, 4)  # 7-day increment only

    def test_failure_backoff_grows_and_caps(self) -> None:
        with patch(
            "app.services.health._fetch_wellness",
            side_effect=HealthSyncError("network_error"),
        ) as fetch:
            self.assertEqual(self.scheduler.run_once(now=0.0), 300)
            self.now += timedelta(minutes=6)
            self.assertEqual(self.scheduler.run_once(now=300.0), 600)
            self.now += timedelta(minutes=11)
            self.assertEqual(self.scheduler.run_once(now=900.0), 1200)
            self.assertEqual(fetch.call_count, 3)

    def test_unconfigured_skips_quietly_without_attempt_rows(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch(
            "app.services.health._fetch_wellness",
        ) as fetch:
            self.assertEqual(self.scheduler.run_once(now=0.0), 2 * 60 * 60)
            fetch.assert_not_called()
        with Session(self.engine) as db:
            self.assertIsNone(db.get(HealthSyncState, self.user_id))

    def test_auth_failed_stops_automatic_retries(self) -> None:
        with patch(
            "app.services.health._fetch_wellness",
            side_effect=HealthSyncError("auth_failed"),
        ) as fetch:
            self.scheduler.run_once(now=0.0)
            self.now += timedelta(hours=3)
            self.scheduler.run_once(now=2 * 3600.0)
            self.scheduler.run_once(now=4 * 3600.0)
            self.assertEqual(fetch.call_count, 1)  # state blocks auto retry

    def test_concurrent_manual_sync_is_not_duplicated(self) -> None:
        entered = threading.Event()
        release = threading.Event()
        calls = []

        def blocking_fetch(_key, oldest, newest):
            calls.append(1)
            entered.set()
            release.wait(timeout=10)
            if oldest.isoformat() <= "2026-12-18" <= newest.isoformat():
                return [{"id": "2026-12-18", "steps": 100}]
            return []

        with patch("app.services.health._fetch_wellness", side_effect=blocking_fetch):
            with Session(self.engine) as db:
                worker = threading.Thread(
                    target=lambda: sync_health(db, self.user_id), daemon=True,
                )
                worker.start()
                self.assertTrue(entered.wait(timeout=10))
                # Scheduler sees the per-user lock held and backs off quietly.
                delay = self.scheduler.run_once(now=0.0)
                self.assertEqual(len(calls), 1)
                self.assertLessEqual(delay, 60)
                release.set()
                worker.join(timeout=10)
        self.assertFalse(worker.is_alive())

    def test_startup_syncs_once_per_user(self) -> None:
        with patch(
            "app.services.health._fetch_wellness",
            side_effect=lambda _k, o, n: (
                [{"id": "2026-12-18", "steps": 100}]
                if o.isoformat() <= "2026-12-18" <= n.isoformat() else []
            ),
        ) as fetch, patch.multiple(
            "app.db.database", engine=self.engine, SessionLocal=self.factory,
        ):
            with TestClient(create_app()):
                deadline = time.monotonic() + 10
                while fetch.call_count < 3 and time.monotonic() < deadline:
                    time.sleep(0.05)
            self.assertEqual(fetch.call_count, 3)

class HealthBackfillTests(unittest.TestCase):
    """90-day initial backfill: chunked, resumable, never repeated."""

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-health-backfill-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path.resolve())
        with Session(self.engine) as db, db.begin():
            user = User(username="owner", password_hash=hash_password("x-password-1"))
            db.add(user)
            db.flush()
            self.user_id = user.id
        self.factory = sessionmaker(bind=self.engine)
        self.now = NOW
        self.enterContext(patch(
            "app.services.health.utc_now", side_effect=lambda: self.now,
        ))
        self.enterContext(patch.dict(os.environ, {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.user_id),
        }))
        self.windows: list[tuple[str, str]] = []

    def upstream(self, fail_on_call: int | None = None):
        calls = {"count": 0}

        def fetch(_key, oldest, newest):
            calls["count"] += 1
            self.windows.append((oldest.isoformat(), newest.isoformat()))
            if fail_on_call is not None and calls["count"] == fail_on_call:
                raise HealthSyncError("network_error")
            # One record per chunk; the middle chunk has missing sleep.
            day = newest.isoformat()
            return [{
                "id": day, "steps": 1000,
                "sleepSecs": None if calls["count"] == 2 else 27000,
                "sleepScore": None if calls["count"] == 2 else 85,
                "restingHR": 60,
            }]

        return fetch

    def run_sync(self, **kwargs):
        with Session(self.engine) as db:
            return sync_health(db, self.user_id, **kwargs)

    def row_count(self) -> int:
        with Session(self.engine) as db:
            return db.execute(
                select(func.count()).select_from(HealthDaily),
            ).scalar_one()

    def test_first_sync_backfills_90_days_in_chunks_then_incremental(self) -> None:
        with patch("app.services.health._fetch_wellness", side_effect=self.upstream()):
            result = self.run_sync()
        self.assertEqual(result.synced_count, 3)
        self.assertEqual(self.windows, [
            ("2026-09-20", "2026-10-19"),
            ("2026-10-20", "2026-11-18"),
            ("2026-11-19", "2026-12-18"),
        ])
        with Session(self.engine) as db:
            state = db.get(HealthSyncState, self.user_id)
            self.assertIsNotNone(state.backfill_completed_at)
            missing = db.get(HealthDaily, (self.user_id, "2026-11-18"))
            self.assertIsNone(missing.sleep_secs)  # missing stays NULL
            self.assertIsNone(missing.sleep_score)

        self.windows.clear()
        self.now += timedelta(minutes=6)
        with patch("app.services.health._fetch_wellness", side_effect=self.upstream()):
            self.run_sync()
        # Back to the 7-day increment; no repeated 90-day pull.
        self.assertEqual(self.windows, [("2026-12-12", "2026-12-18")])
        self.assertEqual(self.row_count(), 3)

    def test_existing_data_skips_auto_backfill_until_explicit(self) -> None:
        with Session(self.engine) as db, db.begin():
            db.add(HealthDaily(
                user_id=self.user_id, date="2026-12-18", steps=5,
                source="intervals", synced_at=NOW,
            ))
        with patch("app.services.health._fetch_wellness", side_effect=self.upstream()):
            self.run_sync()
        self.assertEqual(self.windows, [("2026-12-12", "2026-12-18")])

        self.windows.clear()
        self.now += timedelta(minutes=6)
        with patch("app.services.health._fetch_wellness", side_effect=self.upstream()):
            self.run_sync(backfill=True)
        self.assertEqual(len(self.windows), 3)
        self.assertEqual(self.windows[0][0], "2026-09-20")

    def test_failed_backfill_keeps_chunks_and_resumes_without_duplicates(self) -> None:
        with patch(
            "app.services.health._fetch_wellness",
            side_effect=self.upstream(fail_on_call=2),
        ):
            with self.assertRaises(HealthSyncError):
                self.run_sync()
        self.assertEqual(self.row_count(), 1)  # first chunk retained
        with Session(self.engine) as db:
            state = db.get(HealthSyncState, self.user_id)
            self.assertIsNone(state.backfill_completed_at)
            self.assertEqual(state.last_error, "network_error")

        self.now += timedelta(minutes=6)
        with patch("app.services.health._fetch_wellness", side_effect=self.upstream()):
            result = self.run_sync()
        self.assertEqual(result.synced_count, 3)
        self.assertEqual(self.row_count(), 3)  # resumed, no duplicates
        with Session(self.engine) as db:
            state = db.get(HealthSyncState, self.user_id)
            self.assertIsNotNone(state.backfill_completed_at)
            self.assertIsNone(state.last_error)


if __name__ == "__main__":
    unittest.main()
