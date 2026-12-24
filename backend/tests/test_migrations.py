import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import create_db_engine
from app.db import migrations
from app.db.migrations import CURRENT_VERSION, MigrationError, migrate, require_current_schema
from app.db.safety import verify_database
from app.main import app
from app.models import User
from app.services.daily_brief import DailyBriefService
from app.services.daily_brief_sources import BriefProviders
from scripts.migrate import main as migration_cli

BASE_TABLES = {"users", "habits", "habit_checkins", "plans"}
V2_TABLES = BASE_TABLES | {"tasks"}
V3_TABLES = V2_TABLES | {"auth_sessions", "auth_refresh_uses"}
V4_TABLES = V3_TABLES | {"history_snapshots"}
V5_TABLES = V4_TABLES | {"user_preferences"}
V6_TABLES = V5_TABLES | {"create_idempotency"}
V8_TABLES = V6_TABLES | {"daily_briefs", "daily_brief_items"}
CURRENT_TABLES = V8_TABLES | {
    "habit_rule_versions", "habit_plan_links", "categories", "goals", "milestones", "project_plans",
    "plan_phases", "goal_plans", "milestone_plans",
    "audit_events", "plan_tasks", "daily_plan_arrangements",
    "plan_habits", "task_habits", "habit_checkin_sources",
    "task_templates", "task_template_revisions", "task_occurrences",
    "goal_tasks", "goal_habits", "goal_progress_snapshots", "plan_progress_snapshots", "history_coverage",
    "data_import_batches", "data_import_keys", "item_settings", "health_daily", "health_sync_state", "weather_settings",
}


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-migration-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA application_id = 0x4C4F4532")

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
            for statement in migrations._V1_BUSINESS:
                connection.exec_driver_sql(statement)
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
                    "SELECT id,user_id,name,note,created_on FROM habits",
                    "SELECT habit_id,checkin_date FROM habit_checkins",
                    "SELECT id,user_id,plan_date,title,time,done FROM plans",
                )
            ]

    def test_new_database_and_repeated_upgrade(self) -> None:
        self.assertEqual(CURRENT_VERSION, 23)
        self.assertEqual(self.schema(), (0, set()))
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)
        self.assertEqual(self.schema(), (CURRENT_VERSION, CURRENT_TABLES))
        require_current_schema(self.engine)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM user_preferences").scalar_one(), 0)
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)
        self.assertEqual(self.schema(), (CURRENT_VERSION, CURRENT_TABLES))

    def test_existing_four_tables_keep_all_original_rows(self) -> None:
        self.legacy_database(nickname=True)
        before = self.business_rows(nickname=True)
        self.assertEqual(self.schema(), (0, BASE_TABLES))
        migrate(self.engine)
        self.assertEqual(self.schema(), (CURRENT_VERSION, CURRENT_TABLES))
        self.assertEqual(self.business_rows(nickname=True), before)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO habit_checkins (habit_id,checkin_date) VALUES ('h7', '2024-02-29')")
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO habit_checkins (habit_id,checkin_date) VALUES ('absent', '2024-02-29')")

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
        self.assertEqual(migrate(self.engine), CURRENT_VERSION)
        with patch("app.db.database.engine", self.engine), TestClient(app) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
        self.assertEqual(self.schema(), (CURRENT_VERSION, CURRENT_TABLES))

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
        self.assertEqual(self.schema(), (5, V5_TABLES))
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT count(*) FROM user_preferences").scalar_one(), 0)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def test_v5_preserves_all_eight_v4_tables_and_rows_including_snapshots(self) -> None:
        self.populated_v4_database()
        before = self.schema_and_rows(V4_TABLES)
        self.assertTrue(all(before[1].values()))
        with patch.object(migrations, "CURRENT_VERSION", 5):
            self.assertEqual(migrate(self.engine), 5)
        self.assert_preferences_empty_and_database_valid()
        self.assertEqual(self.schema_and_rows(V4_TABLES), before)
        with patch.object(migrations, "CURRENT_VERSION", 5):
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

        with patch.dict(migrations._MIGRATIONS, {5: verify_v4_before_v5}), patch.object(migrations, "CURRENT_VERSION", 5):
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
        with patch.object(migrations, "CURRENT_VERSION", 5):
            self.assertEqual(migrate(self.engine), 5)

    def test_v5_refuses_v4_startup_and_rolls_back_failed_upgrade(self) -> None:
        self.populated_v4_database()
        before = self.path.read_bytes()
        with (
            patch("app.db.database.engine", self.engine),
            patch.object(migrations, "CURRENT_VERSION", 5),
            self.assertRaisesRegex(MigrationError, "应用需要 5"),
        ):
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

    def populated_v5_database(self) -> None:
        self.populated_v4_database()
        with patch.object(migrations, "CURRENT_VERSION", 5):
            self.assertEqual(migrate(self.engine), 5)
        with self.engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO user_preferences VALUES (7, 0, CURRENT_TIMESTAMP)")

    def test_v6_preserves_all_nine_v5_tables_rows_and_v5_backup(self) -> None:
        self.populated_v5_database()
        before = self.schema_and_rows(V5_TABLES)
        self.assertTrue(all(before[1].values()))
        backup = self.path.with_name("v5-backup.db")
        with patch.object(migrations, "CURRENT_VERSION", 6):
            self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(backup)]), 0)
            self.assertEqual(migrate(self.engine), 6)
        self.assertEqual(self.schema(), (6, V6_TABLES))
        self.assertEqual(self.schema_and_rows(V5_TABLES), before)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM create_idempotency").scalar_one(), 0)
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        restored = create_db_engine(f"sqlite:///{backup.as_posix()}")
        self.addCleanup(restored.dispose)
        with patch.object(self, "engine", restored), patch.object(migrations, "CURRENT_VERSION", 5):
            require_current_schema(restored)
            self.assertEqual(self.schema_and_rows(V5_TABLES), before)

    def test_v6_refuses_v5_startup_and_rolls_back_ddl(self) -> None:
        self.populated_v5_database()
        before = self.path.read_bytes()
        with (
            patch.object(migrations, "CURRENT_VERSION", 6),
            patch("app.db.database.engine", self.engine),
            self.assertRaisesRegex(MigrationError, "应用需要 6"),
        ):
            with TestClient(app):
                self.fail("未升级的 v5 数据库不应启动")
        self.assertEqual(self.path.read_bytes(), before)
        apply_v6 = migrations._MIGRATIONS[6]

        def invalid_v6(connection: Connection) -> None:
            apply_v6(connection)
            connection.exec_driver_sql("DROP INDEX ix_create_idempotency_expiry")

        with patch.dict(migrations._MIGRATIONS, {6: invalid_v6}), self.assertRaisesRegex(MigrationError, "清理索引"):
            migrate(self.engine)
        self.assertEqual(self.schema(), (5, V5_TABLES))
        self.assertEqual(self.path.read_bytes(), before)

    def test_v7_preserves_all_ten_v6_tables_and_repeats_safely(self) -> None:
        self.populated_v5_database()
        with patch.object(migrations, "CURRENT_VERSION", 6):
            migrate(self.engine)
        with self.engine.begin() as db:
            db.exec_driver_sql(
                "INSERT INTO create_idempotency VALUES (7, 'tasks.create', 'test-key', NULL, NULL, 1)"
            )
        before = self.schema_and_rows(V6_TABLES)
        self.assertTrue(all(before[1].values()))
        with patch.object(migrations, "CURRENT_VERSION", 7):
            self.assertEqual(migrate(self.engine), 7)
        self.assertEqual(self.schema(), (7, V8_TABLES))
        self.assertEqual(self.schema_and_rows(V6_TABLES), before)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        upgraded = self.path.read_bytes()
        with patch.object(migrations, "CURRENT_VERSION", 7):
            self.assertEqual(migrate(self.engine), 7)
        self.assertEqual(self.path.read_bytes(), upgraded)

    def test_v5_to_v7_preserves_data_and_failed_chain_rolls_back(self) -> None:
        self.populated_v5_database()
        before = self.schema_and_rows(V5_TABLES)
        original = self.path.read_bytes()
        apply_v7 = migrations._MIGRATIONS[7]

        def fail_after_ddl(db: Connection) -> None:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 6)
            apply_v7(db)
            db.exec_driver_sql("DROP TRIGGER daily_briefs_frozen_delete")

        with patch.dict(migrations._MIGRATIONS, {7: fail_after_ddl}), self.assertRaisesRegex(MigrationError, "触发器"):
            migrate(self.engine)
        self.assertEqual(self.schema(), (5, V5_TABLES))
        self.assertEqual(self.path.read_bytes(), original)
        with patch.object(migrations, "CURRENT_VERSION", 8):
            self.assertEqual(migrate(self.engine), 8)
            self.assertEqual(self.schema_and_rows(V5_TABLES), before)
            require_current_schema(self.engine)

    def test_v8_preserves_v7_history_and_rolls_back_table_rebuild(self) -> None:
        self.populated_v5_database()
        with patch.object(migrations, "CURRENT_VERSION", 7):
            migrate(self.engine)
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO create_idempotency VALUES (7, 'tasks.create', 'old-key', NULL, NULL, 1)")
            db.exec_driver_sql("""INSERT INTO daily_briefs
                (id, brief_date, timezone, status, created_at, updated_at)
                VALUES ('old', '2026-11-16', 'Asia/Shanghai', 'failed', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""")
            for order, category in enumerate(("tech_news", "knowledge", "joke", "inspiration"), 1):
                db.exec_driver_sql("""INSERT INTO daily_brief_items
                    (id, brief_id, category, title, summary, content, source_name, source_url,
                     published_at, display_order, created_at)
                    VALUES (?, 'old', ?, 'title', 'summary', 'original', 'source', 'https://example.org',
                            '2026-11-15 23:00:00', ?, CURRENT_TIMESTAMP)""", (f"old-{order}", category, order))
            db.exec_driver_sql("""UPDATE daily_briefs SET status='published', fetched_at=CURRENT_TIMESTAMP,
                              published_at=CURRENT_TIMESTAMP WHERE id='old'""")
            db.exec_driver_sql("CREATE INDEX ix_test_brief_item_created ON daily_brief_items (created_at)")
            columns = ", ".join(sorted(migrations._V7_COLUMNS["daily_brief_items"]))
            items_before = db.exec_driver_sql(f"SELECT {columns} FROM daily_brief_items ORDER BY id").all()
        all_before = self.schema_and_rows(V8_TABLES)
        self.assertTrue(all(all_before[1].values()))
        untouched = self.schema_and_rows(V8_TABLES - {"daily_brief_items", "daily_briefs"})
        version8 = migrations._MIGRATIONS[8]

        def fail_after_rebuild(db: Connection) -> None:
            version8(db)
            db.exec_driver_sql("DROP TRIGGER daily_briefs_frozen_delete")

        before = self.path.read_bytes()
        with patch.dict(migrations._MIGRATIONS, {8: fail_after_rebuild}), self.assertRaisesRegex(MigrationError, "触发器"):
            migrate(self.engine)
        self.assertEqual(self.schema(), (7, V8_TABLES))
        self.assertEqual(self.schema_and_rows(V8_TABLES), all_before)
        self.assertEqual(self.path.read_bytes(), before)
        with patch.object(migrations, "CURRENT_VERSION", 8):
            self.assertEqual(migrate(self.engine), 8)
        self.assertEqual(self.schema(), (8, V8_TABLES))
        self.assertEqual(self.schema_and_rows(V8_TABLES - {"daily_brief_items", "daily_briefs"}), untouched)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql(f"SELECT {columns} FROM daily_brief_items ORDER BY id").all(), items_before)
            self.assertEqual(db.exec_driver_sql("SELECT * FROM daily_briefs").all(), all_before[1]["daily_briefs"])
            self.assertEqual(db.exec_driver_sql("SELECT count(material_id) FROM daily_brief_items").scalar_one(), 0)
            self.assertIn("ix_test_brief_item_created", {entry["name"] for entry in inspect(db).get_indexes("daily_brief_items")})
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        service = DailyBriefService(BriefProviders(), clock=lambda: datetime(2026, 11, 16, 1, tzinfo=UTC))
        with Session(self.engine) as db:
            old = service.read(db)
            self.assertEqual(old.status, "ready")
            self.assertEqual([item.id for item in old.items], ["old-1", "old-2", "old-3", "old-4"])
            self.assertEqual([item.category for item in old.items], ["tech_news", "knowledge", "joke", "inspiration"])
            self.assertEqual([item.content for item in old.items], ["original"] * 4)
        for statement in ("UPDATE daily_brief_items SET title='changed' WHERE id='old-1'",
                          "DELETE FROM daily_brief_items WHERE id='old-1'",
                          "DELETE FROM daily_briefs WHERE id='old'"):
            with self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(statement)
        upgraded = self.path.read_bytes()
        with patch.object(migrations, "CURRENT_VERSION", 8):
            self.assertEqual(migrate(self.engine), 8)
        self.assertEqual(self.path.read_bytes(), upgraded)

    def test_v6_pk_check_and_cascade_apply_to_live_rows_and_tombstones(self) -> None:
        self.populated_v5_database()
        with patch.object(migrations, "CURRENT_VERSION", 6):
            migrate(self.engine)
        statement = "INSERT INTO create_idempotency VALUES (?, ?, ?, ?, ?, 1)"
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users (id, username, password_hash) VALUES (99, 'disposable', 'unused')")
            db.exec_driver_sql(statement, (99, "habits.create", "key", "hash", "{}"))
            db.exec_driver_sql(statement, (99, "tasks.create", "key", None, None))
        for fields in (
            (99, "habits.create", "key", None, None),
            (99, "plans.create", "key", "hash", None),
            (99, "unknown", "key", None, None),
            (9999, "plans.create", "key", None, None),
        ):
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(statement, fields)
        with self.engine.begin() as db:
            db.exec_driver_sql("DELETE FROM users WHERE id=99")
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM create_idempotency").scalar_one(), 0)

    def test_v8_to_v9_preserves_ids_historical_checkins_and_frozen_snapshot(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 9))
        self.populated_v5_database()
        with patch.object(migrations, "CURRENT_VERSION", 8):
            migrate(self.engine)
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h7', '2024-02-01')")
        verify_database(self.path, 8)
        before_schema, before_rows = self.schema_and_rows(V8_TABLES)
        with self.assertLogs("app.db.migrations", level="WARNING") as log:
            self.assertEqual(migrate(self.engine), 9)
        self.assertIn("保留 1 条", "\n".join(log.output))
        verify_database(self.path, 9)
        after_schema, after_rows = self.schema_and_rows(V8_TABLES)
        for table in V8_TABLES - {"habit_checkins"}:
            self.assertEqual(after_rows[table], before_rows[table])
        changed_checkins = [row for row in after_schema if row.tbl_name != "habit_checkins"
                            and row.name not in {"ux_habits_id_user", "ux_plans_id_user"}]
        self.assertEqual(changed_checkins, [row for row in before_schema if row.tbl_name != "habit_checkins"])
        with self.engine.connect() as db:
            self.assertEqual(
                db.exec_driver_sql("SELECT * FROM habit_checkins ORDER BY checkin_date").all(),
                [("h7", day, 1, None, None) for _, day in sorted(before_rows["habit_checkins"])],
            )
            self.assertEqual(db.exec_driver_sql("""SELECT habit_id, effective_from, status, name, frequency_kind,
                weekly_target, created_at FROM habit_rule_versions""").all(),
                             [("h7", "2024-02-28", "active", "阅读", "daily", None, None)])
        migrated = self.path.read_bytes()
        self.assertEqual(migrate(self.engine), 9)
        self.assertEqual(self.path.read_bytes(), migrated)

    def test_v5_to_v9_cli_rolls_back_failed_v9_step_then_upgrades(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 9))
        self.populated_v5_database()
        before = self.path.read_bytes()
        verify_database(self.path, 5)
        upgrade = migrations._MIGRATIONS[9]

        def fail_at_v9(db: Connection) -> None:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 8)
            upgrade(db)
            db.exec_driver_sql("DROP TRIGGER habit_checkins_keep_history")

        failed_backup = self.path.with_name("before-failure.db")
        with patch.dict(migrations._MIGRATIONS, {9: fail_at_v9}), self.assertLogs("scripts.migrate", level="ERROR"):
            self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(failed_backup)]), 1)
        self.assertEqual(self.path.read_bytes(), before)
        verify_database(self.path, 5)
        verify_database(failed_backup, 5)
        backup = self.path.with_name("before-v9.db")
        self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(backup)]), 0)
        verify_database(self.path, 9)
        verify_database(backup, 5)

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

    def test_snapshot_and_preferences_account_delete_at_v9(self) -> None:
        # Verify historical cascades before v10 introduces RESTRICT owners.
        with patch.object(migrations, "CURRENT_VERSION", 9):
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
            connection.exec_driver_sql("INSERT INTO user_preferences VALUES (7,0,CURRENT_TIMESTAMP), (21,1,CURRENT_TIMESTAMP)")
        for values in (("duplicate", 7), ("unknown-owner", 99)):
            with self.subTest(values=values), self.assertRaises(IntegrityError), self.engine.begin() as connection:
                connection.exec_driver_sql(insert, values)
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM users WHERE id = 7")
            self.assertEqual(connection.exec_driver_sql("SELECT id FROM history_snapshots").scalars().all(), ["other"])
            self.assertEqual(connection.exec_driver_sql("SELECT user_id FROM user_preferences").scalars().all(), [21])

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
        with patch.object(migrations, "CURRENT_VERSION", 10):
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

    def test_cli_upgrades_dev_isolated_v20_to_v21_with_backup(self) -> None:
        # dev_isolated.py stamps profiles 0x4C4F4445 ("LODE"), distinct from
        # the test isolation marker; the upgrade backup check must accept it.
        with self.engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA application_id = 0x4C4F4445")
        with patch.object(migrations, "CURRENT_VERSION", 20):
            self.assertEqual(migrate(self.engine), 20)
        self.engine.dispose()
        backup = self.path.with_name("backup-v20.sqlite")
        args = ["--database", str(self.path)]
        self.assertEqual(migration_cli([*args, "--backup", str(backup)]), 0)
        self.assertEqual(migration_cli([*args, "--check"]), 0)
        snapshot = create_db_engine(f"sqlite:///{backup.as_posix()}")
        self.addCleanup(snapshot.dispose)
        with snapshot.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 20)
            self.assertEqual(connection.exec_driver_sql("PRAGMA application_id").scalar_one(), 0x4C4F4445)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA user_version").scalar_one(), 23)
            self.assertEqual(connection.exec_driver_sql("PRAGMA application_id").scalar_one(), 0x4C4F4445)
