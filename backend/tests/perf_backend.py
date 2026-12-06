"""Opt-in v15 benchmark. Run via tests/run_isolated.py tests.perf_backend."""

import json
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from tracemalloc import get_traced_memory, start, stop
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.orm import sessionmaker

from tests.access_tokens import issue_access_token
from app.db import history_v14, migrations
from app.db.database import create_db_engine
from app.db.safety import verify_database
from app.db.task_entities_v11 import epoch_microseconds
from app.main import create_app
from app.models import DailyPlanArrangement, Goal, GoalPlan, PlanPhase, PlanTask, ProjectPlan, Task, TaskTemplate
from app.schemas.recurrence import TemplateCreate
from app.services import core_api, history_relationships, recycle_bin, recurring_tasks
from app.services.daily_history import read_daily
from app.services.habit_rules import habit_write
from tests.run_isolated import APPLICATION_ID

FIRST = date(2021, 1, 1)
CREATED = datetime(2021, 1, 1, tzinfo=UTC) - timedelta(days=1)


def measure(engine, operation) -> tuple[dict, object]:
    """Median of three warmed runs, peak Python allocations in a separate run."""
    executions = []
    held_ms = []
    acquired = None

    def after_sql(conn, cursor, statement, parameters, context, many):
        nonlocal acquired
        executions.append(statement)
        if statement == "BEGIN IMMEDIATE":
            acquired = perf_counter()

    def committed(conn):
        nonlocal acquired
        if acquired is not None:
            held_ms.append((perf_counter() - acquired) * 1000)
            acquired = None

    operation()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    event.listen(engine, "after_cursor_execute", after_sql)
    event.listen(engine, "commit", committed)
    try:
        timings, counts = [], []
        for _ in range(3):
            executions.clear()
            before = perf_counter()
            result = operation()
            timings.append((perf_counter() - before) * 1000)
            counts.append(len(executions))
    finally:
        event.remove(engine, "after_cursor_execute", after_sql)
        event.remove(engine, "commit", committed)
    start()
    try:
        operation()
        peak = get_traced_memory()[1]
    finally:
        stop()
    return {"sql": median(counts), "ms": round(median(timings), 2), "peak_kib": round(peak / 1024, 1),
            "write_ms": round(median(held_ms), 2) if held_ms else None}, result


