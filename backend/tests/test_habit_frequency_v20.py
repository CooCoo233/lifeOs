"""V20 habit frequency/type, settings round-trip, recommendation templates."""

import unittest
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import migrations
from app.db.database import create_db_engine, get_db
from app.db.migrations import CURRENT_VERSION, migrate, require_current_schema
from app.main import app
from app.models import User
from tests.access_tokens import issue_access_token
from tests.run_isolated import prepare_fixture

ICONS = {"star", "sport", "run", "read", "study", "rise", "water", "sleep",
         "meal", "work", "write", "meditate", "music", "money", "health", "home"}


class MigrationV20Tests(unittest.TestCase):
    def test_v19_rows_default_daily_and_type_inference(self) -> None:
        # Dispose before TemporaryDirectory cleanup. On Windows, SQLite keeps the
        # file locked while the engine pool holds connections; exiting a
        # TemporaryDirectory context before dispose raises WinError 32.
        # unittest addCleanup is LIFO, so dispose runs before directory cleanup.
        work = TemporaryDirectory(prefix="lifeos-v20-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        with patch.object(migrations, "CURRENT_VERSION", 19):
            self.assertEqual(migrate(engine), 19)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (id, username, password_hash) VALUES (7, 'owner', 'hash')")
            rows = [
                ("plain", None, None, 0),        # no target -> one_step
                ("amount", 20, "页", 0),          # target > 1 -> continuous
                ("reps", 3, "次", 1),             # multi repetitions -> one_step
                ("single", 1, "次", 0),           # target == 1 -> one_step
            ]
            for item_id, target, unit, multi in rows:
                connection.exec_driver_sql(
                    "INSERT INTO item_settings "
                    "(item_id, user_id, item_kind, daily_target, unit, multi) "
                    "VALUES (?, 7, 'habit', ?, ?, ?)", (item_id, target, unit, multi))
        self.assertEqual(CURRENT_VERSION, 22)
        # v19 rows must reach the live schema (v21), not stop at the v20 step.
        self.assertEqual(migrate(engine), CURRENT_VERSION)
        require_current_schema(engine)
        self.assertEqual(migrate(engine), CURRENT_VERSION)  # idempotent no-op
        with engine.connect() as connection:
            got = {row[0]: tuple(row[1:]) for row in connection.exec_driver_sql(
                "SELECT item_id, frequency_type, frequency_value, habit_type "
                "FROM item_settings")}
        self.assertEqual(got, {
            "plain": ("daily", 1, "one_step"),
            "amount": ("daily", 1, "continuous"),
            "reps": ("daily", 1, "one_step"),
            "single": ("daily", 1, "one_step"),
        })
        # DB-level range checks reject out-of-bound combinations.
        with engine.begin() as connection:
            for bad in (("daily", 4), ("weekly", 21), ("monthly", 32),
                        ("interval", 1), ("interval", 31), ("weekly", 0)):
                with self.subTest(bad=bad), self.assertRaises(Exception):
                    connection.exec_driver_sql(
                        "UPDATE item_settings SET frequency_type = ?, frequency_value = ? "
                        "WHERE item_id = 'plain'", bad)

class FrequencyApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-v20-api-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        prepare_fixture(engine, path.resolve())
        self.enterContext(patch("app.services.habit_rules.utc_now",
                                return_value=datetime(2026, 12, 20, tzinfo=UTC)))
        with Session(engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused")
            db.add(owner)
            db.flush()
            self.owner = {"Authorization": f"Bearer {issue_access_token(db, owner.id)}"}

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        habit = self.client.post("/api/habits", headers=self.owner, json={"name": "跑步"})
        self.assertEqual(habit.status_code, 201, habit.text)
        self.url = f"/api/v2/items/habit/{habit.json()['id']}/settings"

    def test_settings_defaults_round_trip_and_interval_one_normalises(self) -> None:
        defaults = self.client.get(self.url, headers=self.owner).json()
        self.assertEqual(defaults["frequency"],
                         {"type": "daily", "count": 1, "interval_days": None})
        self.assertEqual(defaults["habit_type"], "one_step")
        daily = lambda n: {"type": "daily", "count": n, "interval_days": None}
        for body, expected in (
            ({"frequency": daily(3), "habit_type": "continuous",
              "daily_target": 8, "unit": "杯"}, (daily(3), "continuous")),
            ({"frequency": {"type": "weekly", "count": 20}}, 
             ({"type": "weekly", "count": 20, "interval_days": None}, "one_step")),
            ({"frequency": {"type": "monthly", "count": 31}},
             ({"type": "monthly", "count": 31, "interval_days": None}, "one_step")),
            ({"frequency": {"type": "interval", "count": 1, "interval_days": 2}},
             ({"type": "interval", "count": 1, "interval_days": 2}, "one_step")),
            ({"frequency": {"type": "interval", "interval_days": 30}},
             ({"type": "interval", "count": 1, "interval_days": 30}, "one_step")),
            ({"frequency": {"type": "interval", "interval_days": 1}}, (daily(1), "one_step")),
        ):
            with self.subTest(body=body):
                response = self.client.put(self.url, headers=self.owner, json=body)
                self.assertEqual(response.status_code, 200, response.text)
                saved = response.json()
                self.assertEqual((saved["frequency"], saved["habit_type"]), expected)
                self.assertEqual(self.client.get(self.url, headers=self.owner).json(), saved)

    def test_frequency_bounds_rejected(self) -> None:
        for frequency in (
            {"type": "daily", "count": 0}, {"type": "daily", "count": 4},
            {"type": "weekly", "count": 0}, {"type": "weekly", "count": 21},
            {"type": "monthly", "count": 0}, {"type": "monthly", "count": 32},
            {"type": "interval", "interval_days": 0},
            {"type": "interval", "interval_days": 31},
            {"type": "interval"},  # missing interval_days
            {"type": "interval", "count": 2, "interval_days": 2},
            {"type": "daily", "count": 1, "interval_days": 2},
            {"type": "yearly", "count": 1},
            {"type": "weekly", "count": 1.5},
        ):
            with self.subTest(frequency=frequency):
                self.assertEqual(self.client.put(
                    self.url, headers=self.owner, json={"frequency": frequency}).status_code, 422)
        self.assertEqual(self.client.put(
            self.url, headers=self.owner, json={"habit_type": "sometimes"}).status_code, 422)

    def test_recommendations_by_scope(self) -> None:
        expected_categories = {
            "habit": {"运动健康", "生活作息"},
            "plan": {"生活安排"},
            "task": {"工作效率"},
            "goal": {"财务管理"},
            "longterm": {"学习成长"},
        }
        for scope, categories in expected_categories.items():
            with self.subTest(scope=scope):
                response = self.client.get("/api/v2/recommendations",
                                           headers=self.owner, params={"scope": scope})
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
                self.assertEqual(payload["scope"], scope)
                items = payload["items"]
                self.assertTrue(items)
                self.assertEqual({item["category_label"] for item in items}, categories)
                for item in items:
                    self.assertEqual(item["scope"], scope)
                    self.assertIn(item["icon"], ICONS)
                    self.assertTrue(item["create_via"].startswith("POST /api/"))
                    for child in item["derived_habits"] + item["associated_habits"]:
                        self.assertIn(child["icon"], ICONS)
        # Long-term templates derive habits with cumulative stage thresholds.
        longterm = self.client.get("/api/v2/recommendations", headers=self.owner,
                                   params={"scope": "longterm"}).json()["items"]
        for item in longterm:
            self.assertTrue(item["derived_habits"])
            self.assertEqual([s["threshold_value"] for s in item["stage_thresholds"]], [30, 60])
            self.assertTrue(all(s["cumulative"] for s in item["stage_thresholds"]))
        # Goal templates associate a 记账 habit and cumulative milestones.
        goals = self.client.get("/api/v2/recommendations", headers=self.owner,
                                params={"scope": "goal"}).json()["items"]
        for item in goals:
            self.assertIn("记账", "".join(h["title"] for h in item["associated_habits"]))
            self.assertTrue(item["milestones"])
            self.assertTrue(all(m["cumulative"] for m in item["milestones"]))
        # Invalid / missing scope and unauthenticated access are rejected.
        self.assertEqual(self.client.get("/api/v2/recommendations", headers=self.owner,
                                         params={"scope": "bogus"}).status_code, 422)
        self.assertEqual(self.client.get("/api/v2/recommendations",
                                         headers=self.owner).status_code, 422)
        self.assertEqual(self.client.get("/api/v2/recommendations",
                                         params={"scope": "habit"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
