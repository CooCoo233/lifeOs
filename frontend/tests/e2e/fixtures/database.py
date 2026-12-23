"""Create and reset only a runner-owned SQLite database for Playwright."""

import os
import json
import sqlite3
import sys
from contextlib import closing
from contextvars import ContextVar
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import NAMESPACE_URL, UUID, uuid5

FRONTEND = Path(__file__).resolve().parents[3]
# LIFEOS_E2E_BACKEND 指向外部 backend 目录时与 environment.ts 组合同一后端；否则用仓库自带 backend/。
_BACKEND_OVERRIDE = os.environ.get("LIFEOS_E2E_BACKEND", "").strip()
BACKEND = Path(_BACKEND_OVERRIDE).resolve() if _BACKEND_OVERRIDE else FRONTEND.parent / "backend"
ROOT = FRONTEND / ".e2e"
APPLICATION_ID = 0x4C4F4532
SCHEMA_VERSION = 22
BRIEF_SCENARIOS = {"pending", "unavailable", "ready", "single", "release", "live"}
WORK_DATE = date(2024, 11, 15)
USER_ID = 101
USERNAME = "lifeos-e2e"
OTHER_USER_ID = 102
OTHER_USERNAME = "lifeos-e2e-other"


def database_path(filename: str = "lifeos-e2e.sqlite") -> Path:
    """Reject paths outside the ignored E2E directory and linked files."""
    run = Path(os.environ["LIFEOS_E2E_RUN_DIR"])
    if (
        ROOT.resolve() != ROOT or not run.is_absolute() or run.resolve() != run
        or run.parent != ROOT or not run.name.startswith("run-") or not run.is_dir()
    ):
        raise SystemExit("Invalid E2E run directory. Start with npm run test:e2e.")
    database = run / filename
    if database.resolve() != database or (database.exists() and database.stat().st_nlink != 1):
        raise SystemExit("Linked E2E database paths are forbidden.")
    return database


def fixture_id(name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"lifeos/e2e/{name}"))


def seed() -> None:
    """Create the baseline once with the current schema's normal check-in source rules."""
    from app.core.security import hash_password
    from app.db.database import SessionLocal
    from app.models import Habit, HabitRuleVersion, Plan, User
    from app.services.habit_checkins import manual_checkin

    habit_ids = [fixture_id(f"habit-{index}") for index in range(3)]
    password_hash = hash_password(os.environ["LIFEOS_E2E_PASSWORD"])
    with SessionLocal.begin() as db:
        timestamp = datetime(2024, 10, 17, tzinfo=UTC)
        db.add(User(id=USER_ID, username=USERNAME, nickname="自动化验收", password_hash=password_hash,
                    created_at=timestamp, updated_at=timestamp))
        db.add(User(id=OTHER_USER_ID, username=OTHER_USERNAME, nickname="第二个验收账号", password_hash=password_hash,
                    created_at=timestamp, updated_at=timestamp))
        db.flush()
        for habit_id, name in zip(habit_ids, ("晨间阅读", "每日运动", "睡前整理"), strict=True):
            db.add(Habit(id=habit_id, user_id=USER_ID, name=name, note="固定验收数据", created_on=timestamp.date()))
        db.flush()
        for habit_id, name in zip(habit_ids, ("晨间阅读", "每日运动", "睡前整理"), strict=True):
            db.add(HabitRuleVersion(habit_id=habit_id, effective_from=timestamp.date(), status="active",
                                    name=name, note="固定验收数据", frequency_kind="daily"))
        db.flush()

        for offset in range(30):
            day = WORK_DATE - timedelta(days=offset)
            if offset:
                db.add(Plan(id=fixture_id(f"history-plan-{offset}"), user_id=USER_ID,
                            plan_date=day, title="历史计划", time="10:00", done=offset % 3 == 0))

        for index, (title, time, done) in enumerate((
            ("阅读资料", "09:00", True), ("整理笔记", "09:00", False),
            ("回顾目标", "15:30", False), ("准备明日安排", None, False),
        )):
            db.add(Plan(id=fixture_id(f"plan-{index}"), user_id=USER_ID, plan_date=WORK_DATE,
                        title=title, time=time, done=done))


    with SessionLocal() as db:
        for offset in range(30):
            day = WORK_DATE - timedelta(days=offset)
            recorded_at = datetime(day.year, day.month, day.day, 2, tzinfo=UTC)
            with patch("app.services.habit_rules.utc_now", return_value=recorded_at):
                for habit_id, completed in zip(
                    habit_ids, (offset < 7 or offset % 2 == 0, offset % 3 == 0, offset % 4 == 2), strict=True,
                ):
                    if completed:
                        # 新建打卡记录：expected_revision=0；更新已有记录须读服务端实际 revision。
                        manual_checkin(db, USER_ID, habit_id, day, True, expected_revision=0)


