import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from tests.access_tokens import issue_access_token
from app.db import migrations
from app.db.database import create_db_engine
from app.main import create_app
from app.models import AuditEvent, CreateIdempotency, Habit, Plan, Task, User
from app.schemas.task import TaskResponse
from app.services.create_idempotency import REPLAY_WINDOW_US
from scripts.prune_idempotency import main as prune_cli

DAY = "2024-02-29"
TASKS = "/api/tasks"
NOW = 1_800_000_000_123_456
CLOCK = "app.services.create_idempotency._now_us"


class CreateIdempotencyApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-create-idempotency-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        with patch.object(migrations, "CURRENT_VERSION", 5):
            self.assertEqual(migrations.migrate(self.engine), 5)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash="unused-for-bearer") for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner, self.other = (f"Bearer {issue_access_token(db, user.id)}" for user in users)
        self.assertEqual(migrations.migrate(self.engine), migrations.CURRENT_VERSION)
        self.enterContext(patch.multiple("app.db.database", engine=self.engine, SessionLocal=sessionmaker(bind=self.engine)))
        self.client = self.enterContext(TestClient(create_app()))
        self.key = str(uuid4())

    def post(self, path=TASKS, payload=None, *, key=None, auth=None, client=None):
        return (client or self.client).post(
            path, headers={"Authorization": auth or self.owner, "Idempotency-Key": self.key if key is None else key},
            json={"title": "read"} if payload is None else payload,
        )

    def count(self, model) -> int:
        with Session(self.engine) as db:
            return db.scalar(select(func.count()).select_from(model))

    def test_three_routes_replay_exact_original_dto_and_normalize_equivalent_payloads(self) -> None:
        self.enterContext(patch("app.services.habit_rules.utc_now", return_value=datetime(2024, 2, 29, tzinfo=UTC)))
        cases = (
            ("/api/habits", Habit, {"name": " 早读 ", "note": "", "createdAt": DAY},
             {"createdAt": DAY, "name": "早读", "note": None, "ignored": 1},
             {"createdAt": DAY, "name": "早读"}),
            ("/api/plans", Plan, {"title": " 运动 ", "date": DAY},
             {"date": DAY, "title": "运动", "time": None},
             {"title": "运动", "date": DAY, "done": False, "revision": 1}),
            (TASKS, Task, {"title": " 学习 ", "note": " "},
             {"note": None, "due": None, "status": "todo", "priority": "medium", "title": "学习"},
             {"title": "学习", "due": None, "note": None, "status": "todo", "priority": "medium"}),
        )
        for path, model, first_body, retry_body, expected in cases:
            with self.subTest(path=path):
                first = self.post(path, first_body)
                replay = self.post(path, retry_body)
                self.assertEqual((first.status_code, replay.status_code), (201, 201))
                self.assertEqual(first.headers["idempotency-status"], "created")
                self.assertEqual(replay.headers["idempotency-status"], "replayed")
                self.assertEqual(replay.headers["cache-control"], "no-store")
                self.assertEqual(first.content, replay.content)
                dto = first.json()
                self.assertTrue(dto.pop("id"))
                if model is Task:
                    self.assertEqual(dto.pop("created_at"), dto.pop("updated_at"))
                self.assertEqual(dto, expected)
                self.assertEqual(self.count(model), 1)
        self.assertEqual(self.count(CreateIdempotency), 3)

    def test_same_key_different_content_conflicts_without_mutation(self) -> None:
        cases = (
            ("/api/habits", {"name": "read", "createdAt": DAY}, {"createdAt": "2024-03-01"}),
            ("/api/plans", {"title": "read", "date": DAY}, {"time": "08:00"}),
            (TASKS, {"title": "read"}, {"status": "doing"}),
        )
        for path, body, change in cases:
            with self.subTest(path=path):
                first = self.post(path, body)
                self.assertEqual(first.status_code, 201)
                conflict = self.post(path, {**body, **change})
                self.assertEqual(conflict.status_code, 409)
                self.assertIsInstance(conflict.json()["detail"], str)
                self.assertEqual(self.post(path, body).content, first.content)
        self.assertEqual([self.count(m) for m in (Habit, Plan, Task, CreateIdempotency)], [1, 1, 1, 3])

    def test_users_operations_and_keyless_calls_are_independent(self) -> None:
        for path, payload in (
            ("/api/habits", {"name": "read", "createdAt": DAY}),
            ("/api/plans", {"title": "read", "date": DAY}),
            (TASKS, {"title": "read"}),
        ):
            with self.subTest(path=path):
                legacy = [self.client.post(path, json=payload, headers={"Authorization": self.owner}) for _ in range(2)]
                first, other, distinct = self.post(path, payload), self.post(path, payload, auth=self.other), self.post(
                    path, payload, key=str(uuid4()),
                )
                self.assertEqual([res.status_code for res in (*legacy, first, other, distinct)], [201] * 5)
                self.assertEqual(len({r.json()["id"] for r in (*legacy, first, other, distinct)}), 5)
                self.assertTrue(all("idempotency-status" not in r.headers for r in legacy))
                self.assertEqual(self.post(path, payload, auth=self.other).content, other.content)
        self.assertEqual(self.count(CreateIdempotency), 9)

    def test_invalid_headers_auth_and_body_do_not_reserve_a_key(self) -> None:
        for fields in ([""], ["not-a-key"], [self.key, self.key], [f"{self.key},{self.key}"]):
            response = self.client.post(TASKS, json={"title": "read"}, headers=[
                ("Authorization", self.owner), *(("Idempotency-Key", v) for v in fields),
            ])
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.post(TASKS, {}).status_code, 422)
        self.assertEqual(self.client.post(TASKS, json={"title": "read"}, headers={
            "Idempotency-Key": self.key,
        }).status_code, 401)
        self.assertEqual(self.count(CreateIdempotency), 0)
        self.assertEqual(self.count(Task), 0)
        self.assertEqual(self.post().status_code, 201)

    def test_replay_after_update_and_delete_keeps_original_response(self) -> None:
        first = self.post()
        path = f"{TASKS}/{first.json()['id']}"
        headers = {"Authorization": self.owner}
        self.assertEqual(self.client.patch(path, json={"status": "done"}, headers=headers).status_code, 200)
        self.assertEqual(self.post().content, first.content)
        self.assertEqual(self.client.delete(path, headers=headers).status_code, 204)
        self.assertEqual(self.post().content, first.content)
        self.assertEqual(self.client.get(TASKS, headers=headers).json(), [])
        # Replaying the create receipt must neither purge nor restore the v11 tombstone.
        self.assertEqual(self.count(Task), 1)
        with Session(self.engine) as db:
            task = db.get(Task, first.json()["id"])
            self.assertIsNotNone(task.deleted_at)
            self.assertEqual(task.outcome, "completed")
            self.assertEqual(db.scalars(select(AuditEvent.event_type).where(AuditEvent.subject_key == task.id)
                                        .order_by(AuditEvent.recorded_at)).all(),
                             ["entity.create", "task.complete", "task.soft-delete"])

    def test_connection_interrupted_after_commit_then_same_key_recovers(self) -> None:
        application = create_app()
        dropped = Event()

        async def lose_response(scope, receive, send):
            async def checked_send(message):
                if scope["type"] == "http" and message["type"] == "http.response.start" and message["status"] == 201:
                    dropped.set()
                    raise ConnectionAbortedError("test: response discarded after commit")
                await send(message)
            await application(scope, receive, checked_send)

        with TestClient(lose_response) as disconnected, self.assertRaises(ConnectionAbortedError):
            self.post(client=disconnected)
        self.assertTrue(dropped.is_set())
        with Session(self.engine) as db:
            saved = db.scalar(select(CreateIdempotency)).response_json
        retry = self.post()
        self.assertEqual((retry.status_code, retry.headers["idempotency-status"]), (201, "replayed"))
        self.assertEqual(retry.content.decode(), saved)
        self.assertEqual(self.count(Task), 1)

    def _parallel_requests(self, second_body):
        first_locked, second_waiting = Event(), Event()
        entered = []
        mutex = Lock()

        def before(connection, *_):
            statement = _[1]
            if statement == "BEGIN IMMEDIATE":
                with mutex:
                    entered.append(connection)
                    if len(entered) == 2:
                        second_waiting.set()

        def after(connection, *_):
            if _[1] == "BEGIN IMMEDIATE" and connection is entered[0]:
                first_locked.set()
                if not second_waiting.wait(3):
                    raise AssertionError("第二个连接没有进入写锁竞争")

        event.listen(self.engine, "before_cursor_execute", before)
        event.listen(self.engine, "after_cursor_execute", after)
        try:
            with ThreadPoolExecutor(max_workers=2) as workers:
                first = workers.submit(self.post)
                self.assertTrue(first_locked.wait(3))
                second = workers.submit(self.post, TASKS, second_body)
                results = first.result(timeout=8), second.result(timeout=8)
        finally:
            event.remove(self.engine, "before_cursor_execute", before)
            event.remove(self.engine, "after_cursor_execute", after)
        self.assertEqual(len(entered), 2)
        self.assertIsNot(entered[0], entered[1])
        self.assertEqual(self.count(Task), 1)
        self.assertEqual(self.count(CreateIdempotency), 1)
        return results

    def test_concurrent_same_payload_creates_one_row(self) -> None:
        first, retry = self._parallel_requests({"title": "read"})
        self.assertEqual((first.status_code, retry.status_code), (201, 201))
        self.assertEqual(retry.headers["idempotency-status"], "replayed")
        self.assertEqual(first.content, retry.content)

    def test_concurrent_different_payload_conflicts(self) -> None:
        first, retry = self._parallel_requests({"title": "write"})
        self.assertEqual((first.status_code, retry.status_code), (201, 409))

    def test_storage_failures_roll_back_resource_and_key(self) -> None:
        def fail_after_insert(session, *_):
            if any(isinstance(row, CreateIdempotency) for row in session.new):
                raise SQLAlchemyError("injected after key INSERT")

        def fail_commit(_):
            raise SQLAlchemyError("injected before database commit")

        for target, event_name, listener in (
            (Session, "after_flush", fail_after_insert),
            (self.engine, "commit", fail_commit),
        ):
            event.listen(target, event_name, listener)
            try:
                with self.assertLogs("app.services.create_idempotency", level="ERROR"):
                    self.assertEqual(self.post().status_code, 500)
            finally:
                event.remove(target, event_name, listener)
            self.assertEqual(self.count(Task), 0)
            self.assertEqual(self.count(CreateIdempotency), 0)
        with (
            patch.object(TaskResponse, "model_dump_json", side_effect=ValueError("injected after task INSERT")),
            self.assertLogs("app.services.create_idempotency", level="ERROR"),
        ):
            self.assertEqual(self.post().status_code, 500)
        self.assertEqual(self.count(Task), 0)
        self.assertEqual(self.count(CreateIdempotency), 0)
        self.assertEqual(self.post().status_code, 201)

    def test_busy_writer_returns_retryable_status_without_reserving_key(self) -> None:
        def short_timeout(connection, *_):
            connection.execute("PRAGMA busy_timeout=25").close()

        event.listen(self.engine, "checkout", short_timeout)
        try:
            with self.engine.begin() as locker:
                locker.exec_driver_sql("BEGIN IMMEDIATE")
                rejected = self.post()
                self.assertEqual(rejected.status_code, 503)
                self.assertEqual(rejected.headers["retry-after"], "1")
        finally:
            event.remove(self.engine, "checkout", short_timeout)
        self.assertEqual(self.count(CreateIdempotency), 0)
        self.assertEqual(self.post().status_code, 201)

    def test_expiry_from_first_registration_and_cleanup_retains_tombstones(self) -> None:
        cutoff = NOW + REPLAY_WINDOW_US
        later_key = str(uuid4())
        with patch(CLOCK, return_value=NOW):
            self.assertEqual(self.post().status_code, 201)
        with patch(CLOCK, return_value=NOW + 10):
            self.assertEqual(self.post(key=later_key).status_code, 201)
        with patch(CLOCK, return_value=cutoff - 1):
            self.assertEqual(self.post().headers["idempotency-status"], "replayed")
        with patch(CLOCK, return_value=cutoff):
            self.assertEqual(self.post().status_code, 410)
            self.assertEqual(self.post(payload={"title": "different"}).status_code, 410)
            self.assertEqual(prune_cli(["--database", str(self.path), "--batch-size", "1"]), 0)
            self.assertEqual(prune_cli(["--database", str(self.path), "--batch-size", "1"]), 0)
            self.assertEqual(self.post().status_code, 410)
            self.assertEqual(self.post(key=later_key).headers["idempotency-status"], "replayed")
        with Session(self.engine) as db:
            rows = {row.key: row for row in db.scalars(select(CreateIdempotency))}
            self.assertEqual(rows[self.key].expires_at, cutoff)
            self.assertIsNone(rows[self.key].response_json)
            self.assertIsNone(rows[self.key].request_sha256)
            self.assertIsNotNone(rows[later_key].request_sha256)
        with patch(CLOCK, return_value=NOW):
            self.assertEqual(self.post().status_code, 410)
        self.assertEqual(self.count(Task), 2)
