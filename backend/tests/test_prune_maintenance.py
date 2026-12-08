"""Periodic cleanup: auth sessions stay until 7 days after absolute expiry; idempotency keeps keys."""

import inspect
import io
import sqlite3
import unittest
from contextlib import closing, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import create_db_engine
from app.db import migrations
from app.services.auth_session_prune import RETENTION_SECONDS, prune_expired_sessions
from app.services.create_idempotency import prune_expired
from scripts.prune_auth_sessions import main as session_prune_cli
from scripts.prune_idempotency import main as idempotency_prune_cli

NOW = 1_800_000_000
SECRET_DIGEST = "secret-digest-do-not-log"
WINDOWS = Path(__file__).resolve().parents[1] / "scripts" / "windows"
PRUNE_SCRIPTS = (
    "prune_task_common.ps1",
    "install_prune_task.ps1",
    "run_prune_task.ps1",
    "status_prune_task.ps1",
    "uninstall_prune_task.ps1",
)


class PruneMaintenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-prune-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "isolated.sqlite")
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as db:
            db.exec_driver_sql("PRAGMA application_id = 0x4C4F4532")
        self.assertEqual(migrations.migrate(self.engine), migrations.CURRENT_VERSION)
        with self.engine.begin() as db:
            db.exec_driver_sql(
                "INSERT INTO users (username, password_hash) VALUES ('owner', 'hash-keep'), ('other', 'hash-other')"
            )

    def sessions(self) -> list[str]:
        with self.engine.connect() as db:
            return list(db.execute(text("SELECT id FROM auth_sessions ORDER BY id")).scalars())

    def uses(self) -> list[str]:
        with self.engine.connect() as db:
            return list(db.execute(text("SELECT digest FROM auth_refresh_uses ORDER BY digest")).scalars())

    def users(self) -> list[tuple]:
        with self.engine.connect() as db:
            return list(db.execute(text("SELECT id, username, password_hash FROM users ORDER BY id")))

    def add_session(self, session_id: str, expires_at: int, *, revoked: int | None = None, digest: str | None = None,
                    use_expires_at: int | None = None) -> None:
        digest = digest or f"digest-{session_id}"
        with self.engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO auth_sessions "
                    "(id, user_id, refresh_digest, remember_me, created_at, issued_at, last_activity_at, "
                    "expires_at, revoked_at) VALUES (:id, 1, :digest, 0, 1, 1, 1, :expires_at, :revoked)"
                ),
                {"id": session_id, "digest": digest, "expires_at": expires_at, "revoked": revoked},
            )
            db.execute(
                text(
                    "INSERT INTO auth_refresh_uses (digest, session_id, issued_at, used_at, expires_at, replaced_by_digest) "
                    "VALUES (:digest, :session_id, 1, 2, :expires_at, :replaced)"
                ),
                {
                    "digest": f"use-{session_id}",
                    "session_id": session_id,
                    "expires_at": NOW + 10 if use_expires_at is None else use_expires_at,
                    "replaced": digest,
                },
            )

    def prune(self, limit: int = 500) -> tuple[int, int]:
        with Session(self.engine) as db:
            return prune_expired_sessions(db, NOW, limit)

    def test_keeps_sessions_until_seven_days_after_absolute_expiry(self) -> None:
        self.add_session("active", NOW + 30, digest=SECRET_DIGEST)
        self.add_session("revoked-open", NOW + 30, revoked=NOW - 5)
        self.add_session("revoked-just-expired", NOW - 1, revoked=NOW - 5)
        self.add_session("within-retention", NOW - RETENTION_SECONDS)
        users_before = self.users()
        with (
            patch("scripts.prune_auth_sessions.time.time", return_value=NOW),
            self.assertLogs("scripts.prune_auth_sessions", level="INFO") as logs,
        ):
            self.assertEqual(session_prune_cli(["--database", str(self.path)]), 0)
        self.assertEqual(self.sessions(), ["active", "revoked-just-expired", "revoked-open", "within-retention"])
        self.assertEqual(self.uses(), ["use-active", "use-revoked-just-expired", "use-revoked-open", "use-within-retention"])
        self.assertEqual(self.users(), users_before)
        text_out = "\n".join(logs.output)
        self.assertIn("0", text_out)
        self.assertNotIn(SECRET_DIGEST, text_out)
        self.assertNotIn("hash-keep", text_out)

    def test_deletes_session_past_retention_and_cascades_refresh_uses(self) -> None:
        self.add_session("keep", NOW - RETENTION_SECONDS)
        self.add_session("drop", NOW - RETENTION_SECONDS - 1, digest=SECRET_DIGEST, use_expires_at=NOW + 9999)
        self.assertEqual(self.prune(), (1, 1))
        self.assertEqual(self.sessions(), ["keep"])
        self.assertEqual(self.uses(), ["use-keep"])
        self.assertEqual(self.users()[0][2], "hash-keep")
        self.assertEqual(self.prune(), (0, 0))

    def test_deletes_only_stale_orphan_refresh_uses(self) -> None:
        self.add_session("keep", NOW + 50, use_expires_at=NOW - RETENTION_SECONDS - 5)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute(
                "INSERT INTO auth_refresh_uses (digest, session_id, issued_at, used_at, expires_at, replaced_by_digest) "
                "VALUES ('old-orphan', 'missing', 1, 2, ?, 'x'), ('fresh-orphan', 'missing', 1, 2, ?, 'y')",
                (NOW - RETENTION_SECONDS - 1, NOW - RETENTION_SECONDS),
            )
            db.commit()
        self.assertEqual(self.prune(), (0, 1))
        self.assertEqual(self.sessions(), ["keep"])
        self.assertEqual(self.uses(), ["fresh-orphan", "use-keep"])

    def test_batch_size_ceiling_and_repeat_until_empty(self) -> None:
        self.add_session("a", NOW - RETENTION_SECONDS - 3)
        self.add_session("b", NOW - RETENTION_SECONDS - 2)
        with Session(self.engine) as db:
            self.assertEqual(prune_expired_sessions(db, NOW, 1), (1, 1))
            with self.assertRaises(ValueError):
                prune_expired_sessions(db, NOW, 501)
            with self.assertRaises(ValueError):
                prune_expired_sessions(db, NOW, 0)
        self.assertEqual(self.sessions(), ["b"])
        with patch("scripts.prune_auth_sessions.time.time", return_value=NOW):
            self.assertEqual(session_prune_cli(["--database", str(self.path), "--batch-size", "1"]), 0)
        self.assertEqual(self.sessions(), [])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            session_prune_cli(["--database", str(self.path), "--batch-size", "501"])
        self.assertEqual(raised.exception.code, 2)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as idempotency_raised:
            idempotency_prune_cli(["--database", str(self.path), "--batch-size", "501"])
        self.assertEqual(idempotency_raised.exception.code, 2)

    def test_wrong_schema_version_refuses_without_deleting(self) -> None:
        stale = self.path.with_name("stale.sqlite")
        engine = create_db_engine(f"sqlite:///{stale.as_posix()}")
        self.addCleanup(engine.dispose)
        with engine.begin() as db:
            db.exec_driver_sql("PRAGMA application_id = 0x4C4F4532")
        with patch.object(migrations, "CURRENT_VERSION", 5):
            self.assertEqual(migrations.migrate(engine), 5)
        with engine.begin() as db:
            db.exec_driver_sql(
                "INSERT INTO users (username, password_hash) VALUES ('owner', 'hash-keep')"
            )
            db.execute(
                text(
                    "INSERT INTO auth_sessions (id, user_id, refresh_digest, remember_me, created_at, issued_at, "
                    "last_activity_at, expires_at, revoked_at) "
                    "VALUES ('old', 1, :digest, 0, 1, 1, 1, :expires_at, 1)"
                ),
                {"digest": SECRET_DIGEST, "expires_at": 1},
            )
        with self.assertLogs("scripts.prune_auth_sessions", level="ERROR") as logs:
            self.assertEqual(session_prune_cli(["--database", str(stale)]), 1)
        with engine.connect() as db:
            self.assertEqual(db.execute(text("SELECT id FROM auth_sessions")).scalar_one(), "old")
            self.assertEqual(db.execute(text("PRAGMA user_version")).scalar_one(), 5)
        rendered = "\n".join(logs.output)
        self.assertIn("MigrationError", rendered)
        self.assertNotIn(SECRET_DIGEST, rendered)
        self.assertNotIn("hash-keep", rendered)

    def test_idempotency_prune_strips_payload_and_keeps_keys(self) -> None:
        with self.engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO create_idempotency "
                    "(user_id, operation, key, request_sha256, response_json, expires_at) VALUES "
                    "(1, 'tasks.create', 'expired-key', 'digest', '{\"id\":\"t\"}', :expired), "
                    "(1, 'tasks.create', 'live-key', 'digest-live', '{\"id\":\"live\"}', :live)"
                ),
                {"expired": 1_000, "live": 5_000},
            )
        with Session(self.engine) as db, patch("app.services.create_idempotency._now_us", return_value=1_000):
            self.assertEqual(prune_expired(db), 1)
        with self.engine.connect() as db:
            rows = {
                key: (fingerprint, body)
                for key, fingerprint, body in db.execute(
                    text("SELECT key, request_sha256, response_json FROM create_idempotency ORDER BY key")
                )
            }
        self.assertEqual(rows["expired-key"], (None, None))
        self.assertEqual(rows["live-key"], ("digest-live", '{"id":"live"}'))
        self.assertEqual([row[1] for row in self.users()], ["owner", "other"])

    def test_windows_prune_task_shape_allows_real_database_names(self) -> None:
        sources = {}
        for name in PRUNE_SCRIPTS:
            path = WINDOWS / name
            self.assertTrue(path.is_file(), name)
            sources[name] = path.read_text(encoding="utf-8")
        combined = "\n".join(sources.values())
        self.assertNotIn("Assert-BriefDatabase", combined)
        self.assertNotIn("lifeos.db", combined)
        self.assertNotIn("0x4C4F4532", combined)
        run = sources["run_prune_task.ps1"]
        self.assertLess(run.index("prune_auth_sessions"), run.index("prune_idempotency"))
        self.assertIn("require_current_schema", combined)
        self.assertIn("LeastPrivilege", sources["prune_task_common.ps1"])
        self.assertIn("<Enabled>false</Enabled>", sources["prune_task_common.ps1"])
        self.assertIn("[Parameter(Mandatory)][string]$DatabasePath", run)
        self.assertIn("[Parameter(Mandatory)][string]$LogDirectory", run)
        install = sources["install_prune_task.ps1"]
        self.assertIn("[switch]$Register", install)
        self.assertNotIn("Assert-BriefTimeZone", combined)


class StartupForeignKeyGateTests(unittest.TestCase):
    """Scheme C: startup and migrate --check do not full-scan data foreign keys."""

    def test_check_db_and_startup_do_not_call_foreign_key_check(self) -> None:
        from app.db.database import check_db
        from app.db.migrations import migrate, require_current_schema
        from app.db.safety import _verify_integrity
        from app.main import lifespan

        for gate in (check_db, require_current_schema, lifespan):
            self.assertNotIn("foreign_key_check", inspect.getsource(gate))
        self.assertIn("foreign_key_check", inspect.getsource(migrate))
        self.assertIn("foreign_key_check", inspect.getsource(_verify_integrity))
