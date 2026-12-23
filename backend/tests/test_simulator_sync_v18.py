"""V18 simulator sync: migration, item settings, check-in states, thresholds."""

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

TODAY = "2026-11-10"


class MigrationV18Tests(unittest.TestCase):
    def test_v9_checkins_backfill_state_by_completed_and_upgrade_to_v18(self) -> None:
        # Dispose before TemporaryDirectory cleanup. On Windows, SQLite keeps the
        # file locked while the engine pool holds connections; exiting a
        # TemporaryDirectory context before dispose raises WinError 32.
        # unittest addCleanup is LIFO, so dispose runs before directory cleanup.
        work = TemporaryDirectory(prefix="lifeos-v18-")
        self.addCleanup(work.cleanup)
        path = Path(work.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        with patch.object(migrations, "CURRENT_VERSION", 9):
            self.assertEqual(migrate(engine), 9)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (id, username, password_hash) VALUES (7, 'owner', 'hash')"
            )
            connection.exec_driver_sql(
                "INSERT INTO habits (id, user_id, name, created_on) "
                "VALUES ('h7', 7, '阅读', '2026-11-01')"
            )
            connection.exec_driver_sql(
                "INSERT INTO habit_rule_versions "
                "(habit_id, effective_from, status, name, frequency_kind) "
                "VALUES ('h7', '2026-11-01', 'active', '阅读', 'daily')"
            )
            connection.exec_driver_sql(
                "INSERT INTO habit_checkins (habit_id, checkin_date, completed) "
                "VALUES ('h7', '2026-11-02', 1), ('h7', '2026-11-03', 0)"
            )
        self.assertEqual(CURRENT_VERSION, 22)
        self.assertEqual(migrate(engine), CURRENT_VERSION)
        require_current_schema(engine)
        self.assertEqual(migrate(engine), CURRENT_VERSION)  # repeated upgrade is a no-op
        with engine.connect() as connection:
            states = connection.exec_driver_sql(
                "SELECT checkin_date, completed, state, value FROM habit_checkins ORDER BY checkin_date"
            ).all()
            self.assertEqual(
                [tuple(row) for row in states],
                [("2026-11-02", 1, "actual", None), ("2026-11-03", 0, "missed", None)],
            )
            columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(item_settings)")}
            self.assertTrue({"item_id", "user_id", "item_kind", "expectation_kind",
                             "expectation_from", "expectation_until", "daily_target", "unit",
                             "multi", "goal_id", "longterm_id", "updated_at"} <= columns)
            for table in ("milestones", "plan_phases"):
                columns = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
                self.assertTrue({"threshold_kind", "threshold_value", "threshold_unit",
                                 "threshold_sources", "include_history", "manual_done"} <= columns)

class SimulatorSyncApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-v18-api-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.engine = engine
        self.addCleanup(engine.dispose)
        prepare_fixture(engine, path.resolve())
        self.enterContext(patch("app.services.habit_rules.utc_now",
                                return_value=datetime(2026, 11, 10, tzinfo=UTC)))
        with Session(engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused")
            other = User(username="other", password_hash="unused")
            db.add_all([owner, other])
            db.flush()
            self.owner = {"Authorization": f"Bearer {issue_access_token(db, owner.id)}"}
            self.other = {"Authorization": f"Bearer {issue_access_token(db, other.id)}"}

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2026, 11, 1, tzinfo=UTC)):
            response = self.client.post("/api/habits", headers=self.owner, json={"name": "阅读"})
        self.assertEqual(response.status_code, 201)
        self.habit_id = response.json()["id"]

    def checkin(self, day: str, body: dict, habit_id: str | None = None):
        target = habit_id or self.habit_id
        payload = dict(body)
        if "expected_revision" not in payload:
            with self.engine.connect() as db:
                revision = db.exec_driver_sql(
                    "SELECT revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                    (target, day),
                ).scalar()
            payload["expected_revision"] = 0 if revision is None else revision
        return self.client.put(
            f"/api/habits/{target}/checkins/{day}",
            headers=self.owner, json=payload,
        )

    def test_settings_crud_defaults_validation_and_ownership(self) -> None:
        url = f"/api/v2/items/habit/{self.habit_id}/settings"
        response = self.client.get(url, headers=self.owner)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["expectation_kind"], "manual")
        self.assertFalse(response.json()["persisted"])
        self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)

        goal = self.client.post("/api/v2/goals", headers=self.owner,
                                json={"name": "读完一本书", "start_date": "2026-11-01"})
        self.assertEqual(goal.status_code, 201)
        plan = self.client.post("/api/v2/plans", headers=self.owner, json={
            "name": "长期阅读", "kind": "ongoing", "start_date": "2026-11-01",
        })
        self.assertEqual(plan.status_code, 201)

        body = {
            "expectation_kind": "staged", "expectation_from": "2026-11-10",
            "expectation_until": "2026-12-01", "daily_target": 20, "unit": "页",
            "multi": True, "goal_id": goal.json()["id"], "longterm_id": plan.json()["id"],
        }
        response = self.client.put(url, headers=self.owner, json=body)
        self.assertEqual(response.status_code, 200)
        saved = response.json()
        self.assertTrue(saved["persisted"])
        self.assertEqual(saved["daily_target"], 20)
        self.assertEqual(saved["unit"], "页")
        self.assertTrue(saved["multi"])
        self.assertEqual(self.client.get(url, headers=self.owner).json(), saved)

        for invalid in (
            {"expectation_kind": "manual", "expectation_until": "2026-12-01"},
            {"expectation_kind": "staged"},
            {"expectation_kind": "long", "expectation_until": "2026-12-01"},
            {"goal_id": "missing-goal"},
        ):
            with self.subTest(invalid=invalid):
                expected = 404 if "goal_id" in invalid else 422
                self.assertEqual(
                    self.client.put(url, headers=self.owner, json=invalid).status_code, expected,
                )
        # Failed writes did not replace the stored settings.
        self.assertEqual(self.client.get(url, headers=self.owner).json(), saved)

    def test_convert_moves_settings_only_and_settings_follow(self) -> None:
        url = f"/api/v2/items/habit/{self.habit_id}/settings"
        put = self.client.put(url, headers=self.owner, json={
            "expectation_kind": "long", "expectation_from": "2026-11-10",
            "daily_target": 5, "unit": "公里",
        })
        self.assertEqual(put.status_code, 200, put.text)
        response = self.client.post(
            f"/api/v2/items/habit/{self.habit_id}/convert",
            headers=self.owner, json={"target_kind": "task"},
        )
        self.assertEqual(response.status_code, 200)
        converted = response.json()
        self.assertEqual((converted["from_kind"], converted["to_kind"]), ("habit", "task"))
        self.assertFalse(converted["entity_migrated"])
        self.assertEqual(converted["settings"]["item_kind"], "task")
        self.assertEqual(converted["settings"]["daily_target"], 5)
        self.assertEqual(converted["settings"]["expectation_kind"], "long")
        # Reachable under the new kind (and the entity's own kind), not others.
        self.assertEqual(
            self.client.get(f"/api/v2/items/task/{self.habit_id}/settings",
                            headers=self.owner).status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/v2/items/plan/{self.habit_id}/settings",
                            headers=self.owner).status_code, 404)

    def test_checkin_state_value_and_date_rules(self) -> None:
        response = self.checkin("2026-11-08", {"state": "actual", "value": 12.5})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["completed"], True)
        self.assertEqual(response.json()["state"], "actual")
        self.assertEqual(response.json()["value"], 12.5)

        for day, state in (("2026-11-07", "expected"), ("2026-11-06", "missed"),
                           (TODAY, "skipped")):
            response = self.checkin(day, {"state": state})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["completed"], False)
            self.assertEqual(response.json()["state"], state)

        # Past days cannot become skipped; future days only allow skipped.
        self.assertEqual(self.checkin("2026-11-05", {"state": "skipped"}).status_code, 422)
        for state in ("actual", "expected", "missed"):
            self.assertEqual(self.checkin("2026-11-12", {"state": state}).status_code, 422)
        self.assertEqual(self.checkin("2026-11-12", {"completed": True}).status_code, 422)
        response = self.checkin("2026-11-12", {"state": "skipped"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["state"], "skipped")
        # Withdrawing the planned exception returns to expected.
        response = self.checkin("2026-11-12", {"state": "expected"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["state"], "expected")

        # completed/state must agree; legacy completed-only bodies still work.
        self.assertEqual(
            self.checkin("2026-11-04", {"completed": True, "state": "missed"}).status_code, 422)
        response = self.checkin("2026-11-04", {"completed": True})
        self.assertEqual(response.json()["state"], "actual")
        response = self.checkin("2026-11-04", {"completed": False})
        self.assertEqual(response.json()["state"], "missed")
        self.assertEqual(response.json()["completed"], False)

        rows = self.client.get(
            "/api/habits/checkins", headers=self.owner,
            params={"start_date": "2026-11-06", "end_date": "2026-11-08",
                    "include_incomplete": True},
        ).json()
        self.assertEqual([row["state"] for row in rows], ["missed", "expected", "actual"])

    def test_threshold_progress_counts_actual_only(self) -> None:
        goal = self.client.post("/api/v2/goals", headers=self.owner,
                                json={"name": "目标", "start_date": "2026-11-01"}).json()
        milestone = self.client.post(
            f"/api/v2/goals/{goal['id']}/milestones", headers=self.owner, json={
                "name": "读满三次", "threshold_kind": "count", "threshold_value": 3,
                "threshold_sources": [{"kind": "habit", "id": self.habit_id}],
                "include_history": True,
            },
        )
        self.assertEqual(milestone.status_code, 201, milestone.text)
        milestone = milestone.json()
        self.assertEqual(milestone["threshold_kind"], "count")
        self.assertEqual(milestone["threshold_sources"],
                         [{"kind": "habit", "id": self.habit_id, "amount_per": None}])
        self.assertTrue(milestone["include_history"])

        self.checkin("2026-11-02", {"state": "actual", "value": 10})
        self.checkin("2026-11-03", {"state": "actual", "value": 15})
        self.checkin("2026-11-04", {"state": "expected"})  # never counts
        self.checkin("2026-11-05", {"state": "missed"})
        progress = self.client.get(
            f"/api/v2/milestones/{milestone['id']}/threshold-progress", headers=self.owner,
        ).json()
        self.assertEqual(progress["current"], 2)
        self.assertEqual(progress["target"], 3)
        self.assertFalse(progress["reached"])
        self.assertEqual(progress["sources"][0]["count"], 2)
        self.assertEqual(progress["sources"][0]["total"], 25)

        self.checkin("2026-11-06", {"state": "actual"})
        progress = self.client.get(
            f"/api/v2/milestones/{milestone['id']}/threshold-progress", headers=self.owner,
        ).json()
        self.assertEqual(progress["current"], 3)
        self.assertTrue(progress["reached"])

        # Edit pass-through: manual_done reaches regardless of the count.
        edited = self.client.patch(
            f"/api/v2/milestones/{milestone['id']}", headers=self.owner, json={
                "expected_revision": milestone["revision"], "threshold_value": 99,
                "manual_done": True,
            },
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertTrue(edited.json()["manual_done"])
        progress = self.client.get(
            f"/api/v2/milestones/{milestone['id']}/threshold-progress", headers=self.owner,
        ).json()
        self.assertTrue(progress["reached"])
        self.assertEqual(progress["target"], 99)

    def test_phase_threshold_sum_window_and_amount_per(self) -> None:
        plan = self.client.post("/api/v2/plans", headers=self.owner, json={
            "name": "长期计划", "kind": "staged", "start_date": "2026-11-01",
        }).json()
        phase = self.client.post(
            f"/api/v2/plans/{plan['id']}/phases", headers=self.owner, json={
                "name": "第一阶段", "start_date": "2026-11-01",
                "threshold_kind": "sum", "threshold_value": 20, "threshold_unit": "页",
                "threshold_sources": [{"kind": "habit", "id": self.habit_id, "amountPer": 5}],
                "include_history": False, "threshold_since": "2026-11-05",
            },
        )
        self.assertEqual(phase.status_code, 201, phase.text)
        phase = phase.json()
        self.assertEqual(phase["threshold_unit"], "页")
        self.assertEqual(phase["threshold_since"], "2026-11-05")

        self.checkin("2026-11-02", {"state": "actual"})   # before window: excluded
        self.checkin("2026-11-06", {"state": "actual"})
        self.checkin("2026-11-07", {"state": "expected"})  # never counts
        self.checkin("2026-11-08", {"state": "actual"})
        progress = self.client.get(
            f"/api/v2/phases/{phase['id']}/threshold-progress", headers=self.owner,
        ).json()
        self.assertEqual(progress["window_from"], "2026-11-05")
        self.assertEqual(progress["sources"][0]["count"], 2)
        self.assertEqual(progress["current"], 10)  # 2 actual * amount_per 5
        self.assertFalse(progress["reached"])


if __name__ == "__main__":
    unittest.main()
