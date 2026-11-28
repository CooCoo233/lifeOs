"""Portable export acceptance against isolated SQLite fixtures."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import Text, cast, select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.migrations import CURRENT_VERSION
from app.models import AuthSession, HistorySnapshot, TaskOccurrence, TaskTemplateRevision
from app.services import data_export
from app.services.auth_sessions import now_seconds
from app.services.export_history import event_key
from app.services.habit_rules import business_day
from tests import test_history_snapshot_api as fixture
from tests import test_v2_integration as api

EXPORT = "/api/v2/data-export"


class DataExportTests(unittest.TestCase):
    setUpClass = classmethod(fixture.HistorySnapshotApiTests.setUpClass.__func__)
    setUp = fixture.HistorySnapshotApiTests.setUp
    running_app = staticmethod(fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(fixture.HistorySnapshotApiTests.bearer)
    call = api.V2IntegrationTests.call
    create = api.V2IntegrationTests.create
    plan = api.V2IntegrationTests.plan
    task = api.V2IntegrationTests.task
    relation = api.V2IntegrationTests.relation
    action = api.V2IntegrationTests.action

    def export(self, headers=None):
        response = self.client.get(EXPORT, headers=self.owner if headers is None else headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["content-disposition"], 'attachment; filename="lifeos-user-data-v2.json"')
        self.assertEqual(int(response.headers["content-length"]), len(response.content))
        self.assertTrue(response.text.startswith('{"data":'))
        _, end = json.JSONDecoder().raw_decode(response.text, len('{"data":'))
        data_bytes = response.text[len('{"data":'):end].encode()
        package = response.json()
        self.assertEqual(sha256(data_bytes).hexdigest(), package["manifest"]["data_sha256"])
        self.assertEqual(package["manifest"]["collections"],
                         {name: len(rows) for name, rows in package["data"]["collections"].items()})
        return package

    def assert_integrity(self):
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalars().all(), ["ok"])
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def test_auth_account_isolation_and_shared_tables_are_excluded(self):
        self.assertEqual(self.client.get(EXPORT).status_code, 401)
        self.assertEqual(self.client.get(EXPORT, headers={"Authorization": "Bearer bogus"}).status_code, 401)
        schema = self.client.get("/openapi.json").json()["paths"][EXPORT]["get"]
        self.assertEqual(schema["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
                         "#/components/schemas/ExportPackage")
        self.assertTrue(schema["security"])
        other = self.call("POST", "tasks", 201, body={"title": "private-other"}, other=True)
        owner = self.task("本人的任务")
        with self.engine.begin() as db:
            db.exec_driver_sql("""INSERT INTO daily_briefs
                (id,brief_date,timezone,status,created_at,updated_at,attempt_id,lease_expires_at)
                VALUES ('shared-secret-fixture','2020-01-01','Asia/Shanghai','collecting',
                        '2020-01-01','2020-01-01','test-attempt','2020-01-02')""")
        owner_package = self.export({**self.owner, "X-LifeOS-Activity": "1"})
        other_package = self.export(self.other)
        self.assertEqual(owner_package["format"], "lifeos.user-data")
        self.assertEqual((owner_package["format_version"], owner_package["source_schema_version"]), (2, CURRENT_VERSION))
        self.assertEqual([r["id"] for r in owner_package["data"]["collections"]["tasks"]], [owner["id"]])
        self.assertEqual([r["id"] for r in other_package["data"]["collections"]["tasks"]], [other["id"]])
        for disallowed in (other["id"], "private-other", self.password_hash, self.owner["Authorization"],
                           "shared-secret-fixture", '"user_id"', '"request_hash"', '"operation_id"'):
            self.assertNotIn(disallowed, json.dumps(owner_package))
        self.assert_integrity()

    def test_relationships_recurrence_audit_and_soft_delete(self):
        day = business_day().isoformat()
        goal = self.create("goals", name="Direction")
        milestone = self.create(f"goals/{goal['id']}/milestones", name="Checkpoint")
        plan = self.plan(enable_phases=True)
        phase = plan["default_phase_id"]
        template = self.create("task-templates", title="Daily", frequency="daily", anchor_date=day)
        occurrence = self.call("GET", f"task-templates/{template['id']}/occurrences")[0]
        task = self.call("GET", f"tasks/{occurrence['task_id']}")
        habit = self.create("/api/habits", name="记录")
        daily = self.create("/api/plans", date=day, title="旧日程")
        self.call("PUT", f"/api/habits/{habit['id']}/plans/{daily['id']}", 204)
        self.relation("goals", "link", goal, "plans", plan)
        self.relation("goals", "link", goal, "tasks", task)
        self.relation("goals", "link", goal, "habits", habit)
        self.relation("milestones", "link", milestone, "plans", plan)
        self.relation("plans", "phase", plan, "tasks", task, phase_id=phase)
        self.relation("plans", "phase", plan, "habits", habit, phase_id=phase)
        self.relation("tasks", "link", task, "habits", habit)
        arrangement = self.create("arrangements", task_id=task["id"], arrangement_date=day)
        done = self.action("tasks", task, "complete", selected_habit_ids=[habit["id"]])
        again = self.action("tasks", {**task, "revision": done["task_revision"]}, "reopen",
                            target_completion_id=done["event_id"], undo_habit_ids=[habit["id"]])
        self.call("DELETE", f"arrangements/{arrangement['id']}", 204)
        self.call("POST", f"goals/{goal['id']}/progress-snapshots", 201)
        self.call("POST", f"plans/{plan['id']}/progress-snapshots", 201)
        collections = self.export()["data"]["collections"]
        self.assertEqual(collections["plan_tasks"], [{"plan_id": plan["id"], "task_id": task["id"], "phase_id": phase}])
        self.assertEqual(collections["plan_habits"], [{"plan_id": plan["id"], "habit_id": habit["id"], "phase_id": phase}])
        self.assertEqual(collections["habit_plan_links"], [{"plan_id": daily["id"], "habit_id": habit["id"]}])
        self.assertEqual(collections["task_occurrences"][0]["task_id"], task["id"])
        self.assertEqual(collections["task_occurrences"][0]["slot_key"], occurrence["slot_key"])
        self.assertEqual(collections["task_template_revisions"][0]["template_id"], template["id"])
        with Session(self.engine) as db:
            original_rule = db.get(TaskOccurrence, task["id"]).rule_snapshot
            original_template = db.scalar(select(TaskTemplateRevision.snapshot).where(
                TaskTemplateRevision.template_id == template["id"]))
        self.assertEqual(collections["task_occurrences"][0]["rule_snapshot"], original_rule)
        self.assertEqual(collections["task_template_revisions"][0]["snapshot"], original_template)
        self.assertEqual(collections["arrangements"][0]["task_id"], task["id"])
        self.assertIsInstance(collections["arrangements"][0]["deleted_at"], str)
        self.assertEqual(collections["goal_progress_snapshots"][0]["goal_key"], goal["id"])
        self.assertEqual(collections["plan_progress_snapshots"][0]["plan_key"], plan["id"])
        for name in ("goal_plans", "goal_tasks", "goal_habits", "milestone_plans", "task_habits", "habit_rule_versions"):
            self.assertEqual(len(collections[name]), 1, name)
        by_event = {row["event_ref"]: row for row in collections["audit_events"]}
        source = collections["habit_checkin_sources"][0]
        self.assertEqual(source["source_event_id"], event_key(done["event_id"]))
        self.assertEqual(source["released_by"], event_key(again["event_id"]))
        self.assertEqual(by_event[source["released_by"]]["related_event_ref"], source["source_event_id"])
        self.assertNotIn(done["event_id"], json.dumps(collections))
        self.assertNotIn(again["event_id"], json.dumps(collections))
        self.assert_integrity()

    def test_snapshot_payloads_are_exact_for_versions_one_two_and_three(self):
        today = business_day()
        task = self.task("冻结前", scheduled_date=today.isoformat())
        completed = self.action("tasks", task, "complete", selected_habit_ids=[])
        for version, prefix in ((1, "/api"), (2, "/api/v2"), (3, "/api/v3")):
            day = (today - timedelta(days=3 - version)).isoformat()
            self.create(f"{prefix}/history/snapshots", date=day)
        self.call("DELETE", f"tasks/{task['id']}", 204)
        with Session(self.engine) as db:
            stored = dict(db.execute(select(HistorySnapshot.schema_version,
                                            cast(HistorySnapshot.payload, Text))).all())
        package = self.export()
        snapshots = package["data"]["collections"]["history_snapshots"]
        self.assertEqual({row["schema_version"]: row["payload"] for row in snapshots}, stored)
        self.assertIn(completed["event_id"], stored[3])
        self.assertNotIn(completed["event_id"], json.dumps(package["data"]["collections"]["audit_events"]))
        self.assert_integrity()

    def test_deterministic_data_digest_and_read_only_file(self):
        self.task("中文测试")
        issued = now_seconds() - 90
        session_id = uuid4().hex
        with Session(self.engine) as db, db.begin():
            db.add(AuthSession(id=session_id, user_id=self.owner_id, refresh_digest="1" * 64, remember_me=False,
                               created_at=issued, issued_at=issued, last_activity_at=issued, expires_at=issued + 7200))
        session = self.bearer(create_access_token(self.owner_id, session_id=session_id))
        filename = Path(self.engine.url.database)
        before = sha256(filename.read_bytes()).digest()
        first = self.export({**session, "X-LifeOS-Activity": "1"})
        second = self.export()
        self.assertEqual(first["manifest"]["data_sha256"], second["manifest"]["data_sha256"])
        self.assertNotEqual(first["export_id"], second["export_id"])
        self.assertEqual(first["data"], second["data"])
        self.assertEqual(sha256(filename.read_bytes()).digest(), before)
        self.assertNotIn("1" * 64, json.dumps(first))
        self.assertEqual(data_export.canonical_json({"c": "\\n", "a": "\t", "b": "中\n"}),
                         r'{"a":"\u0009","b":"中\u000a","c":"\\n"}'.encode())
        self.assert_integrity()

    def test_purged_occurrence_still_exports_historical_slot(self):
        day = business_day().isoformat()
        template = self.create("task-templates", title="Retired occurrence", frequency="daily", anchor_date=day)
        occurrence = self.call("GET", f"task-templates/{template['id']}/occurrences")[0]
        resource = f"tasks/{occurrence['task_id']}"
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2024, 1, 1, tzinfo=UTC)) as clock:
            self.call("DELETE", resource, 204)
            clock.return_value += timedelta(days=31)
            revision = self.call("GET", resource + "/delete-impact")["revision"]
            self.call("POST", "recycle-bin/" + resource + "/purge",
                      body={"operation_id": str(uuid4()), "expected_revision": revision})
        collections = self.export()["data"]["collections"]
        self.assertFalse(collections["task_occurrences"])
        self.assertFalse(collections["tasks"])
        retired = next(row["effect"]["occurrence"] for row in collections["audit_events"]
                       if row["event_type"] == "entity.purge")
        self.assertEqual((retired["template_id"], retired["slot_key"]),
                         (template["id"], occurrence["slot_key"]))
        self.assert_integrity()

    def test_concurrent_writer_does_not_split_snapshot(self):
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA journal_mode=WAL").scalar_one(), "wal")
        plan = self.plan()
        pinned = Event()
        inserted = Event()
        real_select = data_export._select

        def pause_after_snapshot(*args):
            if not pinned.is_set():
                pinned.set()
                if not inserted.wait(10):
                    self.fail("Concurrent writer did not commit")
            return real_select(*args)

        def make_export():
            with Session(self.engine) as db:
                output = BytesIO()
                with patch.object(data_export, "_select", side_effect=pause_after_snapshot):
                    data_export.build_export(db, self.owner_id, output)
                self.assertFalse(db.in_transaction())
                return json.load(output)["data"]["collections"]

        with ThreadPoolExecutor(max_workers=1) as pool:
            read = pool.submit(make_export)
            try:
                self.assertTrue(pinned.wait(10))
                new = self.task("Concurrent")
                self.relation("plans", "phase", plan, "tasks", new)
            finally:
                inserted.set()
            old = read.result(timeout=10)
        self.assertEqual((old["tasks"], old["plan_tasks"]), ([], []))
        current = self.export()["data"]["collections"]
        self.assertEqual((current["tasks"][0]["id"], current["plan_tasks"][0]["task_id"]), (new["id"], new["id"]))
        self.assert_integrity()

    def test_large_dataset_multiple_batches_and_safe_limits(self):
        with self.engine.begin() as db:
            db.exec_driver_sql("""INSERT INTO plans (id,user_id,plan_date,title)
                VALUES (?,?,'2025-01-01','batch')""", [(f"row-{i:04}", self.owner_id) for i in range(1700)])
        package = self.export()
        self.assertEqual(package["manifest"]["collections"]["daily_plans"], 1700)
        for limit, value in (("MAX_BYTES", 2000), ("MAX_ROWS", 10), ("MAX_FIELD_BYTES", 3), ("MAX_SECONDS", -1)):
            with self.subTest(limit=limit), patch.object(data_export, limit, value):
                error = self.client.get(EXPORT, headers=self.owner)
                self.assertEqual(error.status_code, 413, error.text)
                self.assertEqual(error.json()["detail"]["code"], "export_limit")
                self.assertNotIn("Content-Disposition", error.headers)
        with patch("app.routers.data_export.TemporaryFile", side_effect=OSError("private path")):
            error = self.client.get(EXPORT, headers=self.owner)
            self.assertEqual(error.status_code, 503)
            self.assertNotIn("private path", error.text)
        self.assertEqual(self.export()["manifest"]["data_sha256"], package["manifest"]["data_sha256"])
        self.assert_integrity()

    def test_historical_reference_to_other_owner_fails_closed(self):
        other = self.call("POST", "tasks", 201, body={"title": "do not reveal"}, other=True)
        with self.engine.begin() as db:
            db.exec_driver_sql("""INSERT INTO audit_events (id,user_id,subject_kind,subject_key,event_type,business_date,
                recorded_at,actor_kind,request_hash,result_json,after_json)
                VALUES ('corrupt-event',?,'task',?,'entity.create','1970-01-01',0,'system',?,'{}','{}')""",
                (self.owner_id, other["id"], "0" * 64))
        response = self.client.get(EXPORT, headers=self.owner)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"]["code"], "export_invalid_data")
        self.assertNotIn(other["id"], response.text)
        self.assertEqual(self.export(self.other)["data"]["collections"]["tasks"][0]["id"], other["id"])
        self.assert_integrity()

    def test_unknown_history_fields_cannot_copy_opaque_payloads(self):
        own = self.task("Existing subject")
        with self.engine.begin() as db:
            db.exec_driver_sql("""INSERT INTO audit_events (id,user_id,subject_kind,subject_key,event_type,business_date,
                recorded_at,actor_kind,request_hash,result_json,after_json)
                VALUES ('opaque-event',?,'task',?,'entity.create','1970-01-01',0,'system',?,'{}',?)""",
                (self.owner_id, own["id"], "0" * 64, '{"result_json":"private-opaque-payload"}'))
        response = self.client.get(EXPORT, headers=self.owner)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertNotIn("private-opaque-payload", response.text)
