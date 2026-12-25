import io
import json
import sqlite3
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.access_tokens import issue_access_token
from app.db import migrations
from app.db.database import create_db_engine
from app.db.safety import ISOLATION_MARKER, SafetyError, read_database, verify_database
from app.main import create_app
from scripts.database_safety import main as safety_cli
from scripts.migrate import main as migration_cli


class DatabaseSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-safety-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "source.sqlite")
        self.backup = self.path.with_name("backup.sqlite")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as db:
            db.exec_driver_sql(f"PRAGMA application_id = {ISOLATION_MARKER}")
        with patch.object(migrations, "CURRENT_VERSION", 5):
            migrations.migrate(self.engine)
        with self.engine.begin() as db:
            for sql in (
                "INSERT INTO users (id, username, nickname, password_hash) VALUES "
                "(7, 'fixture-user', '测试用户', 'fixture-hash'), (21, 'fixture-other', NULL, 'fixture-hash-2')",
                "INSERT INTO habits VALUES ('h7', 7, '阅读', '笔记', '2024-02-28')",
                "INSERT INTO habit_checkins VALUES ('h7', '2024-02-29'), ('h7', '2024-03-01')",
                "INSERT INTO plans VALUES ('p21', 21, '2024-02-29', '安排', '06:30', 1)",
                "INSERT INTO tasks VALUES ('t7', 7, '任务', 'high', 'done', NULL, '备注', '2024-02-28', '2024-03-01')",
                "INSERT INTO auth_sessions VALUES ('s7', 7, 'fixture-digest', 0, 1, 1, 1, 9, NULL)",
                "INSERT INTO auth_refresh_uses VALUES ('used', 's7', 1, 2, 9, 'fixture-digest')",
                "INSERT INTO history_snapshots VALUES ('hs7', 7, '2024-02-29', 1, '{\"items\":[]}', '2024-02-29')",
                "INSERT INTO user_preferences VALUES (21, 0, '2024-02-29')",
            ):
                db.exec_driver_sql(sql)
        self.engine.dispose()
        verify_database(self.path, 5)

    @staticmethod
    def dump(path: Path) -> tuple[dict, dict]:
        with read_database(path) as db:
            objects = db.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
            ).fetchall()
            schema = {(kind, name, table): sql for kind, name, table, sql in objects}
            rows = {name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
                    for kind, name, _ in schema if kind == "table"}
        return schema, rows

    def cli(self, action: str, *args: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            status = safety_cli([action, *args])
        return status, output.getvalue().strip()

    def change(self, statements: list[str]) -> None:
        # Only this standalone isolated fixture may simulate out-of-band drift.
        with closing(sqlite3.connect(self.path)) as db, db:
            for sql in statements:
                db.execute(sql)

    def test_backup_restore_all_v5_tables_and_reject_overwrites(self) -> None:
        original = self.path.read_bytes()
        restored_dir = self.path.with_name("restored")
        restored_dir.mkdir()
        restored = restored_dir / "restored.sqlite"
        for action, source, target in (
            ("backup", self.path, self.backup), ("restore", self.backup, restored),
        ):
            args = ("--database", str(source), "--output", str(target), "--version", "5")
            status, output = self.cli(action, *args)
            self.assertEqual(status, 0)
            self.assertIn("marker=0x4C4F4532; integrity_check=ok; foreign_key_violations=0", output)
            saved = target.read_bytes()
            self.assertEqual(self.cli(action, *args)[0], 1)
            self.assertEqual(target.read_bytes(), saved)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.dump(self.path), self.dump(self.backup))
        self.assertEqual(self.dump(self.path), self.dump(restored))
        self.assertEqual(len(self.dump(restored)[1]), 9)
        status, output = self.cli("restore", "--database", str(self.backup), "--version", "5",
                                  "--output", str(self.path))
        self.assertEqual((status, output.split(":")[0]), (1, "destination_exists"))
        self.assertEqual(self.path.read_bytes(), original)

    def test_backup_includes_committed_wal_data(self) -> None:
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode = WAL").fetchone(), ("wal",))
            db.execute("PRAGMA wal_autocheckpoint = 0")
            db.execute("INSERT INTO habit_checkins VALUES ('h7', '2024-03-02')")
            db.commit()
            self.assertTrue(self.path.with_name("source.sqlite-wal").is_file())
            args = ("--database", str(self.path), "--output", str(self.backup), "--version", "5")
            self.assertEqual(self.cli("backup", *args)[0], 0)
        self.assertEqual(self.dump(self.backup)[1]["habit_checkins"][-1], ("h7", "2024-03-02"))

    def test_failed_restore_and_backup_leave_source_and_existing_files_intact(self) -> None:
        original = self.path.read_bytes()
        args = ("--database", str(self.path), "--output", str(self.backup))
        for action in ("restore", "backup"):
            self.assertEqual(self.cli(action, *args)[1].split(":")[0], "version_mismatch")
            self.assertFalse(self.backup.exists())
        with patch("scripts.database_safety.verify_database",
                   side_effect=[None, SafetyError("integrity_failed", "test")]):
            self.assertEqual(self.cli("restore", *args)[1].split(":")[0], "integrity_failed")
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.path.read_bytes(), original)

    def test_backup_refuses_a_destination_with_existing_sqlite_sidecar(self) -> None:
        sidecar = self.backup.with_name("backup.sqlite-wal")
        sidecar.write_bytes(b"existing data")
        args = ("--database", str(self.path), "--output", str(self.backup), "--version", "5")
        self.assertEqual(self.cli("backup", *args)[1].split(":")[0], "destination_exists")
        self.assertFalse(self.backup.exists())
        self.assertEqual(sidecar.read_bytes(), b"existing data")

    def test_version_marker_and_unreadable_database_diagnostics(self) -> None:
        check = ("--database", str(self.path), "--version", "5")
        self.assertEqual(self.cli("check", *check)[0], 0)
        self.assertEqual(self.cli("check", "--database", str(self.path))[1].split(":")[0], "version_mismatch")
        self.change(["PRAGMA application_id = 0"])
        self.assertEqual(self.cli("check", *check)[1].split(":")[0], "marker_mismatch")
        self.assertEqual(self.cli("check", *check, "--marker", "unmarked")[0], 0)
        self.change(["PRAGMA application_id = 0x4C4F4445"])
        self.assertEqual(self.cli("check", *check)[1].split(":")[0], "marker_mismatch")
        self.assertEqual(self.cli("check", *check, "--marker", "dev-isolated")[0], 0)
        self.backup.write_bytes(b"not a SQLite database")
        for path in (self.backup, self.path.with_name("missing.sqlite")):
            status, output = self.cli("check", "--database", str(path), "--version", "5")
            self.assertEqual((status, output.split(":")[0]), (1, "unreadable_database"))
        self.assertFalse(self.path.with_name("missing.sqlite").exists())

    def test_foreign_key_violation_has_its_own_diagnostic(self) -> None:
        self.change(["INSERT INTO habit_checkins VALUES ('orphan', '2024-02-27')"])
        status, output = self.cli("check", "--database", str(self.path), "--version", "5")
        self.assertEqual((status, output.split(":")[0]), (1, "foreign_key_violation"))
        self.assertNotIn("orphan", output)

    def test_missing_table_and_index_are_distinguished(self) -> None:
        args = ("--database", str(self.path), "--version", "5")
        self.change(["DROP INDEX ix_tasks_user_due"])
        self.assertEqual(self.cli("check", *args)[1].split(":")[0], "index_mismatch")
        self.change(["DROP TABLE user_preferences"])
        self.assertEqual(self.cli("check", *args)[1].split(":")[0], "schema_mismatch")

    def test_missing_unique_constraint_is_rejected(self) -> None:
        self.change(["DROP INDEX ix_users_username"])
        self.assertEqual(self.cli("check", "--database", str(self.path), "--version", "5")[1].split(":")[0],
                         "constraint_mismatch")

    def test_missing_or_widened_task_status_check_is_rejected_even_with_valid_rows(self) -> None:
        with read_database(self.path) as db:
            task_sql, = db.execute("SELECT sql FROM sqlite_schema WHERE name = 'tasks'").fetchone()
        args = ("--database", str(self.path), "--version", "5")
        for invalid_sql in (
            task_sql.replace(",\n            CONSTRAINT ck_tasks_status CHECK (status IN ('todo', 'doing', 'done'))", ""),
            task_sql.replace("'todo', 'doing', 'done'", "'todo', 'doing', 'done', 'other'"),
            task_sql.replace("REFERENCES users (id)", "REFERENCES users (id) ON DELETE CASCADE"),
        ):
            with self.subTest(schema=invalid_sql):
                self.assertNotEqual(task_sql, invalid_sql)
                self.change(["ALTER TABLE tasks RENAME TO old_tasks", invalid_sql,
                             "INSERT INTO tasks SELECT * FROM old_tasks", "DROP TABLE old_tasks",
                             "CREATE INDEX ix_tasks_user_due ON tasks (user_id, due)"])
                status, output = self.cli("check", *args)
                self.assertEqual((status, output.split(":")[0]), (1, "constraint_mismatch"))
                self.assertIn("tasks", output)

    def test_integrity_check_detects_existing_check_constraint_violation(self) -> None:
        self.change(["PRAGMA ignore_check_constraints = ON", "UPDATE tasks SET status = 'invalid'"])
        with read_database(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM tasks").fetchone(), ("invalid",))
        status, output = self.cli("check", "--database", str(self.path), "--version", "5")
        self.assertEqual((status, output.split(":")[0]), (1, "integrity_failed"))

    def test_v5_to_v8_cli_preserves_rows_backup_and_supports_isolated_recovery(self) -> None:
        schema, rows = self.dump(self.path)
        self.assertTrue(all(rows.values()))
        with patch.object(migrations, "CURRENT_VERSION", 8):
            self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(self.backup)]), 0)
        verify_database(self.path, 8)
        verify_database(self.backup, 5)
        new_schema, new_rows = self.dump(self.path)
        self.assertEqual({key: new_schema[key] for key in schema}, schema)
        self.assertEqual({key: new_rows[key] for key in rows}, rows)
        self.assertEqual({key: new_rows[key] for key in new_rows.keys() - rows.keys()},
                         {"create_idempotency": [], "daily_briefs": [], "daily_brief_items": []})
        self.assertEqual(self.dump(self.backup), (schema, rows))
        v8_copy = self.path.with_name("v8-copy.sqlite")
        self.assertEqual(self.cli("backup", "--database", str(self.path), "--output", str(v8_copy), "--version", "8")[0], 0)
        self.assertEqual(self.dump(self.path), self.dump(v8_copy))

    def test_failed_v8_step_rolls_back_entire_cli_upgrade_and_keeps_backup(self) -> None:
        original, content = self.path.read_bytes(), self.dump(self.path)
        upgrade = migrations._MIGRATIONS[8]

        def fail_at_v8(db) -> None:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 7)
            upgrade(db)
            db.exec_driver_sql("DROP TRIGGER daily_briefs_frozen_delete")

        with patch.dict(migrations._MIGRATIONS, {8: fail_at_v8}), self.assertLogs("scripts.migrate", level="ERROR"):
            self.assertEqual(migration_cli(["--database", str(self.path), "--backup", str(self.backup)]), 1)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.dump(self.backup), content)
        verify_database(self.path, 5)
        verify_database(self.backup, 5)

    def test_v5_to_v17_rehearsal_accounting_restore_and_start(self) -> None:
        snapshot_id = str(uuid4())
        payload = {
            "record": {"date": "2024-02-29", "habits": [], "plans": [], "tasks": []},
            "summary": dict.fromkeys(("habits", "plans", "tasks", "overall"), {"done": 0, "total": 0, "rate": 0}),
        }
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE history_snapshots SET id = ?, payload = ?", (snapshot_id, json.dumps(payload)))
        old_schema, old_rows = self.dump(self.path)
        self.assertEqual({table: len(rows) for table, rows in old_rows.items()}, {
            "users": 2, "habits": 1, "habit_checkins": 2, "plans": 1, "tasks": 1,
            "auth_sessions": 1, "auth_refresh_uses": 1, "history_snapshots": 1, "user_preferences": 1,
        })

        target = self.path.with_name("upgrade.sqlite")
        self.assertEqual(self.cli("check", "--database", str(self.path), "--version", "5")[0], 0)
        self.assertEqual(self.cli("backup", "--database", str(self.path), "--output", str(target), "--version", "5")[0], 0)
        target_version = io.StringIO()
        with redirect_stdout(target_version), self.assertRaises(SystemExit) as result:
            migration_cli(["--target-version"])
        self.assertEqual(migrations.CURRENT_VERSION, 23)
        self.assertEqual((result.exception.code, target_version.getvalue().strip()), (0, "23"))

        self.assertEqual(migration_cli(["--database", str(target), "--backup", str(self.backup)]), 0)
        self.assertEqual(migration_cli(["--database", str(target), "--check"]), 0)
        self.assertEqual(self.cli("check", "--database", str(target))[0], 0)
        self.assertEqual(self.dump(self.backup), (old_schema, old_rows))

        # Compare every original field. Task.status is now a compatibility projection.
        with read_database(self.path) as before, read_database(target) as after:
            for table in old_rows:
                names = {name for _, name, *_ in before.execute(f'PRAGMA table_info("{table}")')}
                expected_names = names - ({"status"} if table == "tasks" else set())
                self.assertLessEqual(expected_names, {
                    name for _, name, *_ in after.execute(f'PRAGMA table_info("{table}")')
                })
                columns = ", ".join(f'"{name}"' for name in sorted(names))
                projection = columns
                if table == "tasks":
                    projection = columns.replace('"status"', """CASE
                        WHEN outcome = 'completed' THEN 'done'
                        WHEN life = 'in_progress' THEN 'doing'
                        WHEN life = 'not_started' THEN 'todo'
                        END AS status""")
                self.assertEqual(
                    after.execute(f'SELECT {projection} FROM "{table}" ORDER BY {columns}').fetchall(),
                    before.execute(f'SELECT {columns} FROM "{table}" ORDER BY {columns}').fetchall(), table,
                )
            self.assertEqual(after.execute("SELECT id, completed_at, completion_time_known FROM tasks").fetchall(),
                             [("t7", None, 0)])
            self.assertEqual(after.execute("SELECT user_id, kind FROM habit_checkin_sources ORDER BY checkin_date").fetchall(),
                             [(7, "legacy"), (7, "legacy")])
            self.assertEqual(after.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(after.execute("PRAGMA foreign_key_check").fetchall(), [])

        restored = self.path.with_name("restored.sqlite")
        self.assertEqual(self.cli("restore", "--database", str(self.backup), "--output", str(restored), "--version", "5")[0], 0)
        self.assertEqual(self.dump(restored), (old_schema, old_rows))
        # Upgrade the restored v5 copy independently to the current version before boot.
        restored_backup = self.path.with_name("before-restored-upgrade.sqlite")
        self.assertEqual(migration_cli(["--database", str(restored), "--backup", str(restored_backup)]), 0)
        self.assertEqual(self.dump(restored_backup), (old_schema, old_rows))
        self.assertEqual(self.dump(self.path), (old_schema, old_rows))
        engine = create_db_engine(f"sqlite:///{restored.as_posix()}")
        try:
            with Session(engine) as db, db.begin():
                headers = {"Authorization": f"Bearer {issue_access_token(db, 7)}"}
            with patch.multiple("app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine)):
                with TestClient(create_app()) as client:
                    self.assertEqual(client.get("/api/health").status_code, 200)
                    task = client.get("/api/v2/tasks/t7", headers=headers)
                    self.assertEqual(task.status_code, 200, task.text)
                    self.assertEqual((task.json()["id"], task.json()["title"], task.json()["status"]), ("t7", "任务", "completed"))
                    snapshot = client.get("/api/history/snapshots/2024-02-29", headers=headers)
                    self.assertEqual(snapshot.status_code, 200, snapshot.text)
                    self.assertEqual(snapshot.json()["id"], snapshot_id)
                    self.assertEqual({key: snapshot.json()[key] for key in payload}, payload)
        finally:
            engine.dispose()

    def test_v17_interrupt_restores_pre_upgrade_schema_rows_and_bytes(self):
        before, original = self.path.read_bytes(), self.dump(self.path)
        upgrade = migrations._MIGRATIONS[17]

        def interrupt(db):
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 16)
            upgrade(db)
            raise KeyboardInterrupt

        with patch.dict(migrations._MIGRATIONS, {17: interrupt}), self.assertRaises(KeyboardInterrupt):
            migration_cli(["--database", str(self.path), "--backup", str(self.backup)])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.dump(self.path), original)
        self.assertEqual(self.dump(self.backup), original)
        verify_database(self.path, 5)
        verify_database(self.backup, 5)

    def test_startup_gate_does_not_full_scan_foreign_keys(self) -> None:
        target = self.path.with_name("startup-gate.sqlite")
        backup = self.path.with_name("startup-gate-before.sqlite")
        self.assertEqual(self.cli("backup", "--database", str(self.path), "--output", str(target), "--version", "5")[0], 0)
        self.assertEqual(migration_cli(["--database", str(target), "--backup", str(backup)]), 0)
        engine = create_db_engine(f"sqlite:///{target.as_posix()}")
        try:
            with engine.begin() as db:
                db.exec_driver_sql("PRAGMA foreign_keys = OFF")
                db.exec_driver_sql(
                    "INSERT INTO auth_refresh_uses (digest, session_id, issued_at, used_at, expires_at, replaced_by_digest) "
                    "VALUES ('orphan-digest', 'missing-session', 1, 2, 3, 'x')"
                )
            from app.db.database import check_db
            from app.db.migrations import require_current_schema

            require_current_schema(engine)
            with patch("app.db.database.engine", engine):
                check_db()
            self.assertEqual(migration_cli(["--database", str(target), "--check"]), 0)
        finally:
            engine.dispose()
        status, output = self.cli("check", "--database", str(target))
        self.assertEqual((status, output.split(":")[0]), (1, "foreign_key_violation"))
        self.assertNotIn("orphan-digest", output)

    def test_migration_rejects_invalid_backup_and_rolls_back_failed_final_gate(self):
        self.change(["DROP INDEX ix_tasks_user_due"])
        old = self.path.read_bytes()
        args = ["--database", str(self.path), "--backup", str(self.backup)]
        with self.assertLogs("scripts.migrate", level="ERROR"):
            self.assertEqual(migration_cli(args), 1)
        self.assertEqual(self.path.read_bytes(), old)
        self.assertFalse(self.backup.exists())
        self.change(["CREATE INDEX ix_tasks_user_due ON tasks (user_id, due)"])
        old = self.path.read_bytes()
        with patch("scripts.migrate._verify_target", side_effect=SafetyError("integrity_failed", "fixture failure")):
            with self.assertLogs("scripts.migrate", level="ERROR"):
                self.assertEqual(migration_cli(args), 1)
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual(self.dump(self.path), self.dump(self.backup))
        verify_database(self.backup, 5)