def inspect_isolated_database(database: Path, *, report_preferences: bool = False, verify_integrity: bool = False) -> None:
    """Check the test marker and schema before reset or read-only verification."""
    with database.open("rb") as stream:
        header = stream.read(100)
    if (len(header) != 100 or header[:16] != b"SQLite format 3\x00"
            or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID):
        raise SystemExit("Invalid isolated SQLite version or marker in the file header.")
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise SystemExit("Refusing to use a database without the LifeOS E2E marker.")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise SystemExit(f"Expected an isolated SQLite v{SCHEMA_VERSION} database.")
        if verify_integrity:
            connection.execute("PRAGMA foreign_keys = ON")
            if (connection.execute("PRAGMA foreign_keys").fetchone() != (1,)
                    or connection.execute("PRAGMA foreign_key_check").fetchone() is not None
                    or connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]):
                raise SystemExit("The isolated database failed its integrity checks.")
        if report_preferences:
            rows = connection.execute(
                "SELECT user_id, week_start, updated_at FROM user_preferences ORDER BY user_id"
            ).fetchall()
            print(json.dumps({"version": version, "rows": rows}))


def copy_fixture(source: Path, target: Path) -> None:
    """Restore all tables and triggers without bypassing current-schema protections."""
    inspect_isolated_database(source)
    with (closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as original,
          closing(sqlite3.connect(f"{target.as_uri()}?mode=rw", uri=True)) as destination):
        original.backup(destination)


def measure_requests(app, engine, output: Path):
    """Capture per-request SQL counts for the Habit joint regression."""
    from sqlalchemy import event

    current: ContextVar[list[int] | None] = ContextVar("e2e_sql", default=None)

    @event.listens_for(engine, "before_cursor_execute")
    def count_sql(*_args):
        bucket = current.get()
        if bucket is not None:
            bucket[0] += 1

    async def measured(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        bucket, started, status = [0], perf_counter(), 0
        token = current.set(bucket)

        async def tracked(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            return await app(scope, receive, tracked)
        finally:
            current.reset(token)
            with output.open("a", encoding="utf-8") as log:
                log.write(json.dumps({
                    "method": scope["method"], "path": scope["path"], "status": status,
                    "sql": bucket[0], "ms": round(1000 * (perf_counter() - started), 2),
                }) + "\n")

    return measured


def install_brief_fixture(app, directory: Path):
    """Use test knowledge and an in-process ranker for fixed scenarios only."""
    from time import monotonic, sleep
    from unittest.mock import patch

    from app.services.daily_brief import DailyBriefService, utc_now
    from app.services.daily_brief_sources import BriefProviders, ProviderUnavailable, get_brief_providers
    from tests.test_daily_brief import FakeKnowledge, FakeRanker, material

    def scenario() -> str:
        path = directory / "brief-scenario"
        return path.read_text(encoding="ascii") if path.exists() else ""

    class HeldRanker(FakeRanker):
        def rank(self, candidates, *, timeout_seconds):
            deadline = monotonic() + timeout_seconds
            while not (directory / "brief-release").exists():
                if monotonic() >= deadline:
                    raise ProviderUnavailable
                sleep(0.025)
            return super().rank(candidates, timeout_seconds=timeout_seconds)

    def clock():
        mode = scenario()
        if mode == "pending":
            return datetime(2026, 11, 15, 21, 59, tzinfo=UTC)
        days = {"unavailable": 16, "ready": 17, "single": 18}
        if mode in days:
            return datetime(2026, 11, days[mode], 2, tzinfo=UTC)
        return utc_now()

    def providers():
        mode = scenario()
        if mode == "ready":
            return BriefProviders(FakeKnowledge(*(material(number) for number in range(1, 5))), HeldRanker())
        if mode == "single":
            return BriefProviders(FakeKnowledge(material(5, title="唯一合格知识", summary="单条知识正文", content="单条知识正文")))
        return BriefProviders()

    app.dependency_overrides[get_brief_providers] = providers
    return patch("app.routers.daily_brief.DailyBriefService", side_effect=lambda sources: DailyBriefService(sources, clock=clock))


def idempotency_probe(database: Path, action: str, key: str) -> None:
    """Arrange expiry or an insert failure for a test-owned Tasks key."""
    parsed = UUID(key)
    if parsed.version != 4 or str(parsed) != key:
        raise SystemExit("Expected a canonical UUIDv4 for the E2E probe.")
    inspect_isolated_database(database)
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)) as connection, connection:
        if action == "expire":
            changed = connection.execute(
                "UPDATE create_idempotency SET expires_at = 0 WHERE user_id = ? AND operation = 'tasks.create' AND key = ?",
                (USER_ID, key),
            ).rowcount
            if changed != 1:
                raise SystemExit("Expected exactly one committed E2E key to expire.")
        elif action == "fail-insert":
            # SQLite trigger DDL cannot bind values. The key was checked as a canonical UUID.
            connection.execute(f"""
                CREATE TRIGGER e2e_fail_idempotency_insert BEFORE INSERT ON create_idempotency
                WHEN NEW.user_id = {USER_ID} AND NEW.operation = 'tasks.create' AND NEW.key = '{key}'
                BEGIN SELECT RAISE(ABORT, 'E2E injected idempotency insert failure'); END
            """)
        else:
            connection.execute("DROP TRIGGER e2e_fail_idempotency_insert")


