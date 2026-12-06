import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.db.migrations import migrate
from app.db.task_actions import apply_task_action
from app.main import create_app
from app.models import AuditEvent, DailyPlanArrangement, Task, User

TASKS = "/api/tasks"


class TaskApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-task-api-")
        self.addCleanup(work.cleanup)
        self.url = f"sqlite:///{Path(work.name, 'test.db').as_posix()}"
        self.engine = create_db_engine(self.url)
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash) for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner, self.other = (
                {"Authorization": f"Bearer {issue_access_token(db, user.id)}"} for user in users
            )
        self.lifecycle = ExitStack()
        self.addCleanup(self.lifecycle.close)
        self.client = self.lifecycle.enter_context(self.running_app(self.engine))

    @staticmethod
    @contextmanager
    def running_app(engine: Engine) -> Iterator[TestClient]:
        # 实际进入启动生命周期；Session 和版本检查共用此临时文件。
        with patch.multiple("app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine)):
            with TestClient(create_app()) as client:
                yield client

    def login(self, client: TestClient, username: str) -> dict[str, str]:
        response = client.post("/api/auth/login", json={"username": username, "password": self.password})
        self.assertEqual(response.status_code, 200)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def create_task(self, headers: dict[str, str], **fields: object) -> dict:
        response = self.client.post(TASKS, headers=headers, json={"title": "复习", **fields})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def list_tasks(self, headers: dict[str, str]) -> list[dict]:
        response = self.client.get(TASKS, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.json()

    def test_create_read_edit_and_delete(self) -> None:
        self.assertEqual(self.list_tasks(self.owner), [])
        task = self.create_task(self.owner, title="  复习  ", note="  重点  ")
        self.assertEqual(UUID(task["id"]).version, 4)
        self.assertEqual(task, {
            "id": task["id"], "title": "复习", "priority": "medium", "status": "todo",
            "due": None, "note": "重点", "created_at": task["created_at"], "updated_at": task["created_at"],
        })
        self.assertTrue(task["created_at"].endswith("Z"))
        self.assertEqual(self.list_tasks(self.owner), [task])

        path = f"{TASKS}/{task['id']}"
        response = self.client.patch(path, headers=self.owner, json={"title": "  阅读  ", "priority": "high"})
        self.assertEqual(response.status_code, 200)
        updated = response.json()
        self.assertEqual(updated, {**task, "title": "阅读", "priority": "high", "updated_at": updated["updated_at"]})
        response = self.client.patch(path, headers=self.owner, json={"note": None})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {**updated, "note": None, "updated_at": response.json()["updated_at"]})
        self.assertEqual(self.list_tasks(self.owner), [response.json()])
        response = self.client.delete(path, headers=self.owner)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertEqual(self.list_tasks(self.owner), [])
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 404)

    def test_explicit_status_transitions_and_utc_audit_times(self) -> None:
        with patch("app.routers.tasks.datetime") as clock:
            clock.now.return_value = datetime(2024, 2, 29, 23, 59, 0, tzinfo=UTC)
            task = self.create_task(self.owner)
            path = f"{TASKS}/{task['id']}"
            for minute, status in enumerate(("doing", "done", "done", "todo")):
                with self.subTest(status=status, minute=minute):
                    timestamp = datetime(2024, 3, 1, 0, minute, tzinfo=UTC)
                    clock.now.return_value = timestamp
                    response = self.client.patch(path, headers=self.owner, json={"status": status})
                    self.assertEqual(response.status_code, 200)
                    expected = {**task, "status": status, "updated_at": timestamp.isoformat().replace("+00:00", "Z")}
                    self.assertEqual(response.json(), expected)
                    self.assertEqual(self.list_tasks(self.owner), [expected])
        with Session(self.engine) as db:
            events = db.scalars(select(AuditEvent).where(AuditEvent.subject_key == task["id"])
                                .order_by(AuditEvent.recorded_at)).all()
            self.assertCountEqual([event.event_type for event in events],
                                  ["entity.create", "entity.update", "task.complete", "task.reopen"])
            completed, reopened = (event for event in events if event.event_type.startswith("task."))
            self.assertEqual(reopened.related_event_id, completed.id)
            self.assertEqual(completed.business_date, "2024-03-01")
            self.assertIsNone(db.get(Task, task["id"]).completed_at)

    def test_concurrent_legacy_repeats_create_one_completion_and_one_reopen(self) -> None:
        task_id = self.create_task(self.owner)["id"]
        path = f"{TASKS}/{task_id}"
        for target in ("done", "doing"):
            barrier = Barrier(2)

            def write():
                barrier.wait(timeout=5)
                return self.client.patch(path, headers=self.owner, json={"status": target})

            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = pool.submit(write), pool.submit(write)
                for response in (first.result(timeout=15), second.result(timeout=15)):
                    self.assertEqual((response.status_code, response.json()["status"]), (200, target))
        with Session(self.engine) as db:
            task = db.get(Task, task_id)
            events = {event.event_type: event for event in db.scalars(
                select(AuditEvent).where(AuditEvent.subject_key == task_id),
            )}
            self.assertEqual(set(events), {"entity.create", "task.complete", "task.reopen"})
            self.assertEqual(len(db.scalars(select(AuditEvent).where(AuditEvent.subject_key == task_id)).all()), 3)
            self.assertEqual(events["task.reopen"].related_event_id, events["task.complete"].id)
            self.assertEqual((task.life, task.outcome, task.revision), ("in_progress", "open", 3))

    def test_extended_states_reject_legacy_writes_and_skip_restores_via_action(self) -> None:
        task_id = self.create_task(self.owner)["id"]
        path = f"{TASKS}/{task_id}"
        for life, outcome in (("on_hold", "open"), ("archived", "open"), ("in_progress", "skipped")):
            with Session(self.engine) as db, db.begin():
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                task = db.get(Task, task_id)
                task.life = life
                db.flush()
                if outcome == "skipped":
                    apply_task_action(db, task, "skip", operation_id=str(uuid4()), expected_revision=task.revision)
                self.assertEqual((task.life, task.outcome), (life, outcome))
            self.assertEqual(self.client.get(TASKS, headers=self.owner).status_code, 409)
            self.assertEqual(self.client.patch(path, headers=self.owner, json={"status": "todo"}).status_code, 409)
            self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 409)
            self.assertEqual(self.list_tasks(self.other), [])
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            task = db.get(Task, task_id)
            apply_task_action(db, task, "restore-skip", operation_id=str(uuid4()), expected_revision=task.revision,
                              restored_life="not_started")
        self.assertEqual(self.list_tasks(self.owner)[0]["status"], "todo")

    def test_soft_delete_keeps_references_and_restore_is_audited(self) -> None:
        created = self.create_task(self.owner, status="done")
        task_id = created["id"]
        path = f"{TASKS}/{task_id}"
        with Session(self.engine) as db, db.begin():
            task = db.get(Task, task_id)
            completion_id = task.current_completion_id
            self.assertIsNotNone(task.completed_at)
            arrangement = DailyPlanArrangement(user_id=task.user_id, task_id=task.id, arrangement_date="2040-02-29")
            db.add(arrangement)
            db.flush()
            arrangement_id = arrangement.id
        self.assertEqual(self.client.delete(path, headers=self.other).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.patch(path, headers=self.owner, json={"status": "doing"}).status_code, 404)
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            task = db.get(Task, task_id)
            self.assertIsNotNone(task.deleted_at)
            self.assertEqual(task.current_completion_id, completion_id)
            self.assertEqual(db.get(DailyPlanArrangement, arrangement_id).task_id, task_id)
            apply_task_action(db, task, "restore-from-trash", operation_id=str(uuid4()),
                              expected_revision=task.revision)
            self.assertEqual(set(db.scalars(select(AuditEvent.event_type).where(AuditEvent.subject_key == task_id))),
                             {"entity.create", "task.complete", "task.soft-delete", "task.restore-from-trash"})
        self.assertEqual(self.list_tasks(self.owner)[0]["status"], "done")

    def test_due_dates_move_between_calendar_days_and_can_be_cleared(self) -> None:
        task = self.create_task(self.owner, due="2024-02-28", note="计划内", status="doing", priority="low")
        undated = self.create_task(self.owner, due=None)
        self.assertEqual(task["due"], "2024-02-28")
        self.assertIsNone(undated["due"])
        path = f"{TASKS}/{task['id']}"
        for day in ("2024-02-29", "2024-03-01", None):
            response = self.client.patch(path, headers=self.owner, json={"due": day})
            self.assertEqual(response.status_code, 200)
            saved = {item["id"]: item for item in self.list_tasks(self.owner)}
            self.assertEqual(saved[task["id"]], {**task, "due": day, "updated_at": response.json()["updated_at"]})
            self.assertEqual(saved[undated["id"]], undated)

    def test_list_order_is_creation_time_then_id(self) -> None:
        with patch("app.routers.tasks.datetime") as clock:
            clock.now.return_value = datetime(2024, 3, 2, tzinfo=UTC)
            later = self.create_task(self.owner)
            clock.now.return_value = datetime(2024, 3, 1, tzinfo=UTC)
            tied = sorted([self.create_task(self.owner), self.create_task(self.owner)], key=lambda task: task["id"])
        self.assertEqual(self.list_tasks(self.owner), [*tied, later])

    def test_invalid_writes_return_string_detail_and_keep_stored_tasks(self) -> None:
        task = self.create_task(self.owner, due="2024-02-29", note="保留")
        path = f"{TASKS}/{task['id']}"
        invalid = (
            {"title": "  "}, {"title": None}, {"title": "长" * 41}, {"priority": "urgent"},
            {"priority": None}, {"status": "completed"}, {"status": None}, {"note": "长" * 61},
            {"due": "2023-02-29"}, {"due": "2024-02-30"}, {"due": "2024-2-29"},
            {"due": "2024-02-29T00:00:00Z"}, {"due": 20240229},
            {"user_id": 2}, {"id": task["id"]}, {"updated_at": "2024-02-29T00:00:00Z"}, {"other": True},
        )
        for data in invalid:
            with self.subTest(data=data):
                for response in (
                    self.client.post(TASKS, headers=self.owner, json={"title": "候选", **data}),
                    self.client.patch(path, headers=self.owner, json=data),
                ):
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json(), {"detail": "请求参数无效"})
        for response in (
            self.client.post(TASKS, headers=self.owner, json={}),
            self.client.patch(path, headers=self.owner, json={}),
        ):
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.list_tasks(self.owner), [task])

    def test_all_routes_require_a_valid_bearer_token(self) -> None:
        for headers in ({}, {"Authorization": "Bearer invalid-token"}):
            for method, path, options in (
                ("GET", TASKS, {}), ("POST", TASKS, {"json": {"title": "阅读"}}),
                ("PATCH", f"{TASKS}/missing", {"json": {"status": "done"}}), ("DELETE", f"{TASKS}/missing", {}),
            ):
                with self.subTest(method=method, has_token=bool(headers)):
                    response = self.client.request(method, path, headers=headers, **options)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_two_users_cannot_read_update_or_delete_each_others_tasks(self) -> None:
        own = self.create_task(self.owner)
        other = self.create_task(self.other)
        for headers, forbidden in ((self.owner, other), (self.other, own)):
            for task_id in (forbidden["id"], "missing"):
                path = f"{TASKS}/{task_id}"
                for response in (
                    self.client.patch(path, headers=headers, json={"status": "done"}),
                    self.client.delete(path, headers=headers),
                ):
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"detail": "任务不存在"})
        self.assertEqual(self.list_tasks(self.owner), [own])
        self.assertEqual(self.list_tasks(self.other), [other])

    def test_tasks_survive_relogin_and_application_restart(self) -> None:
        owner = self.login(self.client, "owner")
        task = self.create_task(owner, due="2024-02-29", status="done")
        self.lifecycle.close()

        with self.running_app(self.engine) as client:
            response = client.get(TASKS, headers=self.login(client, "owner"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [task])
        self.engine.dispose()
        reopened = create_db_engine(self.url)
        self.addCleanup(reopened.dispose)
        with self.running_app(reopened) as client:
            response = client.get(TASKS, headers=self.login(client, "owner"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [task])
            self.assertEqual(client.get(TASKS, headers=self.login(client, "other")).json(), [])
