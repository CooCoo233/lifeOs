import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from app.db.database import Base, create_db_engine
from app.db import migrations
from app.db.migrations import CURRENT_VERSION, MigrationError, migrate, require_current_schema
from app.main import app
from app.models import Habit, HabitCheckin, Plan, User
from scripts.migrate import main as migration_cli

BASE_TABLES = {"users", "habits", "habit_checkins", "plans"}
V2_TABLES = BASE_TABLES | {"tasks"}
V3_TABLES = V2_TABLES | {"auth_sessions", "auth_refresh_uses"}
V4_TABLES = V3_TABLES | {"history_snapshots"}
CURRENT_TABLES = V4_TABLES | {"user_preferences"}


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-migration-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)

    def schema(self) -> tuple[int, set[str]]:
        with self.engine.connect() as connection:
            return connection.exec_driver_sql("PRAGMA user_version").scalar_one(), set(inspect(connection).get_table_names())

    def legacy_database(self, *, nickname: bool) -> None:
        with self.engine.begin() as connection:
            if nickname:
                User.__table__.create(connection)
                connection.exec_driver_sql(
                    "INSERT INTO users (id, username, nickname, password_hash) "
                    "VALUES (7, 'owner', '原昵称', 'owner-hash'), (21, 'other', NULL, 'other-hash')",
                )
            else:
                connection.exec_driver_sql(
                    "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(50) NOT NULL UNIQUE, "
                    "password_hash VARCHAR(255) NOT NULL, created_at DATETIME, updated_at DATETIME)"
                )
                connection.exec_driver_sql(
                    "INSERT INTO users (id, username, password_hash) "
                    "VALUES (7, 'owner', 'owner-hash'), (21, 'other', 'other-hash')",
                )
            Base.metadata.create_all(connection, tables=[Habit.__table__, HabitCheckin.__table__, Plan.__table__])
            connection.exec_driver_sql(
                "INSERT INTO habits (id, user_id, name, created_on) VALUES ('h7', 7, '阅读', '2024-02-28')"
            )
            connection.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h7', '2024-02-29')")
            connection.exec_driver_sql(
                "INSERT INTO plans (id, user_id, plan_date, title, time, done) "
                "VALUES ('p21', 21, '2024-03-01', '跑步', '08:00', 1)"
            )

    def business_rows(self, *, nickname: bool) -> list[list[tuple]]:
        user_columns = "id, username, password_hash, created_at, updated_at" + (", nickname" if nickname else "")
        with self.engine.connect() as connection:
            return [
                [tuple(row) for row in connection.exec_driver_sql(query)]
                for query in (
                    f"SELECT {user_columns} FROM users ORDER BY id",
                    "SELECT * FROM habits", "SELECT * FROM habit_checkins", "SELECT * FROM plans",
                )
            ]

    def test_new_database_and_repeated_upgrade(self) -> None:
        self.assertEqual(self.schema(), (0, set()))
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)
        self.assertEqual(self.schema(), (5, CURRENT_TABLES))
        require_current_schema(self.engine)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM user_preferences").scalar_one(), 0)
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)
        self.assertEqual(self.schema(), (5, CURRENT_TABLES))

    def test_existing_four_tables_keep_all_original_rows(self) -> None:
        self.legacy_database(nickname=True)
        before = self.business_rows(nickname=True)
        self.assertEqual(self.schema(), (0, BASE_TABLES))
        migrate(self.engine)
        self.assertEqual(self.schema(), (5, CURRENT_TABLES))
        self.assertEqual(self.business_rows(nickname=True), before)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h7', '2024-02-29')")
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO habit_checkins VALUES ('absent', '2024-02-29')")

    def test_legacy_database_adds_nullable_nickname_without_rewriting_data(self) -> None:
        self.legacy_database(nickname=False)
        before = self.business_rows(nickname=False)
        migrate(self.engine)
        self.assertEqual(self.business_rows(nickname=False), before)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT nickname FROM users ORDER BY id").scalars().all(), [None, None])

    def test_startup_refuses_unversioned_database_without_writing(self) -> None:
        self.legacy_database(nickname=False)
        before = self.path.read_bytes()
        with patch("app.db.database.engine", self.engine), self.assertRaisesRegex(MigrationError, "scripts.migrate"):
            with TestClient(app):
                self.fail("未迁移数据库不应启动")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.schema(), (0, BASE_TABLES))

    def test_startup_does_not_create_tasks_before_explicit_v2_upgrade(self) -> None:
        self.legacy_database(nickname=True)
        with patch.object(migrations, "CURRENT_VERSION", 1):
            self.assertEqual(migrate(self.engine), 1)
        before = self.path.read_bytes()
        with patch("app.db.database.engine", self.engine), self.assertRaisesRegex(MigrationError, "版本为 1"):
            with TestClient(app):
                self.fail("版本 1 的数据库不应被启动流程改写")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.schema(), (1, BASE_TABLES))
        with patch.object(migrations, "CURRENT_VERSION", 2):
            self.assertEqual(migrate(self.engine), 2)
        self.assertEqual(self.schema(), (2, V2_TABLES))
        before = self.path.read_bytes()
        with patch("app.db.database.engine", self.engine), self.assertRaisesRegex(MigrationError, "版本为 2"):
            with TestClient(app):
                self.fail("版本 2 的数据库不应被启动流程改写")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(migrate(self.engine), 5)
        with patch("app.db.database.engine", self.engine), TestClient(app) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
        self.assertEqual(self.schema(), (5, CURRENT_TABLES))

    def test_v3_preserves_all_v2_rows_and_rolls_back_partial_ddl(self) -> None:
        self.legacy_database(nickname=True)
        with patch.object(migrations, "CURRENT_VERSION", 2):
            migrate(self.engine)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO tasks (id, user_id, title, created_at, updated_at) "
                "VALUES ('v2-task', 21, '保留任务', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
            tasks = connection.exec_driver_sql("SELECT * FROM tasks").all()
        business = self.business_rows(nickname=True)
        apply_v3 = migrations._MIGRATIONS[3]

        def fail_after_ddl(connection: Connection) -> None:
            apply_v3(connection)
            raise MigrationError("v3 测试中断")

        with patch.dict("app.db.migrations._MIGRATIONS", {3: fail_after_ddl}):
            with self.assertRaisesRegex(MigrationError, "v3 测试中断"):
                migrate(self.engine)
        self.assertEqual(self.schema(), (2, V2_TABLES))
        backup = self.path.with_name("before-v3.sqlite")
        with patch.object(migrations, "CURRENT_VERSION", 3):
            self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(backup)]), 0)
        snapshot = create_db_engine(f"sqlite:///{backup.as_posix()}")
        self.addCleanup(snapshot.dispose)
        with snapshot.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 2)
            self.assertEqual(set(inspect(connection).get_table_names()), V2_TABLES)
            self.assertEqual(connection.exec_driver_sql("SELECT * FROM tasks").all(), tasks)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
        with patch.object(migrations, "CURRENT_VERSION", 3):
            self.assertEqual(migrate(self.engine), 3)
        self.assertEqual(self.schema(), (3, V3_TABLES))
        self.assertEqual(self.business_rows(nickname=True), business)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT * FROM tasks").all(), tasks)
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def populated_v3_database(self) -> None:
        self.legacy_database(nickname=True)
        with patch.object(migrations, "CURRENT_VERSION", 3):
            self.assertEqual(migrate(self.engine), 3)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO tasks (id, user_id, title, due, created_at, updated_at) "
                "VALUES ('t21', 21, '原任务', '2024-03-01', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
            connection.exec_driver_sql(
                "INSERT INTO auth_sessions VALUES ('s7', 7, 'current-digest', 0, 1, 3, 4, 10, NULL)"
            )
            connection.exec_driver_sql(
                "INSERT INTO auth_refresh_uses VALUES ('previous-digest', 's7', 1, 3, 10, 'current-digest')"
            )

    def schema_and_rows(self, tables: set[str]) -> tuple[list, dict]:
        with self.engine.connect() as connection:
            ddl = [
                row for row in connection.exec_driver_sql(
                    "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type, name"
                ) if row.tbl_name in tables
            ]
            rows = {
                table: connection.exec_driver_sql(f"SELECT * FROM {table} ORDER BY 1, 2").all()
                for table in tables
            }
            return ddl, rows

    def test_v4_preserves_all_seven_v3_tables_and_rows(self) -> None:
        self.populated_v3_database()
        before = self.schema_and_rows(V3_TABLES)
        self.assertTrue(all(before[1].values()))
        with patch.object(migrations, "CURRENT_VERSION", 4):
            self.assertEqual(migrate(self.engine), 4)
            self.assertEqual(migrate(self.engine), 4)
        self.assertEqual(self.schema(), (4, V4_TABLES))
        self.assertEqual(self.schema_and_rows(V3_TABLES), before)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM history_snapshots").scalar_one(), 0)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def test_v4_rolls_back_ddl_and_rows_when_migration_fails(self) -> None:
        self.populated_v3_database()
        before = self.schema_and_rows(V3_TABLES)
        apply_v4 = migrations._MIGRATIONS[4]

        def fail_after_ddl(connection: Connection) -> None:
            apply_v4(connection)
            connection.exec_driver_sql("UPDATE users SET nickname = '不得提交'")
            raise MigrationError("v4 测试中断")

        with patch.dict(migrations._MIGRATIONS, {4: fail_after_ddl}):
            with self.assertRaisesRegex(MigrationError, "v4 测试中断"):
                migrate(self.engine)
        self.assertEqual(self.schema(), (3, V3_TABLES))
        self.assertEqual(self.schema_and_rows(V3_TABLES), before)
        with patch.object(migrations, "CURRENT_VERSION", 4):
            self.assertEqual(migrate(self.engine), 4)

    def test_v4_startup_refuses_v3_without_writing(self) -> None:
        self.populated_v3_database()
        before = self.path.read_bytes()
        with (
            patch.object(migrations, "CURRENT_VERSION", 4),
            patch("app.db.database.engine", self.engine),
            self.assertRaisesRegex(MigrationError, "应用需要 4"),
        ):
            with TestClient(app):
                self.fail("未升级的 v3 数据库不应启动")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.schema(), (3, V3_TABLES))

    def populated_v4_database(self) -> None:
        self.populated_v3_database()
        with patch.object(migrations, "CURRENT_VERSION", 4):
            self.assertEqual(migrate(self.engine), 4)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO history_snapshots VALUES ('saved', 7, '2024-02-29', 1, ?, '2024-03-01 00:00:00')",
                ('{"record":{"date":"2024-02-29","habits":[{"name":"冻结阅读","completed":true}]},'
                 '"summary":{"overall":{"done":1,"total":1,"rate":100}}}',),
            )

    def assert_preferences_empty_and_database_valid(self) -> None:
        self.assertEqual(self.schema(), (5, CURRENT_TABLES))
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM user_preferences").scalar_one(), 0)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def test_v5_preserves_all_eight_v4_tables_and_rows_including_snapshots(self) -> None:
        self.populated_v4_database()
        before = self.schema_and_rows(V4_TABLES)
        self.assertTrue(all(before[1].values()))
        self.assertEqual(migrate(self.engine), 5)
        self.assert_preferences_empty_and_database_valid()
        self.assertEqual(self.schema_and_rows(V4_TABLES), before)
        self.assertEqual(migrate(self.engine), 5)
        self.assertEqual(self.schema_and_rows(V4_TABLES), before)
        self.assert_preferences_empty_and_database_valid()

    def test_v3_to_v5_runs_history_before_preferences(self) -> None:
        self.populated_v3_database()
        before = self.schema_and_rows(V3_TABLES)
        apply_v5 = migrations._MIGRATIONS[5]

        def verify_v4_before_v5(connection: Connection) -> None:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 4)
            self.assertEqual(set(inspect(connection).get_table_names()), V4_TABLES)
            apply_v5(connection)

        with patch.dict(migrations._MIGRATIONS, {5: verify_v4_before_v5}):
            self.assertEqual(migrate(self.engine), 5)
        self.assert_preferences_empty_and_database_valid()
        self.assertEqual(self.schema_and_rows(V3_TABLES), before)

    def test_v5_failure_rolls_back_whole_v3_to_v5_chain(self) -> None:
        self.populated_v3_database()
        before = self.schema_and_rows(V3_TABLES)
        apply_v5 = migrations._MIGRATIONS[5]

        def fail_after_ddl(connection: Connection) -> None:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 4)
            apply_v5(connection)
            connection.exec_driver_sql("UPDATE users SET nickname = '不得提交'")
            raise MigrationError("v5 测试中断")

        with patch.dict(migrations._MIGRATIONS, {5: fail_after_ddl}):
            with self.assertRaisesRegex(MigrationError, "v5 测试中断"):
                migrate(self.engine)
        self.assertEqual(self.schema(), (3, V3_TABLES))
        self.assertEqual(self.schema_and_rows(V3_TABLES), before)
        self.assertEqual(migrate(self.engine), 5)

    def test_v5_refuses_v4_startup_and_rolls_back_failed_upgrade(self) -> None:
        self.populated_v4_database()
        before = self.path.read_bytes()
        with patch("app.db.database.engine", self.engine), self.assertRaisesRegex(MigrationError, "应用需要 5"):
            with TestClient(app):
                self.fail("未升级的 v4 数据库不应启动")
        self.assertEqual(self.path.read_bytes(), before)

        def invalid_v5(connection: Connection) -> None:
            connection.exec_driver_sql(
                "CREATE TABLE user_preferences (user_id INTEGER NOT NULL PRIMARY KEY "
                "REFERENCES users (id) ON DELETE CASCADE, week_start INTEGER NOT NULL, updated_at DATETIME NOT NULL)"
            )

        with patch.dict(migrations._MIGRATIONS, {5: invalid_v5}):
            with self.assertRaisesRegex(MigrationError, "周起始日范围约束"):
                migrate(self.engine)
        self.assertEqual(self.schema(), (4, V4_TABLES))
        self.assertEqual(self.path.read_bytes(), before)

    def test_preferences_database_constraints(self) -> None:
        self.populated_v3_database()
        migrate(self.engine)
        insert = "INSERT INTO user_preferences VALUES (?, ?, ?)"
        with self.engine.begin() as connection:
            connection.exec_driver_sql(insert, (7, 0, "2024-03-01 00:00:00"))
        for values in (
            (7, 1, "2024-03-01 00:00:00"), (999, 1, "2024-03-01 00:00:00"),
            (21, -1, "2024-03-01 00:00:00"), (21, 2, "2024-03-01 00:00:00"),
            (21, None, "2024-03-01 00:00:00"), (21, 1, None),
        ):
            with self.subTest(values=values), self.assertRaises(IntegrityError), self.engine.begin() as connection:
                connection.exec_driver_sql(insert, values)

    def test_snapshot_constraint_and_account_delete(self) -> None:
        migrate(self.engine)
        insert = (
            "INSERT INTO history_snapshots VALUES (?, ?, '2024-02-29', 1, '{}', CURRENT_TIMESTAMP)"
        )
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO users (id, username, password_hash) VALUES (7, 'owner', 'hash'), (21, 'other', 'hash')"
            )
            connection.exec_driver_sql(insert, ("first", 7))
            connection.exec_driver_sql(insert, ("other", 21))
        for values in (("duplicate", 7), ("unknown-owner", 99)):
            with self.subTest(values=values), self.assertRaises(IntegrityError), self.engine.begin() as connection:
                connection.exec_driver_sql(insert, values)
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM users WHERE id = 7")
            self.assertEqual(connection.exec_driver_sql("SELECT id FROM history_snapshots").scalars().all(), ["other"])

    def test_unknown_and_partial_schemas_are_refused(self) -> None:
        with self.engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE plans (id TEXT PRIMARY KEY)")
        with self.assertRaisesRegex(MigrationError, "版本 0"):
            migrate(self.engine)
        self.assertEqual(self.schema(), (0, {"plans"}))
        with self.engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA user_version = 99")
        with self.assertRaisesRegex(MigrationError, "不支持数据库版本 99"):
            migrate(self.engine)
        self.assertEqual(self.schema(), (99, {"plans"}))

    def test_failure_rolls_back_schema_version_and_rows(self) -> None:
        self.legacy_database(nickname=False)
        before = self.business_rows(nickname=False)
        apply_v2 = migrations._MIGRATIONS[2]

        def fail_after_writes(connection: Connection) -> None:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 1)
            apply_v2(connection)
            connection.exec_driver_sql("UPDATE users SET nickname = '不得提交'")
            raise MigrationError("测试中断")

        with patch.dict("app.db.migrations._MIGRATIONS", {2: fail_after_writes}):
            with self.assertRaisesRegex(MigrationError, "测试中断"):
                migrate(self.engine)
        self.assertEqual(self.schema(), (0, BASE_TABLES))
        self.assertNotIn("nickname", {column["name"] for column in inspect(self.engine).get_columns("users")})
        self.assertEqual(self.business_rows(nickname=False), before)
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)

    def test_tasks_enforce_owner_and_enums_in_sqlite(self) -> None:
        self.legacy_database(nickname=True)
        migrate(self.engine)
        self.assertIn(
            ("ix_tasks_user_due", ["user_id", "due"]),
            [(index["name"], index["column_names"]) for index in inspect(self.engine).get_indexes("tasks")],
        )
        insert = (
            "INSERT INTO tasks (id, user_id, title, priority, status, created_at, updated_at) "
            "VALUES ('test-task', ?, '任务', ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
        for values in ((999, "medium", "todo"), (7, "critical", "todo"), (7, "medium", "archived")):
            with self.subTest(values=values):
                with self.assertRaises(IntegrityError), self.engine.begin() as connection:
                    connection.exec_driver_sql(insert, values)
        with self.engine.begin() as connection:
            connection.exec_driver_sql(insert, (21, "medium", "todo"))
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM users WHERE id = 21")

    def test_cli_requires_backup_and_preserves_the_pre_upgrade_file(self) -> None:
        self.legacy_database(nickname=True)
        args = ["--database", str(self.path)]
        backup = self.path.with_name("backup.db")
        with self.assertLogs("scripts.migrate", level="ERROR"):
            self.assertEqual(migration_cli(args), 1)
        self.assertEqual(self.schema(), (0, BASE_TABLES))
        self.assertEqual(migration_cli([*args, "--backup", str(backup)]), 0)
        self.assertEqual(migration_cli([*args, "--check"]), 0)
        snapshot = create_db_engine(f"sqlite:///{backup.as_posix()}")
        self.addCleanup(snapshot.dispose)
        with snapshot.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 0)
            self.assertEqual(connection.exec_driver_sql("SELECT nickname FROM users WHERE id = 7").scalar_one(), "原昵称")
        with self.assertLogs("scripts.migrate", level="ERROR"):
            self.assertEqual(migration_cli([*args, "--backup", str(backup)]), 1)
