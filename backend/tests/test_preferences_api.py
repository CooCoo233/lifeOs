import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.db.migrations import migrate
from app.main import create_app
from app.models import User, UserPreference

PREFERENCES = "/api/me/preferences"
DEFAULT = {"week_start": 1, "updated_at": None}


class PreferencesApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-preferences-api-")
        self.addCleanup(work.cleanup)
        self.url = f"sqlite:///{Path(work.name, 'test.db').as_posix()}"
        self.engine = create_db_engine(self.url)
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash) for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner_id, other_id = (user.id for user in users)
            self.owner = self.bearer(issue_access_token(db, self.owner_id))
            self.other = self.bearer(issue_access_token(db, other_id))
        self.lifecycle = ExitStack()
        self.addCleanup(self.lifecycle.close)
        self.client = self.lifecycle.enter_context(self.running_app(self.engine))

    @staticmethod
    @contextmanager
    def running_app(engine: Engine) -> Iterator[TestClient]:
        with patch.multiple("app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine)):
            with TestClient(create_app()) as client:
                yield client

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def preference_count(self) -> int:
        with Session(self.engine) as db:
            return db.execute(select(func.count()).select_from(UserPreference)).scalar_one()

    def test_get_defaults_to_monday_without_creating_a_row(self) -> None:
        for _ in range(2):
            response = self.client.get(PREFERENCES, headers=self.owner)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.json(), DEFAULT)
        self.assertEqual(self.preference_count(), 0)

    def test_patch_inserts_sunday_then_updates_to_monday_with_utc_time(self) -> None:
        with patch("app.services.preferences.datetime") as clock:
            for value in (0, 1):
                clock.now.return_value = datetime(2026, 11, 12, 4, value, tzinfo=UTC)
                response = self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": value})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                expected = {"week_start": value, "updated_at": f"2026-11-12T04:0{value}:00Z"}
                self.assertEqual(response.json(), expected)
                self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), expected)
                self.assertEqual(self.preference_count(), 1)

    def test_requires_valid_bearer_for_both_routes(self) -> None:
        for headers in ({}, self.bearer("invalid")):
            for response in (
                self.client.get(PREFERENCES, headers=headers),
                self.client.patch(PREFERENCES, headers=headers, json={"week_start": 0}),
            ):
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.assertEqual(self.preference_count(), 0)

    def test_rejects_invalid_types_missing_fields_and_client_owned_fields(self) -> None:
        self.assertEqual(self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 1}).status_code, 200)
        before = self.client.get(PREFERENCES, headers=self.owner).json()
        for payload in (
            {}, [], {"weekStartsOn": 0}, {"week_start": 0, "user_id": self.owner_id},
            {"week_start": 0, "updated_at": "2026-11-12T04:00:00Z"},
            *({"week_start": value} for value in (-1, 2, "0", True, False, None, 0.0, 1.0)),
        ):
            with self.subTest(payload=payload):
                response = self.client.patch(PREFERENCES, headers=self.owner, json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "请求参数无效"})
        self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), before)
        self.assertEqual(self.preference_count(), 1)

    def test_accounts_are_isolated_and_restricted_delete_keeps_their_preferences(self) -> None:
        owner = self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 0})
        self.assertEqual(owner.status_code, 200)
        self.assertEqual(self.client.get(PREFERENCES, headers=self.other).json(), DEFAULT)
        other = self.client.patch(PREFERENCES, headers=self.other, json={"week_start": 1})
        self.assertEqual(other.status_code, 200)
        self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), owner.json())
        self.assertEqual(self.preference_count(), 2)
        with self.assertRaises(IntegrityError), Session(self.engine) as db, db.begin():
            db.execute(delete(User).where(User.id == self.owner_id))
        self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), owner.json())
        self.assertEqual(self.client.get(PREFERENCES, headers=self.other).json(), other.json())
        self.assertEqual(self.preference_count(), 2)

    def test_recreated_app_can_read_preference_after_login(self) -> None:
        saved = self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 0})
        self.assertEqual(saved.status_code, 200)
        self.lifecycle.close()
        self.engine.dispose()
        reopened = create_db_engine(self.url)
        self.addCleanup(reopened.dispose)
        with self.running_app(reopened) as client:
            login = client.post("/api/auth/login", json={"username": "owner", "password": self.password})
            self.assertEqual(login.status_code, 200)
            loaded = client.get(PREFERENCES, headers=self.bearer(login.json()["access_token"]))
            self.assertEqual(loaded.status_code, 200)
            self.assertEqual(loaded.json(), saved.json())

    def test_concurrent_updates_leave_last_successful_commit(self) -> None:
        first_committing = Event()
        second_attempting_write = Event()

        @event.listens_for(self.engine, "commit")
        def hold_first_commit(_connection) -> None:
            if not first_committing.is_set():
                first_committing.set()
                if not second_attempting_write.wait(timeout=5):
                    raise AssertionError("第二个请求未到达写事务")

        @event.listens_for(self.engine, "before_cursor_execute")
        def observe_second_writer(_connection, _cursor, statement, _parameters, _context, _many) -> None:
            if statement == "BEGIN IMMEDIATE" and first_committing.is_set():
                second_attempting_write.set()

        def save(week_start: int):
            return self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": week_start})

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(save, 0)
            self.assertTrue(first_committing.wait(timeout=5))
            second = pool.submit(save, 1)
            first_result, second_result = first.result(timeout=10), second.result(timeout=10)

        self.assertEqual((first_result.status_code, second_result.status_code), (200, 200))
        self.assertEqual(first_result.json()["week_start"], 0)
        self.assertEqual(second_result.json()["week_start"], 1)
        self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), second_result.json())
        self.assertEqual(self.preference_count(), 1)

    def test_failed_insert_and_update_leave_original_state(self) -> None:
        def fail_commit(_connection) -> None:
            raise SQLAlchemyError("测试提交失败")

        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.assertEqual(
                        self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 1}).status_code, 200,
                    )
                before = self.client.get(PREFERENCES, headers=self.owner).json()
                event.listen(self.engine, "commit", fail_commit)
                try:
                    with self.assertLogs("app.routers.preferences", level="ERROR"):
                        failed = self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 0})
                finally:
                    event.remove(self.engine, "commit", fail_commit)
                self.assertEqual(failed.status_code, 500)
                self.assertEqual(failed.json(), {"detail": "无法处理用户偏好"})
                self.assertEqual(self.client.get(PREFERENCES, headers=self.owner).json(), before)
                self.assertEqual(self.preference_count(), int(existing))

    def test_sqlite_write_lock_timeout_returns_retryable_error(self) -> None:
        @event.listens_for(self.engine, "checkout")
        def short_wait(connection, _record, _proxy) -> None:
            connection.execute("PRAGMA busy_timeout=50").close()

        with self.engine.connect() as lock:
            lock.exec_driver_sql("BEGIN IMMEDIATE")
            response = self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 0})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "用户偏好暂不可用，请稍后重试"})
            lock.rollback()
        self.assertEqual(self.preference_count(), 0)
        self.assertEqual(self.client.patch(PREFERENCES, headers=self.owner, json={"week_start": 0}).status_code, 200)
