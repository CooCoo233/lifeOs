"""Health sync owner isolation (scheme 3): deploy key only for configured owner."""

from __future__ import annotations

import os
import unittest
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.db.database import create_db_engine
from app.main import create_app
from app.models import HealthDaily, User
from app.models.health import HealthSyncState
from app.services.health import HealthSyncError, resolve_health_owner_user_id, sync_health
from app.services.health_scheduler import HealthSyncScheduler
from tests.access_tokens import issue_access_token
from tests.run_isolated import prepare_fixture

FAKE_KEY = "fake-intervals-key-for-tests-only"
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


class HealthOwnerIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("health-owner-password")

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-health-owner-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path.resolve())
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash)
                     for name in ("health_owner", "health_other")]
            db.add_all(users)
            db.flush()
            self.owner_id = users[0].id
            self.other_id = users[1].id
            self.owner = {"Authorization": f"Bearer {issue_access_token(db, users[0].id)}"}
            self.other = {"Authorization": f"Bearer {issue_access_token(db, users[1].id)}"}
        self.lifecycle = ExitStack()
        self.addCleanup(self.lifecycle.close)
        self.client = self.lifecycle.enter_context(self.running_app(self.engine))
        self.now = NOW
        self.enterContext(patch("app.services.health.utc_now", side_effect=lambda: self.now))

    @staticmethod
    @contextmanager
    def running_app(engine: Engine) -> Iterator[TestClient]:
        with patch.multiple(
            "app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine),
        ):
            with TestClient(create_app()) as client:
                yield client

    def test_owner_config_fail_closed(self) -> None:
        with Session(self.engine) as db:
            for raw in ("", "  ", "abc", "0", "-1", "1,2", "1 2", "01"):
                with self.subTest(raw=raw):
                    with patch.dict(os.environ, {"LIFEOS_HEALTH_OWNER_USER_ID": raw}, clear=False):
                        self.assertIsNone(resolve_health_owner_user_id(db))
            with patch.dict(os.environ, {"LIFEOS_HEALTH_OWNER_USER_ID": "999999"}, clear=False):
                self.assertIsNone(resolve_health_owner_user_id(db))
            with patch.dict(os.environ, {"LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id)}):
                self.assertEqual(resolve_health_owner_user_id(db), self.owner_id)

    def test_non_owner_cannot_sync_even_with_key(self) -> None:
        env = {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }
        def filtered(_key, oldest, newest):
            day = "2026-12-18"
            return [{"id": day, "steps": 10}] if oldest.isoformat() <= day <= newest.isoformat() else []

        with patch.dict(os.environ, env), patch(
            "app.services.health._fetch_wellness", side_effect=filtered,
        ) as fetch:
            denied = self.client.post("/api/me/health/sync", headers=self.other)
            self.assertEqual(denied.status_code, 409, denied.text)
            fetch.assert_not_called()
            allowed = self.client.post("/api/me/health/sync", headers=self.owner)
            self.assertEqual(allowed.status_code, 200, allowed.text)
            self.assertGreater(fetch.call_count, 0)

        with patch.dict(os.environ, env):
            body = self.client.get("/api/me/health", headers=self.other).json()
        self.assertFalse(body["status"]["configured"])
        self.assertEqual(body["status"]["state"], "not_configured")
        self.assertEqual(body["days"], [])

    def test_scheduler_only_syncs_owner(self) -> None:
        env = {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }
        factory = sessionmaker(bind=self.engine)
        scheduler = HealthSyncScheduler(session_factory=factory, interval_seconds=1200)
        with patch.dict(os.environ, env), patch(
            "app.services.health._fetch_wellness",
            side_effect=lambda _k, o, n: (
                [{"id": "2026-12-18", "steps": 42}]
                if o.isoformat() <= "2026-12-18" <= n.isoformat() else []
            ),
        ) as fetch:
            scheduler.run_once(now=1000.0)
            self.assertGreater(fetch.call_count, 0)

        with Session(self.engine) as db:
            owner_rows = db.scalar(
                select(func.count()).select_from(HealthDaily).where(HealthDaily.user_id == self.owner_id)
            )
            other_rows = db.scalar(
                select(func.count()).select_from(HealthDaily).where(HealthDaily.user_id == self.other_id)
            )
            self.assertGreater(owner_rows, 0)
            self.assertEqual(other_rows, 0)

    def test_scheduler_skips_when_owner_missing(self) -> None:
        factory = sessionmaker(bind=self.engine)
        scheduler = HealthSyncScheduler(session_factory=factory)
        with patch.dict(os.environ, {"INTERVALS_API_KEY": FAKE_KEY}, clear=True), patch(
            "app.services.health._fetch_wellness",
        ) as fetch:
            delay = scheduler.run_once(now=0.0)
            fetch.assert_not_called()
            self.assertEqual(delay, scheduler._interval)

    def test_existing_non_owner_data_is_preserved(self) -> None:
        synced = NOW
        with Session(self.engine) as db, db.begin():
            db.add(HealthDaily(
                user_id=self.other_id, date="2026-12-01", steps=7, sleep_secs=None,
                sleep_score=None, resting_hr=None, avg_sleeping_hr=None, source="intervals",
                synced_at=synced,
            ))
        env = {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }
        def filtered(_key, oldest, newest):
            day = "2026-12-18"
            return [{"id": day, "steps": 10}] if oldest.isoformat() <= day <= newest.isoformat() else []

        with patch.dict(os.environ, env), patch(
            "app.services.health._fetch_wellness", side_effect=filtered,
        ):
            self.assertEqual(self.client.post("/api/me/health/sync", headers=self.other).status_code, 409)
            self.assertEqual(self.client.post("/api/me/health/sync", headers=self.owner).status_code, 200)

        with patch.dict(os.environ, env):
            body = self.client.get("/api/me/health", headers=self.other).json()
        self.assertEqual(body["days"][0]["steps"], 7)

    def test_denied_sync_does_not_write_before_ownership(self) -> None:
        """Ownership failure must not record a sync attempt."""
        def states():
            with Session(self.engine) as db:
                return [
                    (row.user_id, row.last_error, row.last_attempt_at)
                    for row in db.scalars(select(HealthSyncState).order_by(HealthSyncState.user_id))
                ]

        self.assertEqual(states(), [])
        env = {
            "INTERVALS_API_KEY": FAKE_KEY,
            "LIFEOS_HEALTH_OWNER_USER_ID": str(self.owner_id),
        }
        with patch.dict(os.environ, env), patch("app.services.health._fetch_wellness") as fetch:
            denied = self.client.post("/api/me/health/sync", headers=self.other)
            self.assertEqual(denied.status_code, 409, denied.text)
            fetch.assert_not_called()
        self.assertEqual(states(), [])

        with patch.dict(os.environ, {"INTERVALS_API_KEY": FAKE_KEY}, clear=False), patch(
            "app.services.health._fetch_wellness",
        ) as fetch:
            os.environ.pop("LIFEOS_HEALTH_OWNER_USER_ID", None)
            denied = self.client.post("/api/me/health/sync", headers=self.owner)
            self.assertEqual(denied.status_code, 409, denied.text)
            fetch.assert_not_called()
        self.assertEqual(states(), [])

        with Session(self.engine) as db:
            with self.assertRaises(HealthSyncError):
                sync_health(db, self.other_id, backfill=True)
        self.assertEqual(states(), [])
