"""Create and reset only a runner-owned SQLite database for Playwright."""

import os
import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

FRONTEND = Path(__file__).resolve().parents[3]
BACKEND = FRONTEND.parent / "backend"
ROOT = FRONTEND / ".e2e"
APPLICATION_ID = 0x4C4F4532
SCHEMA_VERSION = 5
WORK_DATE = date(2024, 11, 15)
USER_ID = 101
USERNAME = "lifeos-e2e"
OTHER_USER_ID = 102
OTHER_USERNAME = "lifeos-e2e-other"


def database_path() -> Path:
    """Reject paths outside the ignored E2E directory and linked files."""
    run = Path(os.environ["LIFEOS_E2E_RUN_DIR"])
    if (
        ROOT.resolve() != ROOT or not run.is_absolute() or run.resolve() != run
        or run.parent != ROOT or not run.name.startswith("run-") or not run.is_dir()
    ):
        raise SystemExit("Invalid E2E run directory. Start with npm run test:e2e.")
    database = run / "lifeos-e2e.sqlite"
    if database.resolve() != database or (database.exists() and database.stat().st_nlink != 1):
        raise SystemExit("Linked E2E database paths are forbidden.")
    return database


def fixture_id(name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"lifeos/e2e/{name}"))


def seed() -> None:
    """Restore deterministic business records through the existing ORM."""
    from sqlalchemy import delete

    from app.core.security import hash_password
    from app.db.database import SessionLocal
    from app.models import Habit, HabitCheckin, HistorySnapshot, Plan, Task, User, UserPreference

    habit_ids = [fixture_id(f"habit-{index}") for index in range(3)]
    password_hash = hash_password(os.environ["LIFEOS_E2E_PASSWORD"])
    with SessionLocal.begin() as db:
        for model in (UserPreference, HistorySnapshot, Task, HabitCheckin, Plan, Habit, User):
            db.execute(delete(model))

        timestamp = datetime(2024, 10, 17, tzinfo=UTC)
        db.add(User(id=USER_ID, username=USERNAME, nickname="自动化验收", password_hash=password_hash,
                    created_at=timestamp, updated_at=timestamp))
        db.add(User(id=OTHER_USER_ID, username=OTHER_USERNAME, nickname="第二个验收账号", password_hash=password_hash,
                    created_at=timestamp, updated_at=timestamp))
        db.flush()
        for habit_id, name in zip(habit_ids, ("晨间阅读", "每日运动", "睡前整理"), strict=True):
            db.add(Habit(id=habit_id, user_id=USER_ID, name=name, note="固定验收数据", created_on=timestamp.date()))
        db.flush()

        for offset in range(30):
            day = WORK_DATE - timedelta(days=offset)
            for habit_id, completed in zip(
                habit_ids, (offset < 7 or offset % 2 == 0, offset % 3 == 0, offset % 4 == 2), strict=True,
            ):
                if completed:
                    db.add(HabitCheckin(habit_id=habit_id, checkin_date=day))
            if offset:
                db.add(Plan(id=fixture_id(f"history-plan-{offset}"), user_id=USER_ID,
                            plan_date=day, title="历史计划", time="10:00", done=offset % 3 == 0))

        for index, (title, time, done) in enumerate((
            ("阅读资料", "09:00", True), ("整理笔记", "09:00", False),
            ("回顾目标", "15:30", False), ("准备明日安排", None, False),
        )):
            db.add(Plan(id=fixture_id(f"plan-{index}"), user_id=USER_ID, plan_date=WORK_DATE,
                        title=title, time=time, done=done))


def inspect_isolated_database(database: Path, *, report_preferences: bool = False) -> None:
    """Check the test marker and schema before reset or read-only verification."""
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise SystemExit("Refusing to use a database without the LifeOS E2E marker.")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise SystemExit(f"Expected an isolated SQLite v{SCHEMA_VERSION} database.")
        if report_preferences:
            rows = connection.execute(
                "SELECT user_id, week_start, updated_at FROM user_preferences ORDER BY user_id"
            ).fetchall()
            print(json.dumps({"version": version, "rows": rows}))


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"serve", "reset", "inspect-preferences"}:
        raise SystemExit("Usage: database.py serve|reset|inspect-preferences (via the Playwright runner)")
    mode = sys.argv[1]
    database = database_path()
    secret = os.environ["LIFEOS_E2E_SECRET"]
    if len(secret) < 32 or len(os.environ["LIFEOS_E2E_PASSWORD"]) < 24:
        raise SystemExit("Missing runner-generated E2E credentials.")

    if mode == "serve":
        with database.open("xb"):
            pass
        with closing(sqlite3.connect(database)) as connection:
            connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    else:
        inspect_isolated_database(database, report_preferences=mode == "inspect-preferences")
        if mode == "inspect-preferences":
            return

    # Override inherited development settings before importing any application modules.
    os.environ.update(DATABASE_URL=f"sqlite:///{database.as_posix()}", SECRET_KEY=secret,
                      ACCESS_TOKEN_EXPIRE_MINUTES="30", LIFEOS_ENV="test",
                      AUTH_TRUSTED_ORIGINS="http://127.0.0.1:4179")
    sys.path.insert(0, str(BACKEND))

    from app.db.database import engine

    if not engine.url.database or Path(engine.url.database).resolve() != database:
        raise SystemExit("The application database does not match the isolated E2E file.")

    if mode == "serve":
        import uvicorn

        from app.db.migrations import migrate
        from app.main import app

        # The exclusive create above is the only entry to this test migration.
        migrate(engine)
        inspect_isolated_database(database)
        seed()
        uvicorn.run(app, host="127.0.0.1", port=8079, access_log=False)
    else:
        seed()


if __name__ == "__main__":
    main()
