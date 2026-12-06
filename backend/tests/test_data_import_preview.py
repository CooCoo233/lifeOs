"""Validate the isolated v16 migration, preflight and the V1 evidence boundary."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.db import migrations, portability_v16
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.db.task_entities_v11 import epoch_microseconds
from app.db.transactions import immediate_transaction
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.models import ProjectPlan
from app.routers import data_import as import_routes
from app.services.audit import fingerprint, record_event, snapshot_entity
from app.services.data_export import canonical_json
from app.services.data_import import load_package
from app.services.data_import_preview import InvalidPackage, rebuild_confirmation_metadata, validate_package
from app.services.export_history import event_key
from tests import test_data_export as fixtures
from tests.run_isolated import APPLICATION_ID


class PreviewTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.DataExportTests.setUpClass.__func__)
    def setUp(self):
        fixtures.DataExportTests.setUp(self)
        self.addCleanup(self._close_previews)

    @staticmethod
    def _close_previews():
        with import_routes._lock:
            for file, _ in import_routes._files.values():
                file.close()
            import_routes._files.clear()
            import_routes._previews.clear()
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

    def preview(self, body: bytes, *, headers=None, path=None):
        return self.client.put(path or f"/api/v2/data-import/previews/{uuid4()}",
                               headers={**(headers or self.other), "Content-Type": "application/json"}, content=body)

    @staticmethod
    def _signed(package: dict) -> bytes:
        package["manifest"]["data_sha256"] = sha256(canonical_json(package["data"])).hexdigest()
        return canonical_json(package)

    @staticmethod
    def _v1(package: dict) -> dict:
        result = deepcopy(package)
        result["format_version"] = 1
        for row in result["data"]["collections"]["audit_events"]:
            row["event_key"] = row.pop("event_ref")
            row["related_event_key"] = row.pop("related_event_ref")
            del row["decision"]
        return result

    def test_preview_is_scoped_and_read_only(self):
        self.task("Source Task")
        payload = self._signed(self._v1(self.export()))
        path = f"/api/v2/data-import/previews/{uuid4()}"
        original = Path(self.engine.url.database).read_bytes()
        first = self.preview(payload, path=path)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["status"], "validated")
        self.assertEqual(first.json()["format_version"], 1)
        self.assertEqual(first.json()["warnings"], [{"code": "restore_rehearsal_unavailable"}])
        self.assertEqual(first.json()["errors"], [])
        self.assertEqual(self.preview(payload, path=path).json(), first.json())
        self.assertEqual(self.client.get(path, headers=self.other).json(), first.json())
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        self.assertEqual(Path(self.engine.url.database).read_bytes(), original)

    def test_invalid_uploads_and_corrupt_relationships(self):
        plan, other = self.plan(enable_phases=True), self.plan(enable_phases=True)
        task = self.task()
        self.relation("plans", "phase", plan, "tasks", task, phase_id=plan["default_phase_id"])
        package = self.export()
        original = canonical_json(package)
        for payload in (b"{", original[:-3], b'{"a":1,"a":2}'):
            self.assertEqual(self.preview(payload).status_code, 422)
        with patch("app.routers.data_import.MAX_BYTES", 10):
            self.assertEqual(self.preview(original).status_code, 413)
        response = self.preview(original.replace(b'"format_version":2', b'"format_version":9'))
        self.assertEqual(response.json()["detail"]["code"], "unsupported_format")
        package["manifest"]["data_sha256"] = "0" * 64
        self.assertEqual(self.preview(canonical_json(package)).json()["detail"]["code"], "digest_mismatch")
        package["data"]["collections"]["plan_tasks"][0]["phase_id"] = other["default_phase_id"]
        package["manifest"]["data_sha256"] = sha256(canonical_json(package["data"])).hexdigest()
        self.assertEqual(self.preview(canonical_json(package)).json()["detail"]["code"], "phase_plan_mismatch")
        self.assert_integrity()

    def test_existing_soft_deleted_business_data_blocks_preview(self):
        package = canonical_json(self.export())
        result = self.client.post("/api/v2/tasks", headers=self.other, json={"title": "Trash"}).json()
        self.assertEqual(self.client.delete(f"/api/v2/tasks/{result['id']}", headers=self.other).status_code, 204)
        self.assertEqual(self.preview(package).json()["errors"], [{"code": "target_not_empty"}])

    def test_target_changes_after_preview_and_blocks_commit_without_receipt(self):
        self.task("Source")
        path = f"/api/v2/data-import/previews/{uuid4()}"
        preview = self.preview(canonical_json(self.export()), path=path).json()
        self.assertEqual(preview["status"], "validated")
        target = self.client.post("/api/v2/tasks", headers=self.other, json={"title": "Late target"})
        self.assertEqual(target.status_code, 201, target.text)
        task_id = target.json()["id"]
        self.assertEqual(self.client.delete(f"/api/v2/tasks/{task_id}", headers=self.other).status_code, 204)
        operation = str(uuid4())
        result = self.client.post(path + "/commit", headers=self.other, json={
            "mode": "empty_account", "operation_id": operation, "file_sha256": preview["file_sha256"],
        })
        self.assertEqual((result.status_code, result.json()["detail"]["code"]), (409, "target_not_empty"))
        self.assertEqual(self.client.get(f"/api/v2/data-import/operations/{operation}", headers=self.other).status_code, 404)
        with self.engine.connect() as db:
            self.assertEqual(db.execute(text("SELECT id FROM tasks WHERE user_id=:owner"),
                                        {"owner": self.other_id}).scalars().all(), [task_id])
        self.assert_integrity()

    def test_isolated_load_preserves_observations_and_returns_stored_receipt(self):
        plan = self.plan(enable_phases=True)
        task = self.task()
        self.relation("plans", "phase", plan, "tasks", task, phase_id=plan["default_phase_id"])
        self.action("tasks", task, "complete", selected_habit_ids=[])
        payload = canonical_json(self.export())
        package = validate_package(payload)
        operation = str(uuid4())
        with Session(self.engine) as db, immediate_transaction(db):
            result = load_package(db, self.other_id, str(uuid4()), operation, sha256(payload).hexdigest(), package)
        with self.engine.connect() as db:
            counts = db.execute(text("""SELECT count(*), count(import_id) FROM audit_events
                WHERE user_id=:owner"""), {"owner": self.other_id}).one()
            expected = package["manifest"]["collections"]["audit_events"]
            self.assertEqual(counts, (expected, expected))
        path = f"/api/v2/data-import/operations/{operation}"
        response = self.client.get(path, headers=self.other)
        self.assertEqual(response.json(), result)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        self.assert_integrity()

    def test_commit_replay_and_three_account_roundtrip(self):
        self.task("Original portable task")
        package = self.export()
        payload = canonical_json(package)
        preview_path = f"/api/v2/data-import/previews/{uuid4()}"
        preview = self.preview(payload, path=preview_path)
        self.assertEqual(preview.status_code, 201, preview.text)
        operation = str(uuid4())
        command = dict(operation_id=operation, file_sha256=preview.json()["file_sha256"], mode="empty_account")
        path = preview_path + "/commit"
        first = self.client.post(path, headers=self.other, json=command)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.client.post(path, headers=self.other, json=command).json(), first.json())
        changed = self.client.post(path, headers=self.other, json={**command, "file_sha256": "f" * 64})
        self.assertEqual(changed.status_code, 409, changed.text)
        receipt = self.client.get(f"/api/v2/data-import/operations/{operation}", headers=self.other)
        self.assertEqual(receipt.json(), first.json())
        exported = self.client.get("/api/v2/data-export", headers=self.other)
        self.assertEqual(exported.status_code, 200, exported.text)
        second = validate_package(exported.content)
        self.assertEqual(second["format_version"], 3)
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users (id,username,password_hash) VALUES (901,'third','test')")
        with Session(self.engine) as db, immediate_transaction(db):
            load_package(db, 901, str(uuid4()), str(uuid4()), sha256(exported.content).hexdigest(), second)
        with self.engine.connect() as db:
            tasks = db.exec_driver_sql("SELECT id,title FROM tasks ORDER BY user_id").all()
            self.assertEqual([title for _, title in tasks], ["Original portable task"] * 3)
            self.assertEqual(len({key for key, _ in tasks}), 3)
        self.assert_integrity()

    def test_full_graph_and_frozen_payloads_survive_third_account(self):
        from app.services.habit_rules import business_day

        day = business_day()
        goal = self.create("goals", name="Portable goal")
        plan = self.plan(enable_phases=True)
        habit = self.create("/api/habits", name="Portable habit")
        task = self.task(scheduled_date=day.isoformat())
        self.relation("goals", "link", goal, "plans", plan)
        self.relation("plans", "phase", plan, "tasks", task, phase_id=plan["default_phase_id"])
        self.relation("tasks", "link", task, "habits", habit)
        done = self.action("tasks", task, "complete", selected_habit_ids=[habit["id"]])
        proposal = self.action("plans", plan, "evaluate")
        self.action("plans", {**plan, "revision": proposal["revision"]}, "decline")
        self.action("tasks", {**task, "revision": done["task_revision"]}, "reopen",
                    target_completion_id=done["event_id"], undo_habit_ids=[habit["id"]])
        arrangement = self.create("arrangements", task_id=task["id"], arrangement_date=day.isoformat())
        self.call("DELETE", f"arrangements/{arrangement['id']}", 204)
        self.call("POST", f"goals/{goal['id']}/progress-snapshots", 201)
        for version, prefix in ((1, "/api"), (2, "/api/v2"), (3, "/api/v3")):
            self.create(f"{prefix}/history/snapshots", date=(day - timedelta(days=3 - version)).isoformat())
        original = self.export()
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users (id,username,password_hash) VALUES (901,'third','test')")
        package = original
        exports = []
        for owner in (self.other_id, 901):
            payload = canonical_json(package)
            with Session(self.engine) as db, immediate_transaction(db):
                load_package(db, owner, str(uuid4()), str(uuid4()), sha256(payload).hexdigest(), validate_package(payload))
            if owner == self.other_id:
                response = self.client.get("/api/v2/data-export", headers=self.other)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers["content-disposition"], 'attachment; filename="lifeos-user-data-v3.json"')
                package = response.json()
                exports.append(package)
        with Session(self.engine) as db, db.begin():
            third_token = issue_access_token(db, 901)
        third = self.client.get("/api/v2/data-export", headers=self.bearer(third_token))
        self.assertEqual(third.status_code, 200, third.text)
        exports.append(validate_package(third.content))
        expected = original["data"]["collections"]
        for imported in exports:
            self.assertEqual(imported["manifest"]["collections"], original["manifest"]["collections"])
            actual = imported["data"]["collections"]
            for name in ("goal_progress_snapshots", "history_snapshots"):
                self.assertCountEqual([row["payload"] for row in actual[name]], [row["payload"] for row in expected[name]])
            self.assertEqual(actual["arrangements"][0]["deleted_at"], expected["arrangements"][0]["deleted_at"])
            self.assertEqual(actual["habit_checkin_sources"][0]["effect"], expected["habit_checkin_sources"][0]["effect"])
            self.assertIsNotNone(actual["habit_checkin_sources"][0]["released_by"])
            self.assertEqual([row["decision"]["kind"] for row in actual["audit_events"] if row["decision"]],
                             ["proposal", "decision"])
            self.assertEqual(actual["plan_tasks"][0]["phase_id"], actual["plan_phases"][0]["id"])
            self.assertEqual(actual["goal_progress_snapshots"][0]["goal_key"], actual["goals"][0]["id"])
            self.assertNotEqual(actual["goals"][0]["id"], goal["id"])
        self.assertNotEqual(exports[0]["data"]["collections"]["goals"][0]["id"],
                            exports[1]["data"]["collections"]["goals"][0]["id"])
        self.assert_integrity()

    def test_every_write_phase_rolls_back_including_receipt_insert(self):
        from app.services.habit_rules import business_day

        plan, task = self.plan(), self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        habit = self.create("/api/habits", name="Rollback source")
        self.relation("tasks", "link", task, "habits", habit)
        self.action("tasks", task, "complete", selected_habit_ids=[habit["id"]])
        self.create("/api/history/snapshots", date=business_day().isoformat())
        payload = self._signed(self._v1(self.export()))
        package = validate_package(payload)
        owner = self.other_id
        stages = ("data_import_keys", "audit_events", "tasks", "plan_tasks", "habit_checkins",
                  "habit_checkin_sources", "history_snapshots", "data_import_batches")
        for stage in stages:
            with self.subTest(stage=stage):
                def fault(_conn, _cursor, sql, *_args):
                    if sql.replace("(", " ").split()[:3] == ["INSERT", "INTO", stage]:
                        raise RuntimeError("injected import fault")

                event.listen(self.engine, "after_cursor_execute", fault)
                try:
                    with (self.assertRaisesRegex(RuntimeError, "injected import fault"),
                          Session(self.engine) as db, immediate_transaction(db)):
                        load_package(db, owner, str(uuid4()), str(uuid4()), sha256(payload).hexdigest(), package)
                finally:
                    event.remove(self.engine, "after_cursor_execute", fault)
                with self.engine.connect() as db:
                    for table in stages:
                        self.assertFalse(db.execute(text(f"SELECT 1 FROM {table} WHERE user_id=:owner"),
                                                    {"owner": owner}).first(), table)
        with Session(self.engine) as db, immediate_transaction(db):
            self.assertEqual(load_package(db, owner, str(uuid4()), str(uuid4()),
                                          sha256(payload).hexdigest(), package)["format_version"], 1)
        self.assert_integrity()

    def test_concurrent_commit_persists_one_batch_and_resolves_original_operation(self):
        self.task()
        payload = canonical_json(self.export())
        preview_path = f"/api/v2/data-import/previews/{uuid4()}"
        digest = self.preview(payload, path=preview_path).json()["file_sha256"]
        operations = (str(uuid4()), str(uuid4()))
        barrier = Barrier(2, timeout=10)
        rehearse = import_routes._rehearse

        def synchronized(package, preview, file_digest):
            rehearse(package, preview, file_digest)
            barrier.wait()

        def commit(operation):
            return self.client.post(preview_path + "/commit", headers=self.other,
                                    json={"operation_id": operation, "file_sha256": digest, "mode": "empty_account"})

        with patch.object(import_routes, "_rehearse", synchronized), ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(commit, operations))
        self.assertCountEqual([response.status_code for response in responses], [200, 409])
        winner = next(response.json() for response in responses if response.status_code == 200)
        self.assertEqual(commit(winner["operation_id"]).json(), winner)
        self.assert_integrity()

    def test_v1_decline_fingerprint_lacks_the_original_completion_uuid(self):
        plan = self.plan()
        task = self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        done = self.action("tasks", task, "complete", selected_habit_ids=[])
        resource = f"plans/{plan['id']}"
        proposed = self.action("plans", plan, "evaluate")
        self.action("plans", {**plan, "revision": proposed["revision"]}, "decline")
        self.assertFalse(self.call("GET", resource)["confirmation_eligible"])
        package = self._v1(self.export())
        rows = package["data"]["collections"]
        after = next(event["after"] for event in rows["audit_events"] if event["after"].get("action") == "decline")
        exported = next(row for row in rows["tasks"] if row["id"] == task["id"])
        current = (task["id"], "not_started", "completed")
        after["evidence"] = fingerprint(None, False, [(*current, done["event_id"])])
        self.assertEqual(after["evidence"], fingerprint(None, False, [(*current, done["event_id"])]))
        self.assertNotEqual(after["evidence"], fingerprint(None, False, [(*current, exported["current_completion_id"])]))
        payload = self._signed(package)
        self.assertNotIn(done["event_id"].encode(), payload)
        response = self.preview(payload)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["errors"], [{"code": "confirmation_evidence_not_portable"}])

    def test_v1_recovers_exact_deadline_only_proposal_using_the_recorded_digest(self):
        plan = self.plan()
        plan = self.call("PATCH", f"plans/{plan['id']}", body={
            "expected_revision": plan["revision"], "end_date": plan["start_date"],
        })
        proposal = self.action("plans", plan, "evaluate")
        self.action("plans", {**plan, "revision": proposal["revision"]}, "decline")
        package = self._v1(self.export())
        for row in package["data"]["collections"]["audit_events"]:
            if row["after"].get("action") in ("evaluate", "decline"):
                row["after"]["evidence"] = fingerprint(plan["end_date"], True, [])
        payload = self._signed(package)
        response = self.preview(payload)
        self.assertEqual(response.json()["status"], "validated")
        self.assertIn(b'"format_version":1', payload)
        changed = next(row for row in package["data"]["collections"]["audit_events"]
                       if row["after"].get("action") == "decline")
        changed["after"]["evidence"] = "0" * 64
        self.assertEqual(self.preview(self._signed(package)).json()["errors"],
                         [{"code": "confirmation_evidence_not_portable"}])

    def _declined_plan(self):
        plan, task = self.plan(), self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        done = self.action("tasks", task, "complete", selected_habit_ids=[])
        proposal = self.action("plans", plan, "evaluate")
        decline = self.action("plans", {**plan, "revision": proposal["revision"]}, "decline")
        return plan, task, done, proposal, decline

    def test_v2_decline_rebuild_uses_target_events_and_recompletion_is_new_evidence(self):
        plan, task, done, proposal, decline = self._declined_plan()
        self.assertFalse(self.call("GET", f"plans/{plan['id']}")["confirmation_eligible"])
        package = self.export()
        self.assertEqual(package["manifest"]["data_sha256"], self.export()["manifest"]["data_sha256"])
        events = {row["event_ref"]: row for row in package["data"]["collections"]["audit_events"]}
        self.assertEqual(events[event_key(proposal["event_id"])]["decision"]["basis"]["tasks"][0]["event_ref"],
                         event_key(done["event_id"]))
        self.assertEqual(events[event_key(decline["event_id"])]["decision"], {
            "kind": "decision", "proposal_event_ref": event_key(proposal["event_id"]),
        })
        for source in (done, proposal, decline):
            self.assertNotIn(source["event_id"].encode(), canonical_json(package))
        payload = canonical_json(package)
        self.assertEqual(self.preview(payload).json()["status"], "validated")
        package = validate_package(payload)

        target_plan = self.call("POST", "plans", 201, other=True, body={
            "name": "Target", "kind": "staged", "start_date": plan["start_date"],
        })
        target_task = self.call("POST", "tasks", 201, other=True, body={"title": "Target"})
        task_id, plan_id = target_task["id"], target_plan["id"]
        self.call("PUT", f"plans/{plan_id}/tasks/{task_id}", 204, other=True, body={"phase_id": None})

        def target_action(path, revision, action, **fields):
            return self.call("POST", f"{path}/actions", other=True, body={
                "expected_revision": revision, "action": action, "operation_id": str(uuid4()), **fields,
            })

        target_done = target_action(f"tasks/{task_id}", target_task["revision"], "complete", selected_habit_ids=[])
        target_proposal = target_action(f"plans/{plan_id}", target_plan["revision"], "evaluate")
        target_decline = str(uuid4())
        with self.engine.begin() as db:
            self._batch(db, "rehearsal", self.other_id)
            self._batch(db, "other-owner", self.owner_id)
            for source, target, kind in (
                (event_key(done["event_id"]), target_done["event_id"], "audit_event"),
                (event_key(proposal["event_id"]), target_proposal["event_id"], "audit_event"),
                (event_key(decline["event_id"]), target_decline, "audit_event"),
                (task["id"], task_id, "task"),
                (plan["id"], plan_id, "project_plan"),
            ):
                db.exec_driver_sql("INSERT INTO data_import_keys VALUES ('rehearsal',?,'v2',?,?,?,NULL,NULL)",
                                   (self.other_id, kind, source, target))
            db.exec_driver_sql("INSERT INTO data_import_keys VALUES ('other-owner',?,'v2','task',?,?,NULL,NULL)",
                               (self.owner_id, task["id"], task_id))
        with Session(self.engine) as db:
            with self.assertRaisesRegex(InvalidPackage, "missing_target_batch"):
                rebuild_confirmation_metadata(db, package, owner=self.owner_id, import_id="rehearsal")
            with self.assertRaisesRegex(InvalidPackage, "cross_account_target_reference"):
                rebuild_confirmation_metadata(db, package, owner=self.owner_id, import_id="other-owner")
            rebuilt = rebuild_confirmation_metadata(db, package, owner=self.other_id, import_id="rehearsal")
        self.assertEqual(rebuilt[target_decline]["proposal_event_id"], target_proposal["event_id"])
        self.assertEqual(rebuilt[target_proposal["event_id"]]["decision_basis"]["tasks"][0]["event_ref"],
                         target_done["event_id"])
        with Session(self.engine) as db, db.begin():
            row = db.get(ProjectPlan, plan_id)
            now = datetime.now(UTC)
            before = snapshot_entity(row)
            after = {**before, "action": "decline", "confirmation": "active", "life": "in_progress",
                     "revision": row.revision + 1, **rebuilt[target_decline]}
            record_event(db, self.other_id, "entity.update", "project_plan", plan_id,
                         datetime.fromisoformat(plan["start_date"]).date(), now, before, after, {},
                         operation_id=target_decline)
            row.confirmation, row.life, row.revision = "active", "in_progress", row.revision + 1
        self.assertFalse(self.call("GET", f"plans/{plan_id}", other=True)["confirmation_eligible"])
        reopened = target_action(f"tasks/{task_id}", target_done["task_revision"], "reopen",
                                 target_completion_id=target_done["event_id"])
        again = target_action(f"tasks/{task_id}", reopened["task_revision"], "complete", selected_habit_ids=[])
        self.assertNotEqual(target_done["event_id"], again["event_id"])
        self.assertTrue(self.call("GET", f"plans/{plan_id}", other=True)["confirmation_eligible"])
        self.assert_integrity()

    def test_v2_rejects_missing_duplicate_and_cross_subject_references(self):
        _, _, _, proposal, _ = self._declined_plan()
        other = self.task("Another Task")
        other_done = self.action("tasks", other, "complete", selected_habit_ids=[])
        foreign = self.call("POST", "tasks", 201, other=True, body={"title": "Foreign"})
        foreign_done = self.call("POST", f"tasks/{foreign['id']}/actions", other=True, body={
            "expected_revision": foreign["revision"], "action": "complete", "selected_habit_ids": [],
            "operation_id": str(uuid4()),
        })
        package = self.export()
        event_ref = event_key(proposal["event_id"])
        for replacement, code in (("0" * 64, "missing_confirmation_event"),
                                  (event_key(foreign_done["event_id"]), "missing_confirmation_event"),
                                  (event_key(other_done["event_id"]), "invalid_confirmation_reference")):
            changed = deepcopy(package)
            events = changed["data"]["collections"]["audit_events"]
            basis = next(row for row in events if row["event_ref"] == event_ref)["decision"]["basis"]
            basis["tasks"][0]["event_ref"] = replacement
            response = self.preview(self._signed(changed), headers=self.owner)
            self.assertEqual((response.status_code, response.json()["detail"]["code"]), (422, code))
        changed = deepcopy(package)
        events = changed["data"]["collections"]["audit_events"]
        events[1]["event_ref"] = events[0]["event_ref"]
        response = self.preview(self._signed(changed), headers=self.owner)
        self.assertEqual((response.status_code, response.json()["detail"]["code"]), (422, "duplicate_identity"))

    def test_decline_binds_the_proposal_even_if_task_completed_again_while_pending(self):
        plan, task = self.plan(), self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        first = self.action("tasks", task, "complete", selected_habit_ids=[])
        proposal = self.action("plans", plan, "evaluate")
        reopened = self.action("tasks", {**task, "revision": first["task_revision"]}, "reopen",
                               target_completion_id=first["event_id"])
        second = self.action("tasks", {**task, "revision": reopened["task_revision"]}, "complete", selected_habit_ids=[])
        decline = self.action("plans", {**plan, "revision": proposal["revision"]}, "decline")
        self.assertTrue(self.call("GET", f"plans/{plan['id']}")["confirmation_eligible"])
        events = {row["event_ref"]: row for row in self.export()["data"]["collections"]["audit_events"]}
        basis = events[event_key(proposal["event_id"])]["decision"]["basis"]
        self.assertEqual(basis["tasks"][0]["event_ref"], event_key(first["event_id"]))
        self.assertNotEqual(basis["tasks"][0]["event_ref"], event_key(second["event_id"]))
        self.assertEqual(events[event_key(decline["event_id"])]["decision"]["proposal_event_ref"],
                         event_key(proposal["event_id"]))

    def test_confirm_binds_pending_proposal_and_manual_confirmation_is_explicit(self):
        plan, task = self.plan(), self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        self.action("tasks", task, "complete", selected_habit_ids=[])
        proposed = self.action("plans", plan, "evaluate")
        confirmed = self.action("plans", {**plan, "revision": proposed["revision"]}, "confirm")
        manual = self.action("plans", self.plan(), "confirm")
        package = self.export()
        audit = {row["event_ref"]: row["decision"] for row in package["data"]["collections"]["audit_events"]}
        self.assertEqual(audit[event_key(confirmed["event_id"])], {
            "kind": "decision", "proposal_event_ref": event_key(proposed["event_id"]),
        })
        self.assertEqual(audit[event_key(manual["event_id"])], {"kind": "manual"})
        self.assertEqual(self.preview(canonical_json(package)).json()["status"], "validated")

    def test_goal_proposal_keeps_nested_phase_task_event_reference(self):
        goal = self.create("goals", name="Nested goal")
        plan = self.plan(enable_phases=True)
        self.relation("goals", "link", goal, "plans", plan)
        task = self.task()
        self.relation("plans", "phase", plan, "tasks", task, phase_id=plan["default_phase_id"])
        done = self.action("tasks", task, "complete", selected_habit_ids=[])
        proposal = self.action("goals", goal, "evaluate")
        package = self.export()
        audit = {row["event_ref"]: row["decision"] for row in package["data"]["collections"]["audit_events"]}
        phase = audit[event_key(proposal["event_id"])]["basis"]["plans"][0]["basis"]["phases"][0]
        self.assertEqual(phase["subject_key"], plan["default_phase_id"])
        self.assertEqual(phase["basis"]["tasks"][0]["event_ref"], event_key(done["event_id"]))
        self.assertEqual(self.preview(canonical_json(package)).json()["status"], "validated")

    def test_new_export_does_not_guess_missing_local_legacy_proposal_evidence(self):
        plan, task = self.plan(), self.task()
        self.relation("plans", "phase", plan, "tasks", task)
        self.action("tasks", task, "complete", selected_habit_ids=[])

        def legacy_event(db, owner, kind, subject, key, day, now, before, after, result, **fields):
            after.pop("decision_basis", None)
            return record_event(db, owner, kind, subject, key, day, now, before, after, result, **fields)

        with patch("app.services.core_api.record_event", side_effect=legacy_event):
            proposed = self.action("plans", plan, "evaluate")
        self.action("plans", {**plan, "revision": proposed["revision"]}, "decline")
        package = self.export()
        audit = {row["event_ref"]: row["decision"] for row in package["data"]["collections"]["audit_events"]}
        self.assertEqual(audit[event_key(proposed["event_id"])], {"kind": "unresolved"})
        response = self.preview(canonical_json(package))
        self.assertEqual(response.json()["errors"], [{"code": "confirmation_evidence_not_portable"}])

    def test_external_audit_is_never_returned_as_operation_receipt(self):
        task = self.task()
        event_id = str(uuid4())
        with self.engine.begin() as db:
            self._batch(db, "batch", self.owner_id)
            insert = """INSERT INTO audit_events(id,user_id,subject_kind,subject_key,event_type,business_date,
                      recorded_at,actor_kind,request_hash,result_json,after_json,import_id)
                      VALUES (?,?,'task',?,'entity.create','1970-01-01',0,'user',?,'{}','{}','batch')"""
            db.exec_driver_sql(insert, (event_id, self.owner_id, task["id"], "0" * 64))
            with self.assertRaises(IntegrityError):
                db.exec_driver_sql(insert, (str(uuid4()), self.other_id, task["id"], "0" * 64))
        self.assertEqual(self.client.get(f"/api/v2/operations/{event_id}", headers=self.owner).status_code, 404)

    @staticmethod
    def _batch(db, key, owner, committed=0):
        db.exec_driver_sql("""INSERT INTO data_import_batches VALUES
            (?,?,'operation','preview',?,?,1,?,0,'{}')""", (key, owner, "0" * 64, "1" * 64, committed))

    def test_imported_trash_protects_original_delete_time_in_service_and_sql(self):
        task = self.task()
        resource = f"tasks/{task['id']}"
        historical = datetime(2024, 1, 1, tzinfo=UTC)
        now = epoch_microseconds(datetime.now(UTC))
        with patch("app.services.habit_rules.utc_now", return_value=historical):
            self.call("DELETE", resource, 204)
        deletion = self.call("GET", resource + "/delete-impact")
        with self.engine.begin() as db:
            self._batch(db, "batch", self.owner_id, now)
            # Provide the prior explicit purge evidence so the new guard is what refuses deletion.
            db.exec_driver_sql("""INSERT INTO audit_events(id,user_id,subject_kind,subject_key,event_type,business_date,
                recorded_at,actor_kind,request_hash,result_json,before_json,after_json)
                VALUES ('prior-purge',?,'task',?,'entity.purge','2024-03-01',1709251200000000,'user',?,'{}',?,'{}')""",
                (self.owner_id, task["id"], "0" * 64, json.dumps({"deleted_at": deletion["deleted_at"]})))
            db.exec_driver_sql("""INSERT INTO data_import_keys
                VALUES ('batch',?, 'v1','task','old-id',?,?,?)""",
                (self.owner_id, task["id"], deletion["revision"], now + portability_v16.RETENTION_US))
            with self.assertRaisesRegex(IntegrityError, "import retention period"):
                db.exec_driver_sql("DELETE FROM tasks WHERE id=?", (task["id"],))
        protected = self.call("GET", resource + "/delete-impact")
        self.assertEqual(protected["deleted_at"], deletion["deleted_at"])
        self.assertIn("retention_period", protected["blockers"])
        self.assert_integrity()


class PortabilityMigrationTests(unittest.TestCase):
    def test_v15_upgrade_failure_rolls_back_then_preserves_rows(self):
        with ExitStack() as cleanup:
            directory = cleanup.enter_context(TemporaryDirectory())
            path = Path(directory) / "v15.sqlite"
            engine = create_db_engine(f"sqlite:///{path.as_posix()}")
            cleanup.callback(engine.dispose)
            with engine.begin() as db:
                db.exec_driver_sql(f"PRAGMA application_id={APPLICATION_ID}")
            with patch.object(migrations, "CURRENT_VERSION", 15):
                migrations.migrate(engine)
            with engine.begin() as db:
                db.exec_driver_sql("INSERT INTO users (id,username,password_hash) VALUES (1,'fixture','test')")
            before = path.read_bytes()
            upgrade = migrations._MIGRATIONS[16]

            def interrupt(db):
                upgrade(db)
                raise KeyboardInterrupt

            with (patch.object(migrations, "CURRENT_VERSION", 16),
                  patch.dict(migrations._MIGRATIONS, {16: interrupt}), self.assertRaises(KeyboardInterrupt)):
                migrations.migrate(engine)
            self.assertEqual(path.read_bytes(), before)
            with patch.object(migrations, "CURRENT_VERSION", 16):
                self.assertEqual(migrations.migrate(engine), 16)
            with engine.connect() as db:
                self.assertEqual(db.exec_driver_sql("SELECT id,username FROM users").all(), [(1, "fixture")])
                self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
                self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def test_v17_upgrade_keeps_nonempty_import_metadata_and_audit(self):
        with ExitStack() as cleanup:
            directory = cleanup.enter_context(TemporaryDirectory())
            engine = create_db_engine(f"sqlite:///{(Path(directory) / 'v16.sqlite').as_posix()}")
            cleanup.callback(engine.dispose)
            with patch.object(migrations, "CURRENT_VERSION", 16):
                migrations.migrate(engine)
            with engine.begin() as db:
                db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES (1,'fixture','test')")
                PreviewTests._batch(db, "batch", 1, committed=1)
                db.exec_driver_sql("""INSERT INTO data_import_keys VALUES
                    ('batch',1,'v1','task','source','target',4,2592000000001)""")
                db.exec_driver_sql("""INSERT INTO audit_events(
                    id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,
                    actor_kind,request_hash,result_json,after_json,import_id)
                    VALUES ('event',1,'entity.create','task','target','1970-01-01',0,'user',?,'{}','{}','batch')""",
                    ("0" * 64,))
            queries = (
                "SELECT * FROM data_import_batches", "SELECT * FROM data_import_keys",
                """SELECT rowid,id,user_id,event_type,subject_kind,subject_key,business_date,recorded_at,
                    actor_kind,request_hash,result_json,before_json,after_json,related_event_id,import_id
                    FROM audit_events ORDER BY rowid""",
            )
            with engine.connect() as db:
                before = [db.exec_driver_sql(sql).all() for sql in queries]
            original = migrations._MIGRATIONS[17]

            def interrupt(db):
                original(db)
                raise KeyboardInterrupt

            with patch.dict(migrations._MIGRATIONS, {17: interrupt}), self.assertRaises(KeyboardInterrupt):
                migrations.migrate(engine)
            with engine.connect() as db:
                self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 16)
                self.assertEqual([db.exec_driver_sql(sql).all() for sql in queries], before)
            self.assertEqual(migrations.migrate(engine), 17)
            self.assertEqual(migrations.migrate(engine), 17)
            with engine.begin() as db:
                self.assertEqual([db.exec_driver_sql(sql).all() for sql in queries], before)
                for version in (2, 3):
                    db.exec_driver_sql("""INSERT INTO data_import_batches VALUES
                        (?,1,?,'preview',?,?,?,1,0,'{}')""",
                        (f"batch-{version}", f"operation-{version}", "0" * 64, "1" * 64, version))
                self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
                self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
