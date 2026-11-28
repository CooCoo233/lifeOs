"""B1-D launch guard and measurements around the existing isolated E2E fixture."""
import json
import os
import runpy
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import uvicorn

fixture = Path(__file__).with_name("database.py")
verify_fixture = runpy.run_path(str(fixture))
database = verify_fixture["database_path"]()
if os.environ.get("PYTHON_DOTENV_DISABLED") != "1" or "DASHSCOPE_API_KEY" in os.environ:
    raise SystemExit("B1-D requires dotenv disabled and no provider key in the test process.")
run = uvicorn.run


def guarded_run(app, **options):
    """Only listen after the offline checker verifies the actual isolated v9 file."""
    from sqlalchemy import event

    from app.db.database import engine
    from app.services import habit_rules
    from scripts.database_safety import main as safety

    verify_fixture["inspect_isolated_database"](database)
    if safety(["check", "--database", str(database), "--version", "9"]):
        raise SystemExit("B1-D database safety check failed.")
    if not engine.url.database or Path(engine.url.database).resolve() != database:
        raise SystemExit("B1-D application database differs from the checked fixture.")
    current: ContextVar[list[int] | None] = ContextVar("b1d_sql", default=None)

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
            await app(scope, receive, tracked)
        finally:
            current.reset(token)
            with database.with_name("b1d-sql.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps({
                    "method": scope["method"], "path": scope["path"], "status": status,
                    "sql": bucket[0], "ms": round(1000 * (perf_counter() - started), 2),
                }) + "\n")

    original_clock = habit_rules.utc_now

    def clock():
        path = database.with_name("b1d-tick")
        if not path.exists():
            return original_clock()
        return datetime.fromisoformat(path.read_text(encoding="ascii")).astimezone(UTC)

    with patch.object(habit_rules, "utc_now", clock):
        return run(measured, **options)


with patch.object(uvicorn, "run", guarded_run):
    runpy.run_path(str(fixture), run_name="__main__")