class BackendBenchmark(unittest.TestCase):
    def test_two_personal_history_sizes(self):
        # Freeze SQLite observations into the covered historical window as well
        # as the migration coverage. Otherwise today's trigger timestamps
        # would exclude the seeded rows from a replay of an old business day.
        clock = str(epoch_microseconds(CREATED))
        day = f"'{CREATED.date().isoformat()}'"
        observations = tuple(sql.replace(history_v14._CLOCK_US, clock).replace(history_v14._DAY_SQL, day)
                             for sql in history_v14._TRIGGERS)
        self.enterContext(patch.multiple(history_v14, _CLOCK_US=clock, _DAY_SQL=day, _TRIGGERS=observations))
        for years in (1, 4):
            with self.subTest(years=years), TemporaryDirectory(prefix="lifeos-perf-") as directory:
                path = Path(directory, "isolated.sqlite")
                engine = create_db_engine(f"sqlite:///{path.as_posix()}")
                try:
                    self.run_workload(engine, path, years)
                finally:
                    engine.dispose()

    def run_workload(self, engine, path, years):
        days, width = 365 * years, 8 * years
        final_day = FIRST + timedelta(days=days)
        end = datetime.combine(final_day, datetime.min.time(), UTC)
        with engine.begin() as db:
            db.exec_driver_sql(f"PRAGMA application_id={APPLICATION_ID}")
        with patch.object(migrations, "CURRENT_VERSION", 5):
            migrations.migrate(engine)
        with engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES (1,'benchmark','fixture')")
            db.exec_driver_sql("INSERT INTO habits VALUES ('habit',1,'Read',NULL,?)", (FIRST.isoformat(),))
            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('habit',?)",
                               [((FIRST + timedelta(days=n)).isoformat(),) for n in range(days)])
            db.exec_driver_sql("INSERT INTO history_snapshots VALUES (?,1,?,1,?,?)",
                               [(str(UUID(int=n + 1)), (FIRST + timedelta(days=n)).isoformat(),
                                 json.dumps({"record": {"date": (FIRST + timedelta(days=n)).isoformat(),
                                                         "habits": [], "plans": [], "tasks": []},
                                             "summary": dict.fromkeys(("habits", "plans", "tasks", "overall"),
                                                                      {"done": 0, "total": 0, "rate": 0})}),
                                 CREATED.isoformat()) for n in range(0, days, 30)])
        migrations.migrate(engine)
        sessions = sessionmaker(bind=engine)
        with sessions() as db, habit_write(db), patch.object(recurring_tasks, "utc_now", return_value=CREATED):
            template_id = recurring_tasks.build_create_template(
                db, 1, TemplateCreate(title="Daily", frequency="daily", anchor_date=FIRST.isoformat()),
            )["id"]
        # Keep seed generation separate from the measured operations.
        for year in range(years):
            with sessions() as db, habit_write(db):
                left = FIRST + timedelta(days=365 * year)
                recurring_tasks._generate(db, db.get(TaskTemplate, template_id), left, left + timedelta(days=364), CREATED)
        with sessions.begin() as db:
            for i in range(width):
                db.add_all((Goal(id=f"goal-{i:03}", name=f"Goal {i}", user_id=1),
                            ProjectPlan(id=f"plan-{i:03}", name=f"Plan {i}", user_id=1, kind="staged",
                                        start_date=FIRST.isoformat(), end_date=final_day.isoformat())))
            db.flush()
            for i in range(width):
                db.add(PlanPhase(id=f"phase-{i:03}", plan_id=f"plan-{i:03}", name="Phase",
                                 user_id=1, position=0, start_date=FIRST.isoformat(), end_date=final_day.isoformat()))
                for plan in (i, (i + 1) % width):
                    db.add(GoalPlan(goal_id=f"goal-{i:03}", plan_id=f"plan-{plan:03}", user_id=1))
            db.flush()
            for i in range(30 * years):
                task_id = f"task-{i:03}"
                db.add(Task(id=task_id, user_id=1, title=f"Task {i}", updated_at=CREATED, created_at=CREATED))
                db.flush()
                db.add(PlanTask(plan_id="plan-000", task_id=task_id, phase_id="phase-000", user_id=1))
                if i == 0:
                    for plan in range(1, width):
                        db.add(PlanTask(plan_id=f"plan-{plan:03}", task_id=task_id,
                                        phase_id=f"phase-{plan:03}", user_id=1))
            for i in range(days):
                db.add(DailyPlanArrangement(user_id=1, task_id="task-000", id=f"arr-{i:05}",
                                            arrangement_date=(FIRST + timedelta(days=i)).isoformat()))
        with patch("app.services.habit_rules.utc_now", return_value=end):
            for i in range(1, 16 * years):
                with sessions() as db:
                    recycle_bin.soft_delete(db, 1, "tasks", f"task-{i:03}")
        with engine.connect() as connection:
            counts = {table: connection.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one()
                      for table in ("goals", "project_plans", "plan_phases", "plan_tasks", "tasks",
                                    "daily_plan_arrangements", "habit_checkins", "task_occurrences",
                                    "history_snapshots", "audit_events")}
        print(f"DATA {years}y {json.dumps(counts)}", flush=True)

        def read(fn, *args, **kwargs):
            with sessions() as db:
                return fn(db, *args, **kwargs)

        day = final_day - timedelta(days=1)
        for label, op in (
            ("goal_list", lambda: read(core_api.list_resources, 1, "goals", limit=width, offset=0)),
            ("plan_list", lambda: read(core_api.list_resources, 1, "plans", limit=width, offset=0)),
            ("edges", lambda: read(history_relationships.list_edges, 1, "plans", "plan-000", "tasks")),
            ("recycle", lambda: read(recycle_bin.recycle_list, 1)),
            ("daily_history", lambda: read(read_daily, 1, day, end)),
            ("repeat_generation", lambda: recurring_tasks.generate_due_templates(sessions, end)),
        ):
            metrics, result = measure(engine, op)
            print(f"PERF {years}y {label} {json.dumps(metrics)}", flush=True)
            if label == "repeat_generation":
                self.assertEqual(result, 0)
            if label == "daily_history":
                self.assertEqual(len(result["planned_tasks"]), 2)
                self.assertEqual(len(result["arrangements"]), 1)
                self.assertEqual(len(result["task_paths"]["task-000"]), width)
        dates = iter(end + timedelta(days=index) for index in range(1, 6))
        fresh, count = measure(engine, lambda: recurring_tasks.generate_due_templates(sessions, next(dates)))
        self.assertEqual(count, 1)
        print(f"PERF {years}y fresh_generation {json.dumps(fresh)}", flush=True)
        with sessions.begin() as db:
            headers = {"Authorization": f"Bearer {issue_access_token(db, 1)}"}
        with patch.multiple("app.db.database", engine=engine, SessionLocal=sessions), TestClient(create_app()) as client:
            for label, route in (
                ("http_goals", f"goals?limit={width}"), ("http_edges", "plans/plan-000/tasks"),
                ("http_recycle", "recycle-bin"), ("http_history", f"daily-summary?date={day.isoformat()}"),
            ):
                stats, response = measure(engine, lambda: client.get(f"/api/v2/{route}", headers=headers))
                self.assertEqual(response.status_code, 200, response.text)
                print(f"PERF {years}y {label} {json.dumps(stats)}", flush=True)
        verify_database(path, migrations.CURRENT_VERSION)