def main() -> None:
    probes = {"expire", "fail-insert", "allow-insert"}
    args = sys.argv[1:]
    if not (
        (len(args) == 1 and args[0] in {"serve", "reset", "inspect-preferences"})
        or (len(args) == 2 and (args[0] in probes or args[0] == "habit-date"
                               or (args[0] == "brief-scenario" and args[1] in BRIEF_SCENARIOS)))
    ):
        raise SystemExit("Use the Playwright runner to invoke an E2E database operation.")
    mode = sys.argv[1]
    database = database_path()
    baseline = database_path("baseline.sqlite")
    secret = os.environ["LIFEOS_E2E_SECRET"]
    if (len(secret) < 32 or len(os.environ["LIFEOS_E2E_PASSWORD"]) < 24
            or os.environ.get("PYTHON_DOTENV_DISABLED") != "1" or "DASHSCOPE_API_KEY" in os.environ):
        raise SystemExit("Missing isolated E2E environment.")
    if mode in probes:
        idempotency_probe(database, mode, args[1])
        return
    if mode == "habit-date":
        inspect_isolated_database(database)
        day = date.fromisoformat(args[1])
        if day.isoformat() != args[1]:
            raise SystemExit("Expected an ISO fixture date.")
        target = database.parent / "habit-day"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(day.isoformat(), encoding="ascii")
        temporary.replace(target)
        return
    if mode == "brief-scenario":
        inspect_isolated_database(database)
        name = "brief-release" if args[1] == "release" else "brief-scenario"
        target = database.parent / name
        temporary = target.with_suffix(".tmp")
        temporary.write_text(args[1], encoding="ascii")
        temporary.replace(target)
        return

    if mode != "serve":
        inspect_isolated_database(database, report_preferences=mode == "inspect-preferences")
        if mode == "reset":
            copy_fixture(baseline, database)
        return

    with database.open("xb"):
        pass
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")

    # Override inherited development settings before importing any application modules.
    os.environ.update(DATABASE_URL=f"sqlite:///{database.as_posix()}", SECRET_KEY=secret,
                      ACCESS_TOKEN_EXPIRE_MINUTES="30", LIFEOS_ENV="test",
                      AUTH_TRUSTED_ORIGINS="http://127.0.0.1:4179")
    sys.path.insert(0, str(BACKEND))

    from app.db.database import engine

    if not engine.url.database or Path(engine.url.database).resolve() != database:
        raise SystemExit("The application database does not match the isolated E2E file.")

    import uvicorn

    from app.db.migrations import CURRENT_VERSION, migrate, require_current_schema
    from app.main import app

    if CURRENT_VERSION != SCHEMA_VERSION:
        raise SystemExit(f"The E2E baseline expects v{SCHEMA_VERSION}; review it for v{CURRENT_VERSION}.")
    migrate(engine)
    require_current_schema(engine)
    inspect_isolated_database(database, verify_integrity=True)
    seed()
    with baseline.open("xb"):
        pass
    copy_fixture(database, baseline)
    inspect_isolated_database(baseline, verify_integrity=True)
    print(f"E2E startup verified: {database.name}; user_version={SCHEMA_VERSION}; "
          f"application_id=0x{APPLICATION_ID:08X}; foreign keys and integrity OK.", flush=True)

    def habit_clock():
        instant = database.parent / "b1d-tick"
        if instant.exists():
            return datetime.fromisoformat(instant.read_text(encoding="ascii")).astimezone(UTC)
        tick = database.parent / "habit-day"
        day = date.fromisoformat(tick.read_text(encoding="ascii")) if tick.exists() else WORK_DATE
        return datetime(day.year, day.month, day.day, 2, tzinfo=UTC)

    with install_brief_fixture(app, database.parent), patch("app.services.habit_rules.utc_now", habit_clock):
        measured = measure_requests(app, engine, database.with_name("b1d-sql.jsonl"))
        uvicorn.run(measured, host="127.0.0.1", port=8079, access_log=False)


if __name__ == "__main__":
    main()
