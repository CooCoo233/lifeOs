"""Verify the four planning create contracts against isolated SQLite."""

import hashlib
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.create_idempotency import CreateIdempotency
from tests import test_history_snapshot_api as fixture


class PlanningCreationTests(unittest.TestCase):
    setUpClass = classmethod(fixture.HistorySnapshotApiTests.setUpClass.__func__)
    setUp = fixture.HistorySnapshotApiTests.setUp
    running_app = staticmethod(fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(fixture.HistorySnapshotApiTests.bearer)

    def create(self, path, body, *, key=None, account=None, status=201):
        headers = dict(self.owner if account is None else account)
        if key is not None:
            headers["Idempotency-Key"] = key
        response = self.client.post(f"/api/v2/{path}", headers=headers, json=body)
        self.assertEqual(response.status_code, status, response.text)
        return response

    def receipt(self, key, *, account=None):
        return self.client.get(f"/api/v2/create-operations/{key}",
                               headers=self.owner if account is None else account)

    def plan(self, **values):
        return self.create("plans", {"name": "Plan", "kind": "staged", "start_date": "2024-02-29", **values}).json()

    def action(self, collection, row, action):
        return self.create(f"{collection}/{row['id']}/actions",
                           {"action": action, "expected_revision": row["revision"], "operation_id": str(uuid4())},
                           status=200).json()

    def test_default_phase_is_recovered_after_committed_response_is_lost(self):
        key = str(uuid4())
        body = {"name": "Atomic", "kind": "staged", "start_date": "2024-02-29",
                "end_date": "2024-03-05", "enable_phases": True}

        async def disconnect(scope, receive, send):
            async def drop_success(message):
                if message["type"] == "http.response.start" and message["status"] == 201:
                    raise ConnectionAbortedError("lost committed plan")
                await send(message)
            await self.client.app(scope, receive, drop_success)

        with TestClient(disconnect) as client, self.assertRaisesRegex(ConnectionAbortedError, "lost committed plan"):
            client.post("/api/v2/plans", headers={**self.owner, "Idempotency-Key": key}, json=body)
        receipt = self.receipt(key)
        self.assertEqual(receipt.status_code, 200)
        plan = receipt.json()
        self.assertEqual(self.receipt(key, account=self.other).status_code, 404)
        replay = self.create("plans", body, key=key)
        self.assertEqual(replay.content, receipt.content)
        self.assertEqual(replay.headers["Idempotency-Status"], "replayed")
        self.create("plans", {**body, "enable_phases": False}, key=key, status=409)

        listing = self.client.get("/api/v2/plans", headers=self.owner).json()
        self.assertEqual([row["id"] for row in listing], [plan["id"]])
        detail = self.client.get(f"/api/v2/plans/{plan['id']}", headers=self.owner).json()
        self.assertIsNone(detail["default_phase_id"])
        children = self.client.get(f"/api/v2/plans/{plan['id']}/phases", headers=self.owner).json()
        self.assertEqual([(row["id"], row["plan_id"], row["name"], row["start_date"], row["end_date"], row["position"])
                          for row in children],
                         [(plan["default_phase_id"], plan["id"], "默认阶段", "2024-02-29", "2024-03-05", 0)])

    def test_both_child_routes_bind_parent_check_visibility_and_preserve_receipts(self):
        goal = self.create("goals", {"name": "Goal"}).json()
        other_goal = self.create("goals", {"name": "Other goal"}).json()
        first, second = self.plan(), self.plan()
        cases = (
            ("goals", "milestones", goal, other_goal, {"name": "Child"}, "goal_id"),
            ("plans", "phases", first, second, {"name": "Child", "start_date": "2024-02-29"}, "plan_id"),
        )
        for collection, child, parent, other_parent, body, owner_field in cases:
            with self.subTest(child=child):
                path = f"{collection}/{parent['id']}/{child}"
                key = str(uuid4())
                first_post = self.create(path, body, key=key)
                self.assertEqual(first_post.headers["Idempotency-Status"], "created")
                self.assertEqual(first_post.json()[owner_field], parent["id"])
                self.create(f"{collection}/{other_parent['id']}/{child}", body, key=key, status=409)

                rejected = str(uuid4())
                self.create(path, body, key=rejected, account=self.other, status=404)
                self.assertEqual(self.receipt(rejected, account=self.other).status_code, 404)
                self.assertEqual(self.receipt(key, account=self.other).status_code, 404)
                self.create(f"{collection}/{uuid4()}/{child}", body, key=rejected, status=404)
                self.assertEqual(self.receipt(rejected).status_code, 404)

                # A disposable parent without children can be soft-deleted through the public API.
                parent_path = f"/api/v2/{collection}/{other_parent['id']}"
                self.assertEqual(self.client.delete(parent_path, headers=self.owner).status_code, 204)
                self.create(f"{collection}/{other_parent['id']}/{child}", body, key=rejected, status=404)
                self.assertEqual(self.receipt(rejected).status_code, 404)
                self.assertEqual(self.receipt(key).content, first_post.content)

    def test_archived_parents_reject_new_children_but_keep_receipts_and_allow_after_resume(self):
        goal = self.create("goals", {"name": "Goal"}).json()
        plan = self.plan()
        for collection, parent, child, body in (
            ("goals", goal, "milestones", {"name": "Original"}),
            ("plans", plan, "phases", {"name": "Original", "start_date": "2024-02-29"}),
        ):
            with self.subTest(child=child):
                path = f"{collection}/{parent['id']}/{child}"
                old_key, new_key = str(uuid4()), str(uuid4())
                original = self.create(path, body, key=old_key)
                archived = self.action(collection, parent, "archive")
                new_body = {**body, "name": "New"}
                error = self.create(path, new_body, key=new_key, status=409)
                self.assertEqual(error.json()["detail"], "请先恢复已归档的父资源")
                self.create(path, new_body, status=409)
                self.assertEqual(self.receipt(new_key).status_code, 404)
                self.assertEqual(self.receipt(old_key).content, original.content)
                replay = self.create(path, body, key=old_key)
                self.assertEqual(replay.content, original.content)
                self.assertEqual(replay.headers["Idempotency-Status"], "replayed")
                self.action(collection, archived, "resume")
                new = self.create(path, new_body, key=new_key)
                self.assertNotEqual(new.json()["id"], original.json()["id"])
                self.assertEqual(self.receipt(new_key).content, new.content)

    def test_append_includes_archived_phases_but_excludes_deleted_and_other_plans(self):
        plan = self.plan(end_date="2024-03-05", enable_phases=True)
        path = f"plans/{plan['id']}/phases"
        archived = self.create(path, {"name": "Archived", "start_date": "2024-02-29", "position": 8}).json()
        self.action("phases", archived, "archive")
        deleted = self.create(path, {"name": "Deleted", "start_date": "2024-02-29", "position": 20}).json()
        self.assertEqual(self.client.delete(f"/api/v2/phases/{deleted['id']}", headers=self.owner).status_code, 204)
        other = self.plan()
        self.create(f"plans/{other['id']}/phases", {"name": "Other", "start_date": "2024-02-29", "position": 30})
        first = self.create(path, {"name": "Outside parent", "start_date": "2024-03-06"}).json()
        second = self.create(path, {"name": "Explicit", "start_date": "2024-02-01", "position": 4}).json()
        self.assertEqual((first["position"], second["position"]), (9, 4))
        rows = self.client.get(f"/api/v2/{path}", headers=self.owner).json()
        self.assertEqual([row["id"] for row in rows], [plan["default_phase_id"], second["id"], first["id"]])
        self.create(path, {"name": "Reversed", "start_date": "2024-03-06", "end_date": "2024-03-05"}, status=422)
        self.create(path, {"name": "Fraction", "start_date": "2024-03-06", "position": 1.5}, status=422)
        self.create(path, {"name": "Null", "start_date": "2024-03-06", "position": None}, status=422)

    def test_concurrent_omitted_positions_are_distinct_and_replay_preserves_them(self):
        path = f"plans/{self.plan()['id']}/phases"
        commands = [({"name": f"Phase {index}", "start_date": "2024-02-29"}, str(uuid4()))
                    for index in range(2)]
        barrier = Barrier(len(commands))

        def submit(command):
            body, key = command
            barrier.wait(timeout=10)
            return self.create(path, body, key=key)

        with ThreadPoolExecutor(max_workers=len(commands)) as pool:
            futures = [pool.submit(submit, command) for command in commands]
            responses = [future.result(timeout=15) for future in futures]
        self.assertCountEqual([response.json()["position"] for response in responses], [0, 1])
        for (body, key), response in zip(commands, responses):
            self.assertEqual(self.create(path, body, key=key).content, response.content)
            self.assertEqual(self.receipt(key).content, response.content)
            self.create(path, {**body, "position": 0}, key=key, status=409)
        rows = self.client.get(f"/api/v2/{path}", headers=self.owner).json()
        self.assertEqual([row["position"] for row in rows], [0, 1])

    def test_legacy_phase_fingerprint_replays_without_adding_a_phase(self):
        plan = self.plan(enable_phases=True)
        path = f"plans/{plan['id']}/phases"
        key = str(uuid4())
        body = {"name": "Old client", "start_date": "2024-02-29"}
        explicit = {**body, "position": 0}
        original = self.create(path, explicit, key=key)
        self.create(path, body, key=key, status=409)

        legacy = {"route": path, "body": {**explicit, "end_date": None}}
        canonical = json.dumps(["v1", "v2.create", legacy], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        with Session(self.engine) as db, db.begin():
            receipt = db.get(CreateIdempotency, (self.owner_id, "v2.create", key))
            receipt.request_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

        self.assertEqual(self.create(path, body, key=key).content, original.content)
        self.assertEqual(self.create(path, explicit, key=key).content, original.content)
        self.create(path, {**body, "position": 1}, key=key, status=409)
        rows = self.client.get(f"/api/v2/{path}", headers=self.owner).json()
        self.assertCountEqual([row["id"] for row in rows], [plan["default_phase_id"], original.json()["id"]])

    def test_append_at_sqlite_position_limit_returns_conflict_without_receipt(self):
        path = f"plans/{self.plan()['id']}/phases"
        body = {"name": "Last", "start_date": "2024-02-29"}
        self.create(path, {**body, "position": 2**63 - 1})
        key = str(uuid4())
        error = self.create(path, {**body, "name": "Overflow"}, key=key, status=409)
        self.assertEqual(error.json()["detail"], "阶段排序位置已达上限")
        self.assertEqual(self.receipt(key).status_code, 404)

    def test_beijing_default_and_date_validation_are_bound_to_creation_receipt(self):
        key = str(uuid4())
        before = datetime(2026, 11, 28, 15, 59, tzinfo=UTC)
        with patch("app.core.business_time.utc_now", return_value=before) as clock:
            goal = self.create("goals", {"name": "Before"}, key=key).json()
            self.assertEqual((goal["start_date"], goal["time_type"]), ("2026-11-28", "long"))
            clock.return_value += timedelta(minutes=1)
            after = self.create("goals", {"name": "After"}).json()
            self.assertEqual(after["start_date"], "2026-11-29")
            self.assertEqual(self.create("goals", {"name": "Before"}, key=key).json(), goal)
            self.assertEqual(self.receipt(key).json(), goal)
            self.create("goals", {"name": "Past target", "target_date": "2026-11-28"}, status=422)
        self.create("goals", {"name": "Malformed", "start_date": "2024-2-29"}, status=422)
        self.create("plans", {"name": "Missing", "kind": "staged"}, status=422)
        self.create("plans", {"name": "Missing kind", "start_date": "2024-02-29"}, status=422)
        self.create("plans", {"name": "Invalid day", "kind": "staged", "start_date": "2025-02-29"}, status=422)
        self.create(f"plans/{self.plan()['id']}/phases", {"name": "Missing date"}, status=422)
        self.create("goals", {"name": "Unauthorized", "user_id": self.other_id}, status=422)

    def test_create_names_normalize_all_database_edge_whitespace(self):
        key = str(uuid4())
        first = self.create("goals", {"name": "\x1cGoal\x1f"}, key=key)
        self.assertEqual(first.json()["name"], "Goal")
        self.assertEqual(self.create("goals", {"name": "Goal"}, key=key).content, first.content)
        self.create("goals", {"name": "\x1c\x1f"}, key=str(uuid4()), status=422)
