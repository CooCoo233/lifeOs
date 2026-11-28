"""Exercise the Daily Brief CLI only against marked test databases."""

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from sqlalchemy import select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.db.database import create_db_engine
from app.db.migrations import CURRENT_VERSION, require_current_schema
from app.models import DailyBrief, DailyBriefItem
from app.services.daily_brief import DailyBriefService
from app.services.daily_brief_sources import BriefProviders, KnowledgeMaterial, ProviderUnavailable
from scripts import collect_daily_brief as cli
from tests.run_isolated import prepare_fixture, verify_fixture
from tests.test_daily_brief import NOW, FakeKnowledge, material

_BACKEND = Path(__file__).resolve().parents[1]
_SECRET = "synthetic-runner-secret"
_CHILD = """
import _sqlite3, os, runpy, sqlite3, sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from tests.run_isolated import guard_sqlite, isolated_connect, verify_fixture

root = Path(sys.argv[1]).resolve()
db = root / "isolated # runner.sqlite"
assert root.name.startswith("lifeos-runner-") and db.is_file()
assert sys.argv[3:5] == ["--database", str(db)]
with patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{db.as_posix()}"}):
    sys.addaudithook(lambda event, args: guard_sqlite(event, args, root))
    sqlite3.connect = sqlite3.dbapi2.connect = _sqlite3.connect = isolated_connect
    from app.db.database import create_db_engine
    from app.services.daily_brief_sources import JsonKnowledgePool
    from sqlalchemy.engine import URL

    engine = create_db_engine(URL.create("sqlite", database=str(db)))
    try:
        verify_fixture(engine, db)
    finally:
        engine.dispose()

    blocked = sys.argv[2] == "wait"
    sys.argv = ["collect_daily_brief", *sys.argv[3:]]
    read = JsonKnowledgePool.read_approved
    def wait_for_parent(pool, day):
        (root / "started").touch()
        deadline = monotonic() + 15
        while not (root / "release").exists() and monotonic() < deadline:
            sleep(0.02)
        if not (root / "release").exists():
            raise RuntimeError("Timed out waiting for test")
        return read(pool, day)

    def clock():
        return datetime(2026, 11, 15, 22, tzinfo=UTC)

    with (patch("app.core.business_time.utc_now", clock),
          patch.object(JsonKnowledgePool, "read_approved", wait_for_parent if blocked else read),
          patch("app.services.daily_brief_sources.QwenRankingProvider") as qwen,
          patch("http.client.HTTPSConnection") as http):
        try:
            runpy.run_module("scripts.collect_daily_brief", run_name="__main__")
        finally:
            qwen.assert_not_called()
            http.assert_not_called()
"""


class DailyBriefRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="lifeos-runner-"))).resolve()
        # Spaces and URI metacharacters must still identify the same file.
        self.path = self.root / "isolated # runner.sqlite"
        self.engine = create_db_engine(URL.create("sqlite", database=str(self.path)))
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path)
        self.assertEqual(self.engine.url.database, str(self.path))
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), CURRENT_VERSION)
            self.assertEqual(db.exec_driver_sql("PRAGMA application_id").scalar_one(), 0x4C4F4532)
        self.addCleanup(self.verify_database)

        self.pool = self.root / "approved.json"
        self.write_pool(material(1), material(2, category="数学与逻辑"), material(3, category="地理与宇宙"))
        self.now = NOW
        self.enterContext(patch.object(cli, "utc_now", side_effect=lambda: self.now))
        self.enterContext(patch.dict(os.environ, {
            "DAILY_BRIEF_KNOWLEDGE_PATH": str(self.pool),
            "DASHSCOPE_API_KEY": _SECRET,
        }))
        self.transport = self.enterContext(patch("http.client.HTTPSConnection"))
        self.addCleanup(self.transport.assert_not_called)

    def verify_database(self) -> None:
        verify_fixture(self.engine, self.path)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").scalar_one(), "ok")
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])

    def write_pool(self, *items: KnowledgeMaterial) -> None:
        self.pool.write_text(json.dumps([entry.model_dump(mode="json") for entry in items]), encoding="utf-8")

    def run_cli(self, *flags: str, database: Path | None = None) -> tuple[int, dict]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main(["--database", str(database or self.path), "--format", "json", *flags])
        raw = output.getvalue()
        self.assertEqual(len(raw.splitlines()), 1)
        self.assertNotIn(_SECRET, raw)
        data = json.loads(raw)
        self.assertTrue({
            "schema_version", "event_id", "brief_date", "trigger_source", "started_at", "finished_at",
            "outcome", "sorting_mode", "published_item_count", "duration_ms", "failure_category",
        } <= data.keys())
        self.assertEqual(data["timezone"], "Asia/Shanghai")
        self.assertGreaterEqual(data["duration_ms"], 0)
        return code, data

    def assert_result(self, code: int, outcome: str, *flags: str, **options) -> dict:
        exit_code, data = self.run_cli(*flags, **options)
        self.assertEqual((exit_code, data["outcome"]), (code, outcome), data["failure_category"])
        return data

    def test_local_publish_and_duplicate_do_not_construct_ranker_or_read_key(self) -> None:
        with (patch("app.services.daily_brief_sources.QwenRankingProvider") as qwen,
              patch("app.services.daily_brief_sources.os.getenv", wraps=os.getenv) as getenv):
            published = self.assert_result(0, "published", "--ranking", "local")
            duplicate = self.assert_result(0, "already_published")
        qwen.assert_not_called()
        self.assertNotIn("DASHSCOPE_API_KEY", [call.args[0] for call in getenv.call_args_list])
        self.assertNotEqual(published["event_id"], duplicate["event_id"])
        self.assertEqual((published["sorting_mode"], published["published_item_count"]), ("local", 3))
        self.assertEqual(duplicate["published_item_count"], 0)
        with Session(self.engine) as db:
            items = db.scalars(select(DailyBriefItem).order_by(DailyBriefItem.display_order)).all()
            self.assertEqual([item.content for item in items], ["原始正文"] * 3)
            self.assertEqual({item.material_id for item in items}, {"test-1", "test-2", "test-3"})
            self.assertEqual(len(db.scalars(select(DailyBrief)).all()), 1)

    def test_check_and_status_are_read_only_and_never_request_network(self) -> None:
        status = self.assert_result(0, "status", "--status")
        self.assertEqual((status["status"], status["unavailable_reason"]), ("unavailable", "not_collected"))
        self.assertTrue(status["manual_retry_available"])
        with patch("app.services.daily_brief_sources.QwenRankingProvider") as ranker:
            check = self.assert_result(0, "check_ok", "--check", "--ranking", "configured")
            self.assertTrue(check["ranker_enabled"])
            ranker.return_value.rank.assert_not_called()
        with Session(self.engine) as db:
            self.assertEqual(db.scalars(select(DailyBrief)).all(), [])

    def test_missing_database_or_pool_is_configuration_error_without_claim(self) -> None:
        absent = self.root / "absent.sqlite"
        self.assertEqual(self.assert_result(3, "configuration_error", database=absent)["failure_category"], "database_path")
        self.assertFalse(absent.exists())
        with patch("app.services.daily_brief_sources.os.getenv", return_value=None):
            self.assertEqual(self.assert_result(3, "configuration_error")["failure_category"],
                             "knowledge_not_configured")
            self.assert_result(0, "status", "--status")
        with patch.dict(os.environ, DAILY_BRIEF_KNOWLEDGE_PATH=str(self.root / "missing-pool.json")):
            self.assertEqual(self.assert_result(3, "configuration_error", "--check")["failure_category"],
                             "knowledge_unreadable")
        with Session(self.engine) as db:
            self.assertEqual(db.scalars(select(DailyBrief)).all(), [])

    def test_no_material_exits_four_then_consumed_slot_skips(self) -> None:
        self.write_pool()
        self.assertEqual(self.assert_result(4, "unavailable")["failure_category"], "no_material")
        self.assert_result(0, "slot_used")
        self.assert_result(4, "unavailable", "--trigger", "manual")
        self.assert_result(0, "slot_used", "--trigger", "manual")

    def test_local_ranker_excludes_previous_seven_shanghai_days(self) -> None:
        self.assert_result(0, "published")
        self.now += timedelta(days=7)
        self.assert_result(4, "unavailable")
        self.now += timedelta(days=1)
        self.assert_result(0, "published")
        with Session(self.engine) as db:
            rows = db.scalars(select(DailyBrief).order_by(DailyBrief.brief_date)).all()
            self.assertEqual([row.status for row in rows], ["published", "failed", "published"])

    def test_configured_ranking_reports_model_and_local_fill(self) -> None:
        with patch("app.services.daily_brief_sources.QwenRankingProvider") as ranker:
            ranker.return_value.rank.return_value = ["test-2"]
            data = self.assert_result(0, "published", "--ranking", "configured")
        ranker.return_value.rank.assert_called_once()
        self.assertEqual((data["sorting_mode"], data["published_item_count"]), ("qwen_then_local", 3))
        with Session(self.engine) as db:
            items = db.scalars(select(DailyBriefItem).order_by(DailyBriefItem.display_order)).all()
            self.assertEqual(items[0].material_id, "test-2")

    def test_shanghai_boundary_catch_up_next_day_and_dst_offset(self) -> None:
        # The same UTC instant is in different civil days in Los Angeles and Shanghai.
        west = timezone(timedelta(hours=-8))
        self.now = (NOW - timedelta(seconds=1)).astimezone(west)
        self.assertEqual(self.assert_result(0, "before_window")["brief_date"], "2026-11-16")
        self.now = NOW.astimezone(west)
        self.assert_result(0, "status", "--status")
        self.assertEqual(self.assert_result(0, "check_ok", "--check")["brief_date"], "2026-11-16")
        self.now = (NOW + timedelta(days=1, hours=8)).astimezone(west)
        self.assertEqual(self.assert_result(0, "published")["brief_date"], "2026-11-17")
        # Repeat the boundary at a time when the western timezone observes daylight time.
        summer = timezone(timedelta(hours=-7))
        self.now = datetime(2027, 7, 1, 21, 59, 59, tzinfo=UTC).astimezone(summer)
        self.assert_result(0, "before_window")
        self.now = datetime(2027, 7, 1, 22, tzinfo=UTC).astimezone(summer)
        self.assertEqual(self.assert_result(0, "published")["brief_date"], "2027-07-02")
        with Session(self.engine) as db:
            self.assertEqual([row.brief_date.isoformat() for row in db.scalars(select(DailyBrief).order_by(DailyBrief.brief_date))],
                             ["2026-11-17", "2027-07-02"])

    def test_cross_midnight_does_not_publish_late(self) -> None:
        self.now += timedelta(hours=18, seconds=-1)

        def slow_read(*_):
            self.now += timedelta(seconds=2)
            return (material(1),)

        with patch("app.services.daily_brief_sources.JsonKnowledgePool.read_approved", slow_read):
            self.assertEqual(self.assert_result(4, "date_changed")["brief_date"], "2026-11-16")
        self.assertEqual(self.assert_result(0, "before_window")["brief_date"], "2026-11-17")
        with Session(self.engine) as db:
            self.assertEqual(db.scalars(select(DailyBriefItem)).all(), [])

    def test_crashed_claim_keeps_slot_and_other_slot_can_recover(self) -> None:
        service = DailyBriefService(BriefProviders(FakeKnowledge(material(1))), clock=lambda: self.now)
        with Session(self.engine) as db:
            service._claim(db, "scheduled")
        self.assert_result(0, "lease_busy")
        self.assert_result(0, "lease_busy", "--trigger", "manual")
        self.now += timedelta(seconds=30)
        self.assertEqual(self.assert_result(0, "status", "--status")["unavailable_reason"], "attempt_expired")
        self.assert_result(0, "slot_used")
        self.assert_result(0, "published", "--trigger", "manual")
        with Session(self.engine) as db:
            brief = db.scalars(select(DailyBrief)).one()
            self.assertEqual(brief.scheduled_attempted_at, NOW.replace(tzinfo=None))
            self.assertEqual(brief.manual_attempted_at, self.now.replace(tzinfo=None))

    def test_database_failure_rolls_back_and_logs_no_raw_error(self) -> None:
        def inject_after_schema_check(engine) -> None:
            require_current_schema(engine)
            with self.engine.begin() as db:
                db.exec_driver_sql(f"""CREATE TRIGGER injected_runner_error BEFORE UPDATE ON daily_briefs
                    WHEN NEW.status = 'published' BEGIN SELECT RAISE(ABORT, '{_SECRET}'); END""")

        with patch.object(cli, "require_current_schema", side_effect=inject_after_schema_check):
            self.assertEqual(self.assert_result(5, "database_error")["failure_category"], "database_operation")
        with Session(self.engine) as db:
            self.assertEqual(db.scalars(select(DailyBriefItem)).all(), [])
            self.assertEqual(db.scalars(select(DailyBrief)).one().status, "collecting")

    def test_unexpected_failure_and_untrusted_provider_reason_are_sanitized(self) -> None:
        with patch.object(DailyBriefService, "execute", side_effect=RuntimeError(_SECRET)):
            self.assertEqual(self.assert_result(6, "unexpected_error")["failure_category"], "unexpected")
        with (patch("app.services.daily_brief_sources.QwenRankingProvider") as qwen,
              self.assertLogs("app.services.daily_brief", level="WARNING") as logs):
            qwen.return_value.rank.side_effect = ProviderUnavailable(_SECRET)
            published = self.assert_result(0, "published", "--ranking", "configured")
        self.assertEqual((published["sorting_mode"], published["failure_category"]), ("local", "provider_unavailable"))
        self.assertNotIn(_SECRET, " ".join(logs.output))

    def child(self, *flags: str, block: bool = False) -> subprocess.Popen:
        env = os.environ.copy()
        env.update(PYTHONPATH=str(_BACKEND), DAILY_BRIEF_KNOWLEDGE_PATH=str(self.pool))
        return subprocess.Popen([sys.executable, "-B", "-c", _CHILD, str(self.root),
                                 "wait" if block else "normal", "--database", str(self.path), "--format", "json",
                                 *flags], cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8")

    def child_result(self, process: subprocess.Popen, code: int, outcome: str) -> None:
        try:
            stdout, stderr = process.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        self.assertNotIn(_SECRET, stdout + stderr)
        self.assertEqual(process.returncode, code, stderr)
        self.assertEqual(json.loads(stdout)["outcome"], outcome)

    def test_two_real_runners_and_manual_compete_on_one_database_without_fastapi(self) -> None:
        with self.child(block=True) as first:
            try:
                deadline = monotonic() + 10
                while not (self.root / "started").exists() and first.poll() is None and monotonic() < deadline:
                    sleep(0.02)
                self.assertTrue((self.root / "started").exists())
                with self.child() as second:
                    self.child_result(second, 0, "lease_busy")
                with self.child("--trigger", "manual") as manual:
                    self.child_result(manual, 0, "lease_busy")
            finally:
                (self.root / "release").touch()
            self.child_result(first, 0, "published")
        with self.child("--status") as status:
            self.child_result(status, 0, "status")
        with Session(self.engine) as db:
            brief = db.scalars(select(DailyBrief)).one()
            self.assertIsNone(brief.manual_attempted_at)
            self.assertEqual(len(db.scalars(select(DailyBriefItem)).all()), 3)
