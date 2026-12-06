import asyncio
import sqlite3
import traceback
import unittest
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, StatementError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.main import DatabaseErrorMiddleware, create_app
from app.models import Habit, Plan, Task, User
from run_isolated import prepare_fixture
from scripts.migrate import main as migrate_cli


class DatabaseLogSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory(prefix="lifeos-sys002-"))
        path = Path(directory).resolve() / "test.sqlite"
        self.marker = "sys002-" + token_urlsafe(12)
        self.path = path
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path)
        self.sessions = sessionmaker(bind=self.engine)
        self.enterContext(patch.multiple("app.db.database", engine=self.engine, SessionLocal=self.sessions))
        self.client = self.enterContext(TestClient(create_app()))

    def assert_safe(self, output: str) -> None:
        secrets = (self.marker, self.password, self.password_hash, "$argon2", str(self.path), "SENSITIVE_SQL")
        self.assertFalse(any(value in output for value in secrets), "Sensitive test value was exposed")

    def assert_database_failure(self, response, logs, operation: str, exception_name: str) -> None:
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.text, "Internal Server Error")
        formatted = "\n".join(logs.output)
        self.assertIn(f"operation={operation}", formatted)
        self.assertIn(f"error_type={exception_name}", formatted)
        self.assertRegex(formatted, r"event_id=[0-9a-f]{32}")
        self.assertNotIn("Traceback", formatted)
        self.assert_safe(formatted + response.text)

    def test_sql_trace_hides_binding_and_debug_result_rows(self) -> None:
        self.assertTrue(self.engine.hide_parameters)
        self.assertFalse(self.engine.echo)
        with self.assertLogs("sqlalchemy.engine", level="DEBUG") as logs:
            with self.engine.connect() as connection:
                result = connection.execute(text("SELECT :value"), {"value": self.marker}).scalar_one()
                self.assertTrue(result == self.marker)
                with self.assertRaises(OperationalError) as failure:
                    connection.execute(text("SELECT :value FROM missing_table"), {"value": self.marker})
        output = "\n".join(logs.output)
        self.assertIn("SQL parameters hidden", output)
        self.assertIn("SELECT ?", output)
        self.assert_safe(output + str(failure.exception))

    def test_pool_reset_does_not_log_dbapi_message_or_traceback(self) -> None:
        def fail_reset(*_args) -> None:
            raise sqlite3.OperationalError(self.marker)

        event.listen(self.engine, "reset", fail_reset)
        try:
            with self.assertLogs("sqlalchemy.pool", level="DEBUG") as logs:
                with self.engine.connect():
                    pass
        finally:
            event.remove(self.engine, "reset", fail_reset)
        output = "\n".join(logs.output)
        self.assertIn("连接池故障（OperationalError）", output)
        self.assertNotIn("Traceback", output)
        self.assert_safe(output)

    def test_registration_failure_redacts_password_hash_and_exception_chain(self) -> None:
        def fail_insert(_conn, _cursor, sql, params, *_args) -> None:
            if sql.startswith("INSERT INTO users"):
                self.assertTrue(self.password_hash in params, "Register INSERT did not bind the test hash")
                try:
                    raise sqlite3.OperationalError(self.password + self.marker)
                except sqlite3.OperationalError as cause:
                    raise OperationalError(sql, params, cause) from cause

        with (
            patch("app.services.auth.hash_password", return_value=self.password_hash),
            self.assertLogs("app.main", level="ERROR") as logs,
        ):
            event.listen(self.engine, "before_cursor_execute", fail_insert)
            try:
                response = self.client.post("/api/auth/register", json={
                    "username": "log_test", "nickname": self.marker, "password": self.password,
                    "confirm_password": self.password,
                })
            finally:
                event.remove(self.engine, "before_cursor_execute", fail_insert)
        self.assert_database_failure(response, logs, "register", "OperationalError")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(User)), 0)

    def test_business_commit_failures_are_redacted_and_rolled_back(self) -> None:
        with self.sessions.begin() as db:
            user = User(username="db_log_owner", password_hash=self.password_hash)
            db.add(user)
            db.flush()
            headers = {"Authorization": "Bearer " + issue_access_token(db, user.id)}

        cases = (
            ("habits", "create_habit", Habit, {"name": self.marker, "createdAt": "2024-02-29"}, IntegrityError),
            ("plans", "create_plan", Plan, {"title": self.marker, "date": "2024-02-29"}, StatementError),
            ("tasks", "create_task", Task, {"title": self.marker}, DBAPIError),
        )
        for path, operation, model, payload, error_type in cases:
            with self.subTest(operation=operation):
                def fail_commit(db: Session) -> None:
                    self.assertEqual(db.scalar(select(func.count()).select_from(model)), 1)
                    cause = sqlite3.DatabaseError(self.marker)
                    args = ("SELECT 'SENSITIVE_SQL'", (self.marker,), cause)
                    raise (error_type(self.marker, *args) if error_type is StatementError else error_type(*args))

                event.listen(self.sessions, "before_commit", fail_commit)
                try:
                    with self.assertLogs("app.main", level="ERROR") as logs:
                        response = self.client.post("/api/" + path, json=payload, headers=headers)
                finally:
                    event.remove(self.sessions, "before_commit", fail_commit)
                self.assert_database_failure(response, logs, operation, error_type.__name__)
                with self.sessions() as db:
                    self.assertEqual(db.scalar(select(func.count()).select_from(model)), 0)

    def test_startup_does_not_forward_raw_database_exception_to_server(self) -> None:
        error = OperationalError("SENSITIVE_SQL", (self.marker,), sqlite3.OperationalError(self.marker))
        with (
            patch("app.main.check_db", side_effect=error),
            self.assertLogs("app.main", level="ERROR") as logs,
            self.assertRaisesRegex(RuntimeError, "^数据库启动检查失败$") as failure,
            TestClient(create_app()),
        ):
            self.fail("Database startup unexpectedly succeeded")
        self.assertTrue(failure.exception.__suppress_context__)
        self.assert_safe("\n".join(logs.output))

    def test_late_dbapi_failure_neither_restarts_response_nor_leaks_exception_chain(self) -> None:
        sent = []

        async def send(message) -> None:
            sent.append(message)

        async def receive():
            return {"type": "http.request"}

        async def late_failure(_scope, _receive, send_response) -> None:
            await send_response({"type": "http.response.start", "status": 200, "headers": []})
            raise sqlite3.OperationalError(self.marker)

        with (
            self.assertLogs("app.main", level="ERROR") as logs,
            self.assertRaisesRegex(RuntimeError, "^响应开始后发生数据库错误$") as failure,
        ):
            asyncio.run(DatabaseErrorMiddleware(late_failure)({"type": "http"}, receive, send))
        self.assertEqual([(message["type"], message["status"]) for message in sent], [("http.response.start", 200)])
        self.assert_safe("\n".join(logs.output) + "".join(traceback.format_exception(failure.exception)))

    def test_migrate_check_logs_safe_error_type_without_dbapi_message(self) -> None:
        with (
            patch("scripts.migrate.require_current_schema", side_effect=sqlite3.OperationalError(self.marker)),
            self.assertLogs("scripts.migrate", level="ERROR") as logs,
        ):
            self.assertEqual(migrate_cli(["--database", str(self.path), "--check"]), 1)
        output = "\n".join(logs.output)
        self.assertIn("OperationalError", output)
        self.assert_safe(output)
