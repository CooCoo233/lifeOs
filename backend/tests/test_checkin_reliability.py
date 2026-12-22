"""B2 server progress and B3 revision, idempotency, and v22 migration."""

import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.db import migrations
from app.db.database import create_db_engine, get_db
from app.db.migrations import MigrationError, migrate, require_current_schema
from app.main import app
from app.models import User
from tests.access_tokens import issue_access_token
from tests.run_isolated import prepare_fixture

NOW = datetime(2026, 11, 10, 4, tzinfo=UTC)
DAY = "2026-11-10"


class CheckinReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-checkin-reliability-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path.resolve())
        self.enterContext(patch("app.services.habit_rules.utc_now", return_value=NOW))
        with Session(self.engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused")
            other = User(username="other", password_hash="unused")
            db.add_all([owner, other])
            db.flush()
            self.owner = {"Authorization": f"Bearer {issue_access_token(db, owner.id)}"}
            self.other = {"Authorization": f"Bearer {issue_access_token(db, other.id)}"}

        def database():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = database
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def habit(self, name: str, settings: dict | None = None) -> str:
        response = self.client.post("/api/habits", headers=self.owner, json={"name": name, "createdAt": "2026-11-01"})
        self.assertEqual(response.status_code, 201, response.text)
        habit_id = response.json()["id"]
        if settings is not None:
            saved = self.client.put(f"/api/v2/items/habit/{habit_id}/settings", headers=self.owner, json=settings)
            self.assertEqual(saved.status_code, 200, saved.text)
        return habit_id

    def revision(self, habit_id: str, day: str = DAY) -> int:
        with self.engine.connect() as db:
            value = db.exec_driver_sql(
                "SELECT revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                (habit_id, day),
            ).scalar()
        return 0 if value is None else value

    def put(self, habit_id: str, body: dict, *, v2: bool = False, day: str = DAY, headers=None, revision=None):
        payload = dict(body)
        if revision is not None:
            payload["expected_revision"] = revision
        elif "expected_revision" not in payload:
            payload["expected_revision"] = self.revision(habit_id, day)
        if v2 and "operation_id" not in payload:
            payload["operation_id"] = str(uuid4())
        path = f"/api/v2/habits/{habit_id}/checkins/{day}" if v2 else f"/api/habits/{habit_id}/checkins/{day}"
        return self.client.put(path, headers=headers or self.owner, json=payload)

    def stored(self, habit_id: str, day: str = DAY):
        with self.engine.connect() as db:
            return db.exec_driver_sql(
                "SELECT state, value, completed, revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                (habit_id, day),
            ).one_or_none()

    def listed(self, habit_id: str, day: str = DAY):
        response = self.client.get(
            "/api/habits/checkins", headers=self.owner,
            params={"start_date": day, "end_date": day, "include_incomplete": "true"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return [row for row in response.json() if row["habitId"] == habit_id]

    def test_daily_multi_progress_undo_and_over_target(self) -> None:
        habit = self.habit("多次", {"expectation_kind": "manual", "frequency": {"type": "daily", "count": 3}, "habit_type": "one_step"})
        for value, state, completed in ((1, "expected", False), (2, "expected", False), (3, "actual", True)):
            response = self.put(habit, {"completed": completed, "value": value})
            self.assertEqual(response.status_code, 200, response.text)
            row = self.stored(habit)
            self.assertEqual((row.state, row.value, bool(row.completed)), (state, value, completed))
            listed = self.listed(habit)
            self.assertEqual(listed[0]["value"], value)
            self.assertEqual(listed[0]["state"], state)
        undo = self.put(habit, {"completed": False, "value": 2})
        self.assertEqual(undo.status_code, 200, undo.text)
        self.assertEqual(tuple(self.stored(habit))[:3], ("expected", 2, 0))
        over = self.put(habit, {"completed": False, "value": 4})
        self.assertEqual(over.status_code, 422, over.text)
        self.assertEqual(over.json()["detail"]["code"], "count_exceeds_target")
        self.assertEqual(self.stored(habit).value, 2)
        audits = self.client.get("/api/v2/history/events", headers=self.owner, params={"start_date": DAY, "end_date": DAY})
        self.assertEqual(audits.status_code, 200, audits.text)
        values = []
        for item in audits.json()["items"]:
            after = item.get("after") or {}
            if item.get("subject_key") == habit and "value" in after:
                values.append(after["value"])
        self.assertEqual(values.count(1) >= 1 and values.count(2) >= 1, True)

    def test_continuous_partial_exact_and_undo(self) -> None:
        habit = self.habit("持续", {
            "expectation_kind": "manual", "habit_type": "continuous", "daily_target": 20, "unit": "分钟",
        })
        partial = self.put(habit, {"completed": False, "value": 8})
        self.assertEqual(partial.status_code, 200, partial.text)
        self.assertEqual(tuple(self.stored(habit))[:3], ("expected", 8, 0))
        done = self.put(habit, {"completed": True})
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual(tuple(self.stored(habit))[:3], ("actual", 20, 1))
        undo = self.put(habit, {"completed": False})
        self.assertEqual(undo.status_code, 200, undo.text)
        self.assertEqual(tuple(self.stored(habit))[:3], ("expected", 8, 0))
        exact = self.put(habit, {"completed": False, "state": "expected", "value": 6.5})
        self.assertEqual(exact.status_code, 200, exact.text)
        self.assertEqual(self.stored(habit).value, 6.5)
        self.assertEqual(self.stored(habit).state, "expected")

    def test_history_does_not_treat_partial_as_missed_or_complete(self) -> None:
        habit = self.habit("多次", {"expectation_kind": "manual", "frequency": {"type": "daily", "count": 3}, "habit_type": "one_step"})
        self.assertEqual(self.put(habit, {"completed": False, "value": 1}).status_code, 200)
        row = self.stored(habit)
        self.assertEqual(row.state, "expected")
        self.assertFalse(row.completed)
        stats = self.client.get("/api/habits/stats", headers=self.owner, params={"start_date": DAY, "end_date": DAY})
        self.assertEqual(stats.status_code, 200, stats.text)
        completed_only = self.client.get(
            "/api/habits/checkins", headers=self.owner, params={"start_date": DAY, "end_date": DAY},
        ).json()
        self.assertEqual([item for item in completed_only if item["habitId"] == habit], [])

    def test_revision_concurrency_missing_token_and_idempotency(self) -> None:
        habit = self.habit("版本")
        missing = self.client.put(f"/api/habits/{habit}/checkins/{DAY}", headers=self.owner, json={"completed": True})
        self.assertEqual(missing.status_code, 422, missing.text)
        self.assertEqual(missing.json()["detail"]["code"], "expected_revision_required")
        self.assertEqual(missing.json()["detail"]["current"]["revision"], 0)
        operation = str(uuid4())
        first = self.put(habit, {"completed": True, "operation_id": operation}, v2=True, revision=0)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["checkin"]["revision"], 1)
        replay = self.put(habit, {"completed": True, "operation_id": operation}, v2=True, revision=0)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertTrue(replay.json()["replayed"])
        self.assertEqual(self.revision(habit), 1)
        conflict = self.put(habit, {"completed": False, "operation_id": operation}, v2=True, revision=0)
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()["detail"]["code"], "operation_id_conflict")
        stale_id = str(uuid4())
        stale = self.put(habit, {"completed": False, "operation_id": stale_id}, v2=True, revision=0)
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertEqual(stale.json()["detail"]["code"], "revision_conflict")
        self.assertEqual(stale.json()["detail"]["current"]["revision"], 1)
        with self.engine.connect() as db:
            recorded = db.exec_driver_sql("SELECT count(*) FROM audit_events WHERE id = ?", (stale_id,)).scalar_one()
        self.assertEqual(recorded, 0)
        reused = self.put(habit, {"completed": False, "operation_id": stale_id}, v2=True, revision=1)
        self.assertEqual(reused.status_code, 200, reused.text)
        self.assertEqual(self.revision(habit), 2)
        v1 = self.put(habit, {"completed": True, "operation_id": str(uuid4())}, revision=2)
        self.assertEqual(v1.status_code, 200, v1.text)
        self.assertEqual(v1.json()["revision"], 3)
        later = self.put(habit, {"completed": True, "operation_id": operation}, v2=True, revision=0)
        self.assertEqual(later.status_code, 200, later.text)
        self.assertEqual(later.json()["checkin"]["value"], first.json()["checkin"]["value"])
        self.assertEqual(later.json()["current"]["revision"], 3)
        receipt = self.client.get(f"/api/v2/operations/{operation}", headers=self.owner)
        self.assertEqual(receipt.status_code, 200, receipt.text)
        self.assertEqual(receipt.json()["checkin"]["revision"], 1)
        self.assertEqual(receipt.json()["current"]["revision"], 3)
        other = self.client.put(
            f"/api/habits/{habit}/checkins/{DAY}", headers=self.other,
            json={"completed": False, "expected_revision": 3},
        )
        self.assertEqual(other.status_code, 404)

    def test_v21_upgrade_backfill_and_old_app_refusal(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-v22-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "upgrade.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        with patch.object(migrations, "CURRENT_VERSION", 21):
            self.assertEqual(migrate(engine), 21)
        with engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users (id, username, password_hash) VALUES (1, 'owner', 'x')")
            db.exec_driver_sql(
                "INSERT INTO habits (id, user_id, name, created_on) VALUES ('h1', 1, '旧', '2026-11-01')"
            )
            db.exec_driver_sql(
                "INSERT INTO habit_rule_versions (habit_id, effective_from, status, name, frequency_kind) "
                "VALUES ('h1', '2026-11-01', 'active', '旧', 'daily')"
            )
            db.exec_driver_sql(
                "INSERT INTO habit_checkins (habit_id, checkin_date, completed, user_id, state, value) "
                "VALUES ('h1', '2026-11-09', 0, 1, 'expected', 1)"
            )
        self.assertEqual(migrate(engine), 22)
        require_current_schema(engine)
        with engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 22)
            self.assertEqual(tuple(db.exec_driver_sql("SELECT revision, state, completed, value FROM habit_checkins").one()), (1, "expected", 0, 1))
            self.assertIsNone(db.exec_driver_sql("PRAGMA foreign_key_check").first())
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
        with patch.object(migrations, "CURRENT_VERSION", 21):
            with self.assertRaises(MigrationError):
                migrate(engine)
            with self.assertRaises(MigrationError):
                require_current_schema(engine)

    def test_fault_rolls_back_revision(self) -> None:
        habit = self.habit("故障")
        self.assertEqual(self.put(habit, {"completed": True}, revision=0).status_code, 200)

        def fail(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("UPDATE HABIT_CHECKINS"):
                raise RuntimeError("injected")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            with self.assertRaises(RuntimeError):
                self.put(habit, {"completed": False}, revision=1)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        row = self.stored(habit)
        self.assertEqual((row.state, bool(row.completed), row.revision), ("actual", True, 1))
