"""Schema v21 portable export/import completeness and fail-closed rules."""

from __future__ import annotations

import json
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from app.db.transactions import immediate_transaction
from app.models import HabitCheckin, HealthDaily, ItemSettings
from app.models.health import HealthSyncState
from app.services.data_export import canonical_json
from app.services.data_import import load_package
from app.services.data_import_preview import InvalidPackage, categories_and_target, validate_package
from app.services.habit_rules import business_day
from tests import test_data_export as fixtures


class PortabilityV21Tests(unittest.TestCase):
    setUpClass = classmethod(fixtures.DataExportTests.setUpClass.__func__)
    setUp = fixtures.DataExportTests.setUp
    running_app = staticmethod(fixtures.DataExportTests.running_app)
    bearer = staticmethod(fixtures.DataExportTests.bearer)
    call = fixtures.DataExportTests.call
    create = fixtures.DataExportTests.create
    plan = fixtures.DataExportTests.plan
    task = fixtures.DataExportTests.task
    relation = fixtures.DataExportTests.relation
    action = fixtures.DataExportTests.action
    export = fixtures.DataExportTests.export
    assert_integrity = fixtures.DataExportTests.assert_integrity

    @staticmethod
    def _signed(package: dict) -> bytes:
        package["manifest"]["data_sha256"] = sha256(canonical_json(package["data"])).hexdigest()
        return canonical_json(package)

    def test_draft_soft_delete_and_float_checkin_export(self) -> None:
        """Soft-delete draft field and float check-in value must not 409 export."""
        draft = self.create("/api/habits", name="草稿习惯", effective_from="2035-01-01")
        self.call("DELETE", f"/api/habits/{draft['id']}", 204)
        active = self.create("/api/habits", name="计量习惯")
        day = business_day().isoformat()
        self.call(
            "PUT", f"/api/habits/{active['id']}/checkins/{day}", 200,
            body={"completed": True, "state": "actual", "value": 12.5, "expected_revision": 0},
        )
        package = self.export()
        self.assertEqual(package["source_schema_version"], 22)
        self.assertEqual(package["manifest"]["sensitive"], ["health_daily", "health_sync_state"])
        audit = package["data"]["collections"]["audit_events"]
        soft = next(row for row in audit if row["event_type"] == "habit.soft-delete")
        self.assertIn("draft", soft["before"])
        self.assertIs(soft["before"]["draft"], True)
        checkins = package["data"]["collections"]["habit_checkins"]
        self.assertTrue(any(row.get("value") == 12.5 and row["state"] == "actual" for row in checkins))
        for name in ("item_settings", "health_daily", "health_sync_state"):
            self.assertIn(name, package["data"]["collections"])

    def test_schema_version_contract(self) -> None:
        package = self.export()
        for version in (15, 20, 23):
            with self.subTest(version=version):
                altered = deepcopy(package)
                altered["source_schema_version"] = version
                with self.assertRaises(InvalidPackage) as caught:
                    validate_package(self._signed(altered))
                self.assertEqual(caught.exception.code, "unsupported_schema_version")

    def test_unknown_and_missing_fields_are_rejected(self) -> None:
        self.create("/api/habits", name="字段校验")
        package = self.export()
        package["data"]["collections"]["habits"][0]["unexpected"] = "nope"
        with self.assertRaises(InvalidPackage) as unknown:
            validate_package(self._signed(package))
        self.assertEqual(unknown.exception.code, "invalid_fields")

        package = self.export()
        del package["data"]["collections"]["habits"][0]["name"]
        with self.assertRaises(InvalidPackage) as missing:
            validate_package(self._signed(package))
        self.assertEqual(missing.exception.code, "invalid_fields")

    def test_v21_roundtrip_preserves_settings_checkins_thresholds_health(self) -> None:
        day = business_day()
        habit = self.create("/api/habits", name="导出习惯")
        goal = self.create("goals", name="阈值目标", start_date=day.isoformat())
        plan = self.plan(enable_phases=True)
        milestone = self.create(
            f"goals/{goal['id']}/milestones",
            name="阶段点",
            threshold_kind="count",
            threshold_value=3.5,
            threshold_unit="天",
            threshold_sources=[{"kind": "habit", "id": habit["id"], "amount_per": 1.25}],
            threshold_since=day.isoformat(),
            include_history=False,
            manual_done=False,
        )
        self.call("PUT", f"/api/v2/items/habit/{habit['id']}/settings", 200, body={
            "expectation_kind": "manual", "daily_target": 2.5, "unit": "页",
            "multi": True, "goal_id": goal["id"], "longterm_id": plan["id"],
            "frequency": {"type": "weekly", "count": 3}, "habit_type": "continuous",
        })
        skipped = self.create("/api/habits", name="跳过习惯")
        expected = self.create("/api/habits", name="预期习惯")
        self.call(
            "PUT", f"/api/habits/{habit['id']}/checkins/{day.isoformat()}", 200,
            body={"state": "actual", "completed": True, "value": 3.5, "expected_revision": 0},
        )
        self.call(
            "PUT", f"/api/habits/{skipped['id']}/checkins/{day.isoformat()}", 200,
            body={"state": "skipped", "completed": False, "expected_revision": 0},
        )
        self.call(
            "PUT", f"/api/habits/{expected['id']}/checkins/{day.isoformat()}", 200,
            body={"state": "expected", "completed": False, "expected_revision": 0},
        )

        synced = datetime(2026, 12, 20, 4, 0, tzinfo=UTC)
        with Session(self.engine) as db, db.begin():
            db.add(HealthDaily(
                user_id=self.owner_id, date=day.isoformat(), steps=1000, sleep_secs=25000,
                sleep_score=87.5, resting_hr=60.0, avg_sleeping_hr=55.5, source="intervals",
                synced_at=synced,
            ))
            db.add(HealthSyncState(
                user_id=self.owner_id, last_attempt_at=synced, last_success_at=synced,
                last_error=None, data_through_date=day.isoformat(), backfill_completed_at=synced,
            ))

        package = self.export()
        self.assertEqual(package["source_schema_version"], 22)
        self.assertTrue(all("revision" in row and row["revision"] >= 1
                            for row in package["data"]["collections"]["habit_checkins"]))
        self.assertTrue(package["data"]["collections"]["item_settings"])
        self.assertEqual(len(package["data"]["collections"]["health_daily"]), 1)
        self.assertEqual(len(package["data"]["collections"]["health_sync_state"]), 1)
        exported_ms = next(
            row for row in package["data"]["collections"]["milestones"] if row["id"] == milestone["id"]
        )
        self.assertEqual(exported_ms["threshold_value"], 3.5)
        self.assertIn(habit["id"], exported_ms["threshold_sources"])

        payload = canonical_json(package)
        validate_package(payload)
        with Session(self.engine) as db, immediate_transaction(db):
            load_package(db, self.other_id, str(uuid4()), str(uuid4()),
                         sha256(payload).hexdigest(), package)

        with Session(self.engine) as db:
            settings = db.scalars(select(ItemSettings).where(ItemSettings.user_id == self.other_id)).all()
            self.assertEqual(len(settings), 1)
            self.assertEqual(settings[0].daily_target, 2.5)
            self.assertEqual(settings[0].frequency_type, "weekly")
            self.assertEqual(settings[0].frequency_value, 3)
            self.assertNotEqual(settings[0].item_id, habit["id"])

            checkins = list(db.scalars(select(HabitCheckin).where(HabitCheckin.user_id == self.other_id)))
            by_state = {row.state: row for row in checkins}
            self.assertEqual(by_state["actual"].value, 3.5)
            self.assertTrue(by_state["actual"].completed)
            self.assertFalse(by_state["skipped"].completed)
            self.assertIn("expected", by_state)
            self.assertTrue(all(row.revision == 1 for row in checkins))
            self.assertFalse(by_state["expected"].completed)

            health = db.scalars(select(HealthDaily).where(HealthDaily.user_id == self.other_id)).one()
            self.assertEqual((health.steps, health.sleep_score, health.date), (1000, 87.5, day.isoformat()))
            sync_state = db.get(HealthSyncState, self.other_id)
            self.assertIsNotNone(sync_state)
            self.assertEqual(sync_state.data_through_date, day.isoformat())

            ms = db.execute(text(
                "SELECT threshold_value, threshold_sources FROM milestones WHERE user_id=:u"
            ), {"u": self.other_id}).mappings().one()
            self.assertEqual(ms["threshold_value"], 3.5)
            sources = json.loads(ms["threshold_sources"])
            self.assertEqual(sources[0]["amount_per"], 1.25)
            self.assertNotEqual(sources[0]["id"], habit["id"])

        # Imported accounts carry provenance, so re-export is format 3.
        response = self.client.get("/api/v2/data-export", headers=self.other)
        self.assertEqual(response.status_code, 200, response.text)
        other_package = response.json()
        self.assertEqual(other_package["format_version"], 3)
        other_checkins = {row["state"]: row for row in other_package["data"]["collections"]["habit_checkins"]}
        self.assertEqual(other_checkins["actual"]["value"], 3.5)
        self.assertTrue(other_checkins["actual"]["completed"])
        self.assertFalse(other_checkins["skipped"]["completed"])
        self.assertEqual(other_package["data"]["collections"]["health_daily"][0]["sleep_score"], 87.5)

    def test_nonempty_health_blocks_import(self) -> None:
        package = self.export()
        payload = canonical_json(package)
        validate_package(payload)
        with Session(self.engine) as db, db.begin():
            db.add(HealthDaily(
                user_id=self.other_id, date="2026-01-01", steps=1, sleep_secs=None,
                sleep_score=None, resting_hr=None, avg_sleeping_hr=None, source="intervals",
                synced_at=datetime(2026, 1, 1, tzinfo=UTC),
            ))
        with Session(self.engine) as db:
            self.assertEqual(categories_and_target(db, self.other_id, package), "target_not_empty")
        with Session(self.engine) as db, immediate_transaction(db):
            with self.assertRaises(InvalidPackage) as caught:
                load_package(db, self.other_id, str(uuid4()), str(uuid4()),
                             sha256(payload).hexdigest(), package)
            self.assertEqual(caught.exception.code, "target_not_empty")

    def test_import_midway_failure_rolls_back(self) -> None:
        self.task("rollback-task")
        package = self.export()
        payload = canonical_json(package)
        validate_package(payload)
        owner = self.other_id

        def fault(_conn, _cursor, sql, *_args):
            if sql.replace("(", " ").split()[:3] == ["INSERT", "INTO", "tasks"]:
                raise RuntimeError("injected import fault")

        event.listen(self.engine, "after_cursor_execute", fault)
        try:
            with (self.assertRaisesRegex(RuntimeError, "injected import fault"),
                  Session(self.engine) as db, immediate_transaction(db)):
                load_package(db, owner, str(uuid4()), str(uuid4()), sha256(payload).hexdigest(), package)
        finally:
            event.remove(self.engine, "after_cursor_execute", fault)

        with self.engine.connect() as db:
            self.assertFalse(db.execute(text("SELECT 1 FROM tasks WHERE user_id=:owner"),
                                        {"owner": owner}).first())
            self.assertFalse(db.execute(text("SELECT 1 FROM data_import_batches WHERE user_id=:owner"),
                                        {"owner": owner}).first())

    def test_unknown_threshold_source_fields_are_rejected(self) -> None:
        day = business_day()
        habit = self.create("/api/habits", name="阈值习惯")
        goal = self.create("goals", name="阈值目标", start_date=day.isoformat())
        self.create(
            f"goals/{goal['id']}/milestones",
            name="阶段点",
            threshold_kind="count",
            threshold_value=3.5,
            threshold_sources=[{"kind": "habit", "id": habit["id"], "amount_per": 1.25}],
        )
        package = self.export()
        sources = json.loads(package["data"]["collections"]["milestones"][0]["threshold_sources"])
        sources[0]["unexpected"] = "nope"
        package["data"]["collections"]["milestones"][0]["threshold_sources"] = json.dumps(
            sources, ensure_ascii=False,
        )
        with self.assertRaises(InvalidPackage) as caught:
            validate_package(self._signed(package))
        self.assertEqual(caught.exception.code, "invalid_threshold_sources")

    def test_two_checkin_sources_keep_export_digest(self) -> None:
        """A legal v21 package with two habit_checkin_sources must preview."""
        day = business_day().isoformat()
        first = self.create("/api/habits", name="来源习惯甲")
        second = self.create("/api/habits", name="来源习惯乙")
        for habit in (first, second):
            self.call(
                "PUT", f"/api/habits/{habit['id']}/checkins/{day}", 200,
                body={"completed": True, "state": "actual", "expected_revision": 0},
            )
        response = self.client.get("/api/v2/data-export", headers=self.owner)
        self.assertEqual(response.status_code, 200, response.text)
        package = response.json()
        sources = package["data"]["collections"]["habit_checkin_sources"]
        self.assertGreaterEqual(len(sources), 2)
        identity = lambda row: (row["source_event_id"], row["habit_id"], row["checkin_date"])
        if [identity(row) for row in sources] == sorted(identity(row) for row in sources):
            sources.reverse()
            package["manifest"]["data_sha256"] = sha256(canonical_json(package["data"])).hexdigest()
            payload = canonical_json(package)
        else:
            payload = response.content
            package = json.loads(payload)
        self.assertNotEqual(
            [identity(row) for row in package["data"]["collections"]["habit_checkin_sources"]],
            sorted(identity(row) for row in package["data"]["collections"]["habit_checkin_sources"]),
        )
        self.assertEqual(
            sha256(canonical_json(package["data"])).hexdigest(),
            package["manifest"]["data_sha256"],
        )
        validate_package(payload)

        preview = self.client.put(
            f"/api/v2/data-import/previews/{uuid4()}",
            headers={**self.other, "Content-Type": "application/json"},
            content=payload,
        )
        self.assertEqual(preview.status_code, 201, preview.text)
        self.assertEqual(preview.json()["status"], "validated")

        tampered = deepcopy(package)
        tampered["data"]["collections"]["habits"][0]["name"] = "被篡改"
        rejected = self.client.put(
            f"/api/v2/data-import/previews/{uuid4()}",
            headers={**self.other, "Content-Type": "application/json"},
            content=canonical_json(tampered),
        )
        self.assertEqual(rejected.status_code, 422, rejected.text)
        self.assertEqual(rejected.json()["detail"]["code"], "digest_mismatch")

    def test_v21_package_without_revision_still_previews(self) -> None:
        habit = self.create("/api/habits", name="旧包")
        day = business_day().isoformat()
        self.call("PUT", f"/api/habits/{habit['id']}/checkins/{day}", 200,
                  body={"completed": True, "expected_revision": 0})
        package = self.export()
        package["source_schema_version"] = 21
        for row in package["data"]["collections"]["habit_checkins"]:
            row.pop("revision", None)
        validate_package(self._signed(package))
