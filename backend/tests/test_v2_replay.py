"""Public API regression tests for committed creates and deletion generations."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.db import migrations
from app.db.database import create_db_engine
from tests import test_history_snapshot_api as fixture


class ReplayTests(unittest.TestCase):
    setUpClass = classmethod(fixture.HistorySnapshotApiTests.setUpClass.__func__)
    setUp = fixture.HistorySnapshotApiTests.setUp
    running_app = staticmethod(fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(fixture.HistorySnapshotApiTests.bearer)

    def post(self, path, body, key=None, status=201):
        headers = self.owner if key is None else {**self.owner, "Idempotency-Key": key}
        response = self.client.post("/api/v2/" + path, headers=headers, json=body)
        self.assertEqual(response.status_code, status, response.text)
        return response.json() if response.content else None

    def test_lost_create_response_and_deleted_resource(self):
        key = str(uuid4())
        args = ("tasks", {"title": "one"}, key)
        async def disconnect(scope, receive, send):
            async def drop_success(message):
                if message["type"] == "http.response.start" and message["status"] == 201:
                    raise ConnectionAbortedError("lost committed response")
                await send(message)
            await self.client.app(scope, receive, drop_success)

        with TestClient(disconnect) as client, self.assertRaisesRegex(ConnectionAbortedError, "lost committed"):
            client.post("/api/v2/tasks", headers={**self.owner, "Idempotency-Key": key}, json=args[1])
        result = self.post(*args)
        path = "/api/v2/tasks/" + result["id"]
        self.assertEqual(len(self.client.get("/api/v2/tasks", headers=self.owner).json()), 1)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.post(*args), result)
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        self.post("tasks", {"title": "different"}, key, status=409)
        receipt = "/api/v2/create-operations/" + key
        self.assertEqual(self.client.get(receipt, headers=self.owner).json(), result)
        self.assertEqual(self.client.get(receipt, headers=self.other).status_code, 404)
        other = self.client.post("/api/v2/tasks", headers={**self.other, "Idempotency-Key": key},
                                 json={"title": "one"})
        self.assertEqual(other.status_code, 201)
        self.assertNotEqual(other.json()["id"], result["id"])
        self.assertEqual(self.client.get(receipt, headers=self.other).json(), other.json())

    def test_restore_receipt_cannot_restore_second_deletion(self):
        item = self.post("tasks", {"title": "original"})
        path = "/api/v2/tasks/" + item["id"]
        restore = "recycle-bin/tasks/" + item["id"] + "/restore"
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        revision = self.client.get(path + "/delete-impact", headers=self.owner).json()["revision"]
        command = {"operation_id": str(uuid4()), "expected_revision": revision}
        self.post(restore, command, status=204)
        self.post(restore, command, status=204)
        self.post(restore.replace("tasks/", "occurrences/"), command, status=409)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.post(restore, command, status=204)
        self.post(restore, {**command, "operation_id": str(uuid4())}, status=409)
        self.post(restore, None, status=422)
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        next_revision = self.client.get(path + "/delete-impact", headers=self.owner).json()["revision"]
        self.post(restore, {**command, "expected_revision": next_revision}, status=409)
        self.post(restore, {"operation_id": str(uuid4()), "expected_revision": next_revision}, status=204)
        self.assertEqual(self.client.get(path, headers=self.owner).json()["id"], item["id"])

    def test_expired_and_pruned_keys_cannot_create_again(self):
        from app.services import create_idempotency as receipts

        key = str(uuid4())
        with patch.object(receipts, "_now_us", return_value=1) as clock:
            self.post("tasks", {"title": "One"}, key)
            clock.return_value += receipts.REPLAY_WINDOW_US
            for pruned in (False, True):
                if pruned:
                    with Session(self.engine) as db:
                        self.assertEqual(receipts.prune_expired(db), 1)
                self.post("tasks", {"title": "One"}, key, status=410)
                response = self.client.get("/api/v2/create-operations/" + key, headers=self.owner)
                self.assertEqual(response.status_code, 410)
        self.assertEqual(len(self.client.get("/api/v2/tasks", headers=self.owner).json()), 1)

    def test_bound_restore_races_purge_and_receipts_survive(self):
        item = self.post("tasks", {"title": "One"})
        resource = "tasks/" + item["id"]
        route = "/api/v2/recycle-bin/" + resource
        when = datetime(2024, 1, 1, tzinfo=UTC)
        with patch("app.services.habit_rules.utc_now", return_value=when) as clock:
            self.assertEqual(self.client.delete("/api/v2/" + resource, headers=self.owner).status_code, 204)
            revision = self.client.get("/api/v2/" + resource + "/delete-impact", headers=self.owner).json()["revision"]
            clock.return_value += timedelta(days=31)
            commands = {action: {"expected_revision": revision, "operation_id": str(uuid4())}
                        for action in ("restore", "purge")}
            barrier = Barrier(2)
            def submit(action):
                barrier.wait(timeout=10)
                return self.client.post(route + "/" + action, headers=self.owner, json=commands[action])

            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = {action: pool.submit(submit, action) for action in commands}
                outcomes = {action: job.result(timeout=15).status_code for action, job in jobs.items()}
            self.assertIn(outcomes, ({"restore": 204, "purge": 409}, {"restore": 404, "purge": 200}))
            for action, command in commands.items():
                receipt = "/api/v2/operations/" + command["operation_id"]
                won = outcomes[action] < 300
                self.assertEqual(self.client.get(receipt, headers=self.owner).status_code, 200 if won else 404)
                if won:
                    self.assertEqual(self.client.post(route + "/" + action, headers=self.owner,
                                                      json=command).status_code, outcomes[action])

    def test_all_create_routes_replay_and_bind_parent(self):
        def twice(path, body, status=201):
            key = str(uuid4())
            first = self.post(path, body, key, status)
            self.assertEqual(self.post(path, body, key, status), first)
            self.assertEqual(self.client.get("/api/v2/create-operations/" + key, headers=self.owner).json(), first)
            return first, key

        day = "2024-01-01"
        goal, _ = twice("goals", {"name": "Goal"})
        plan, _ = twice("plans", {"name": "Plan", "kind": "staged", "start_date": day, "enable_phases": True})
        phase, key = twice(f"plans/{plan['id']}/phases", {"name": "Phase", "start_date": day})
        self.assertEqual(phase["plan_id"], plan["id"])
        another = self.post("plans", {"name": "Plan", "kind": "staged", "start_date": day})
        self.post(f"plans/{another['id']}/phases", {"name": "Phase", "start_date": day}, key, 409)
        twice(f"goals/{goal['id']}/milestones", {"name": "Milestone"})
        task, _ = twice("tasks", {"title": "Task"})
        twice("arrangements", {"task_id": task["id"], "arrangement_date": day})
        template, _ = twice("task-templates", {"title": "Template", "frequency": "daily", "anchor_date": day})
        twice(f"task-templates/{template['id']}/occurrences", {"start_date": day}, 200)
        twice(f"goals/{goal['id']}/progress-snapshots", None)
        twice(f"plans/{plan['id']}/progress-snapshots", None)
        twice("history/snapshots", {"date": day})
        self.post("history/snapshots", {"date": day}, status=409)

    def test_concurrent_create_and_receipt_failure_rollback(self):
        body = {"name": "Atomic", "kind": "staged", "start_date": "2024-01-01", "enable_phases": True}
        key = str(uuid4())
        def interrupt(conn, cursor, statement, parameters, context, many):
            if statement.startswith("INSERT INTO create_idempotency"):
                raise RuntimeError("receipt fault")

        event.listen(self.engine, "before_cursor_execute", interrupt)
        try:
            with self.assertRaisesRegex(RuntimeError, "receipt fault"):
                self.post("plans", body, key)
        finally:
            event.remove(self.engine, "before_cursor_execute", interrupt)
        with Session(self.engine) as db:
            for table in ("project_plans", "plan_phases", "create_idempotency"):
                self.assertEqual(db.scalar(text(f"SELECT count(*) FROM {table}")), 0)

        barrier = Barrier(2)
        def submit():
            barrier.wait(timeout=10)
            return self.client.post("/api/v2/plans", headers={**self.owner, "Idempotency-Key": key}, json=body)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            responses = [job.result(timeout=15) for job in futures]
        self.assertEqual([r.status_code for r in responses], [201, 201])
        self.assertEqual(responses[0].content, responses[1].content)
        self.assertEqual({r.headers["Idempotency-Status"] for r in responses}, {"created", "replayed"})
        with Session(self.engine) as db:
            for table in ("project_plans", "plan_phases", "create_idempotency"):
                self.assertEqual(db.scalar(text(f"SELECT count(*) FROM {table}")), 1)
            self.assertEqual(db.scalar(text("PRAGMA integrity_check")), "ok")
            self.assertEqual(db.execute(text("PRAGMA foreign_key_check")).all(), [])


class ReceiptMigrationTests(unittest.TestCase):
    def test_v14_receipts_and_tombstones_survive_upgrade_and_interruption(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "fixture.sqlite")
            engine = create_db_engine(f"sqlite:///{path.as_posix()}")
            try:
                with patch.object(migrations, "CURRENT_VERSION", 14):
                    migrations.migrate(engine)
                with engine.begin() as db:
                    db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES(1,'owner','fixture')")
                    db.exec_driver_sql("INSERT INTO create_idempotency VALUES(1,'tasks.create','one','original','{}',99)")
                    db.exec_driver_sql("INSERT INTO create_idempotency VALUES(1,'plans.create','two',NULL,NULL,1)")
                    rows = db.exec_driver_sql("SELECT * FROM create_idempotency ORDER BY key").all()
                previous = path.read_bytes()
                upgrade = migrations._MIGRATIONS[15]
                def interrupt(db):
                    upgrade(db)
                    raise KeyboardInterrupt
                with patch.dict(migrations._MIGRATIONS, {15: interrupt}), self.assertRaises(KeyboardInterrupt):
                    migrations.migrate(engine)
                self.assertEqual(path.read_bytes(), previous)
                with patch.object(migrations, "CURRENT_VERSION", 15):
                    self.assertEqual(migrations.migrate(engine), 15)
                    self.assertEqual(migrations.migrate(engine), 15)
                with engine.connect() as db:
                    self.assertEqual(db.exec_driver_sql("SELECT * FROM create_idempotency ORDER BY key").all(), rows)
                    self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
                    self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
            finally:
                engine.dispose()
