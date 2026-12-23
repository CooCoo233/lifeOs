"""Start the current API against an exclusively owned v22 Playwright database."""
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[4]
MARKER = 0x4C4F4532
SCHEMA_VERSION = 22
# 与 environment.ts / database.py 一致：可用 LIFEOS_E2E_BACKEND 指向外部 backend 目录。
_BACKEND_OVERRIDE = os.environ.get("LIFEOS_E2E_BACKEND", "").strip()
BACKEND = Path(_BACKEND_OVERRIDE).resolve() if _BACKEND_OVERRIDE else ROOT / "backend"


def seed_write(build, db, *args):
    from app.services.habit_rules import habit_write

    with habit_write(db):
        return build(db, *args)


def history_fixture() -> None:
    """F3-D data is seeded only after the runner has verified its private database."""
    from app.db.database import SessionLocal
    from app.schemas.auth import RegisterRequest
    from app.schemas.core_api import GoalCreate, PlanCreate
    from app.schemas.history_v14 import ArrangementCreate
    from app.schemas.task_v2 import TaskCreateV2, TaskEditV2
    from app.services import auth, core_api, habit_rules, history_relationships, history_snapshots, recycle_bin, task_v2
    from app.services.habit_audit import record_event

    now = datetime.fromisoformat(os.environ["LIFEOS_V14_NOW"])
    day = habit_rules.business_day(now)
    yesterday = day - timedelta(days=1)
    with SessionLocal() as db:
        password = os.environ["LIFEOS_V14_PASSWORD"]
        for account in ("f3-a", "f3-b"):
            auth.register_user(db, RegisterRequest(username=account, nickname=account,
                                                  password=password, confirm_password=password))
        owner = db.connection().exec_driver_sql("SELECT id FROM users WHERE username = 'f3-a'").scalar_one()
        db.rollback()
        seed_write(core_api.build_create, db, owner, "goals", GoalCreate(name="独立目标", start_date=day.isoformat()))
        plans = [seed_write(core_api.build_create, db, owner, "plans", PlanCreate(name=f"长期计划{suffix}", kind="staged",
                                                               start_date=day.isoformat()))["id"]
                 for suffix in ("甲", "乙")]
        source = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="冻结原名", due=day.isoformat()))
        shared = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="历史共享任务", scheduled_date=day.isoformat()))
        seed_write(history_relationships.build_create_arrangement, db, owner, ArrangementCreate(
            task_id=shared.id, arrangement_date=day.isoformat(), time="10:30",
        ))
        for plan in plans:
            history_relationships.change_edge(db, owner, "plans", plan, "tasks", shared.id, linked=True)
        history_snapshots.create_snapshot(db, owner, day, 3)
        task_v2.edit(db, owner, source.id, TaskEditV2(expected_revision=source.revision, title="已改名的冻结源"))
        late = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="昨日安排今天完成", scheduled_date=yesterday.isoformat()))
        with habit_rules.habit_write(db):
            record_event(db, owner, "entity.observe", "task", late.id, yesterday, now - timedelta(days=1), None,
                         {"revision": late.revision, "title":late.title, "scheduled_date":yesterday.isoformat(),
                          "life":"not_started", "outcome":"open"}, {})
        fresh = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="保留期任务"))
        blocked = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="引用阻塞任务"))
        race = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="竞争回收任务"))
        history_relationships.change_edge(db, owner, "plans", plans[0], "tasks", blocked.id, linked=True)
        recycle_bin.soft_delete(db, owner, "tasks", fresh.id)
        with patch("app.services.habit_rules.utc_now", return_value=now - timedelta(days=31)):
            for task in (blocked, source, race):
                recycle_bin.soft_delete(db, owner, "tasks", task.id)


def execution_fixture() -> None:
    """Start F3-C with existing records without opening production create controls."""
    from app.db.database import SessionLocal
    from app.schemas.habit import HabitCreate
    from app.schemas.history_v14 import ArrangementCreate
    from app.schemas.recurrence import TemplateCreate, TemplateEdit
    from app.schemas.task_v2 import TaskCreateV2
    from app.services import habit_linkage, habit_rules, history_relationships, recurring_tasks, task_v2

    now = datetime.fromisoformat(os.environ["LIFEOS_V14_NOW"])
    today = habit_rules.business_day(now)
    tomorrow = today + timedelta(days=1)
    with SessionLocal() as db:
        owner = db.connection().exec_driver_sql("SELECT id FROM users WHERE username = 'f3-a'").scalar_one()
        db.rollback()
        shared = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="双来源安排", scheduled_date=today.isoformat()))
        seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="仅到期事项", due=today.isoformat()))
        early = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="提前完成任务"))
        for task, day, time in ((shared, today, "09:00"), (shared, tomorrow, "10:00"), (early, tomorrow, "11:00")):
            seed_write(history_relationships.build_create_arrangement, db, owner, ArrangementCreate(
                task_id=task.id, arrangement_date=day.isoformat(), time=time,
            ))
        habit_linkage.task_completion_action(db, owner, early.id, "complete", str(uuid4()), early.revision, [])
        with habit_rules.habit_write(db):
            habit = habit_rules.create_habit(db, owner, HabitCreate(
                name="联动习惯", status="active", frequency_kind="daily",
            ))
        for title in ("联动任务甲", "联动任务乙"):
            task = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title=title))
            habit_linkage.change_relation(db, owner, "task", task.id, habit.id, linked=True)
        for title, frequency, anchor in (
            ("月末模板", "monthly", "2024-01-31"), ("闰日模板", "yearly", "2024-02-29"),
        ):
            seed_write(recurring_tasks.build_create_template, db, owner, TemplateCreate(title=title, frequency=frequency, anchor_date=anchor))
        with patch("app.services.recurring_tasks.utc_now", return_value=now - timedelta(days=3)):
            paused = seed_write(recurring_tasks.build_create_template, db, owner, TemplateCreate(
                title="暂停间隔模板", frequency="daily", anchor_date=(today - timedelta(days=3)).isoformat(),
            ))
        with patch("app.services.recurring_tasks.utc_now", return_value=now - timedelta(days=2)):
            recurring_tasks.edit_template(db, owner, paused["id"], TemplateEdit(
                scope="future", expected_revision=paused["revision"], state="paused",
            ))


def core_fixture(engine, migrations) -> None:
    """Prepare deterministic business records only in the runner-owned database."""
    from app.core.security import hash_password
    from app.db.database import SessionLocal
    from app.db.task_actions import apply_task_action
    from app.models import Task
    from app.schemas.core_api import CoreAction, GoalCreate, MilestoneCreate, PhaseCreate, PlanCreate
    from app.schemas.task_v2 import TaskCreateV2, TaskLifeAction
    from app.services import core_api, history_relationships, task_v2
    from app.services.habit_rules import habit_write

    password = hash_password(os.environ["LIFEOS_V14_PASSWORD"])
    upgrade_v10 = migrations._MIGRATIONS[10]
    upgrade_v11 = migrations._MIGRATIONS[11]

    def migrate_fixture_accounts(connection):
        connection.exec_driver_sql(
            "INSERT INTO users (username,nickname,password_hash) VALUES (?,?,?)",
            ("f3-a", "F3 账号 A", password),
        )
        connection.exec_driver_sql(
            "INSERT INTO users (username,nickname,password_hash) VALUES (?,?,?)",
            ("f3-b", "F3 账号 B", password),
        )
        upgrade_v10(connection)

    def migrate_legacy_fixture(connection):
        owner = connection.exec_driver_sql("SELECT id FROM users WHERE username = 'f3-a'").scalar_one()
        connection.exec_driver_sql(
            """INSERT INTO tasks (id,user_id,title,status,priority,created_at,updated_at)
               VALUES (?,?,?,'done','medium',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""",
            ("f3-legacy-task", owner, "旧完成任务"),
        )
        upgrade_v11(connection)

    with patch.dict(migrations._MIGRATIONS, {10: migrate_fixture_accounts, 11: migrate_legacy_fixture}):
        migrations.migrate(engine)

    with SessionLocal() as db:
        owner = db.connection().exec_driver_sql(
            "SELECT id FROM users WHERE username = 'f3-a'",
        ).scalar_one()
        db.rollback()
        start = "2025-01-01"
        goal = seed_write(core_api.build_create, db, owner, "goals", GoalCreate(name="共享目标", start_date=start))
        seed_write(core_api.build_create, db, owner, "goals", GoalCreate(name="独立目标", start_date=start))
        milestone = seed_write(core_api.build_create, db, owner, "milestones",
                                    MilestoneCreate(name="成果检查点"), goal["id"])
        shared = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="共享任务"))
        for suffix in ("甲", "乙"):
            plan = seed_write(core_api.build_create, db, owner, "plans",
                                   PlanCreate(name=f"长期计划{suffix}", kind="staged", start_date=start))
            phase = seed_write(core_api.build_create, db, owner, "phases", PhaseCreate(name=f"阶段{suffix}", start_date=start), plan["id"])
            if suffix == "甲":
                seed_write(core_api.build_create, db, owner, "phases", PhaseCreate(name="阶段甲二", start_date=start), plan["id"])
                history_relationships.change_edge(db, owner, "milestones", milestone["id"],
                                                  "plans", plan["id"], linked=True)
            history_relationships.change_edge(db, owner, "goals", goal["id"], "plans", plan["id"], linked=True)
            history_relationships.change_edge(db, owner, "plans", plan["id"], "tasks", shared.id,
                                              linked=True, phase_id=phase["id"])

        history_relationships.change_edge(db, owner, "goals", goal["id"], "tasks", shared.id, linked=True)
        core_api.command(db, owner, "goals", goal["id"], CoreAction(
            action="start", expected_revision=1, operation_id=uuid4(),
        ))
        for status, title in (
            ("not_started", "未开始夹具"), ("in_progress", "进行中夹具"), ("completed", "已完成夹具"),
            ("skipped", "已跳过夹具"), ("on_hold", "已暂停夹具"), ("archived", "已归档夹具"),
        ):
            task = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title=title))
            revision = task.revision
            if status in ("in_progress", "completed", "skipped", "archived"):
                core_api.command(db, owner, "tasks", task.id, TaskLifeAction(
                    action="start", expected_revision=revision, operation_id=uuid4(),
                ))
                revision += 1
            if status in ("completed", "skipped", "archived"):
                with habit_write(db):
                    row = db.get(Task, task.id)
                    apply_task_action(db, row, "skip" if status == "skipped" else "complete",
                                      operation_id=str(uuid4()), expected_revision=revision)
                revision += 1
            if status in ("on_hold", "archived"):
                core_api.command(db, owner, "tasks", task.id, TaskLifeAction(
                    action="hold" if status == "on_hold" else "archive",
                    expected_revision=revision, operation_id=uuid4(),
                ))


def workflow_fixture() -> None:
    """Connect the historical and execution fixture records into one workflow."""
    from sqlalchemy import select
    from app.db.database import SessionLocal
    from app.models import Goal, Habit, ProjectPlan, Task, User
    from app.schemas.core_api import PhaseCreate
    from app.schemas.history_v14 import ArrangementCreate
    from app.schemas.recurrence import GenerateOccurrences, TemplateCreate
    from app.schemas.task_v2 import TaskCreateV2, TaskLifeAction
    from app.services import core_api, habit_linkage, habit_rules, history_relationships, history_snapshots, recurring_tasks, task_v2
    from app.services.habit_audit import record_event

    now = datetime.fromisoformat(os.environ["LIFEOS_V14_NOW"])
    today = habit_rules.business_day(now)
    yesterday = today - timedelta(days=1)
    with SessionLocal() as db:
        owner = db.scalar(select(User.id).where(User.username == "f3-a"))
        goal = db.scalar(select(Goal.id).where(Goal.user_id == owner, Goal.name == "独立目标"))
        habit = db.scalar(select(Habit.id).where(Habit.user_id == owner, Habit.name == "联动习惯"))
        shared = db.scalar(select(Task.id).where(Task.user_id == owner, Task.title == "历史共享任务"))
        plans = db.execute(select(ProjectPlan.id, ProjectPlan.name).where(ProjectPlan.user_id == owner)).all()
        db.rollback()
        for plan, name in plans:
            phase = seed_write(core_api.build_create, db, owner, "phases", PhaseCreate(
                name="联合阶段" + name[-1], start_date=habit_rules.business_day().isoformat(),
            ), plan)
            history_relationships.change_edge(db, owner, "goals", goal, "plans", plan, linked=True)
            history_relationships.change_edge(db, owner, "plans", plan, "tasks", shared,
                                              linked=True, phase_id=phase["id"], expected_phase_id=None)
        habit_linkage.change_relation(db, owner, "task", shared, habit, linked=True)
        # Generate yesterday's instance before its business day closes in the historical projection.
        with patch("app.services.recurring_tasks.utc_now", return_value=now - timedelta(days=1)):
            template = seed_write(recurring_tasks.build_create_template, db, owner, TemplateCreate(
                title="联合周期实例", frequency="weekly", anchor_date=yesterday.isoformat(),
            ))
            generated = seed_write(recurring_tasks.build_generate_occurrences, db, owner, template["id"], GenerateOccurrences(
                start_date=yesterday.isoformat(), end_date=yesterday.isoformat(),
            ))
        task_id = generated["occurrences"][0]["task_id"]
        with habit_rules.habit_write(db):
            occurrence = db.get(Task, task_id)
            record_event(db, owner, "entity.observe", "task", task_id, yesterday, now - timedelta(days=1), None,
                         {"revision": occurrence.revision, "title": occurrence.title, "scheduled_date": yesterday.isoformat(),
                          "life": "not_started", "outcome": "open"}, {})
        seed_write(history_relationships.build_create_arrangement, db, owner, ArrangementCreate(
            task_id=task_id,
            arrangement_date=(today + timedelta(days=1)).isoformat(),
        ))
        seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="显式重放任务"))
        if os.environ.get("LIFEOS_F3_D1_DEFAULT") == "1":
            incompatible = seed_write(task_v2.build_create, db, owner, TaskCreateV2(title="旧快照无法投影", due=yesterday.isoformat()))
            core_api.command(db, owner, "tasks", incompatible.id, TaskLifeAction(
                action="hold", expected_revision=incompatible.revision, operation_id=uuid4(),
            ))
            history_snapshots.create_snapshot(db, owner, yesterday, 3)


def main() -> None:
    candidate = Path(os.environ["LIFEOS_V14_DIRECTORY"])
    parent = ROOT / "frontend" / ".e2e"
    if (not candidate.name.startswith("run-v14-") or candidate.parent != parent
            or candidate.resolve(strict=True) != candidate or parent.resolve(strict=True) != parent
            or any(entry.name != "playwright-cache" or not entry.is_dir() or entry.resolve() != entry
                   for entry in candidate.iterdir())):
        raise SystemExit("The v14 fixture requires a fresh runner-owned directory.")
    if os.environ.get("PYTHON_DOTENV_DISABLED") != "1" or "DASHSCOPE_API_KEY" in os.environ:
        raise SystemExit("Unsafe v14 fixture environment.")
    secret = os.environ["LIFEOS_V14_SECRET"]
    if len(secret) != 64:
        raise SystemExit("Missing isolated credentials.")
    database = candidate / "lifeos-v22.sqlite"
    with database.open("xb"):
        pass
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(f"PRAGMA application_id = {MARKER}")
    os.environ.update(
        DATABASE_URL=f"sqlite:///{database.as_posix()}",
        SECRET_KEY=secret, LIFEOS_ENV="test",
        ACCESS_TOKEN_EXPIRE_MINUTES="30", AUTH_TRUSTED_ORIGINS="http://127.0.0.1:4188",
    )
    sys.path.insert(0, str(BACKEND))
    from app.db.database import engine
    from app.db import migrations

    if (not engine.url.database or database.is_symlink() or database.stat().st_nlink != 1
            or not Path(engine.url.database).samefile(database)):
        raise SystemExit("The engine does not point to the isolated current-schema fixture.")
    if migrations.CURRENT_VERSION != SCHEMA_VERSION:
        raise SystemExit(f"The E2E baseline expects v{SCHEMA_VERSION}; review it for v{migrations.CURRENT_VERSION}.")
    if os.environ.get("VITE_LIFEOS_F3_MODE") in {"core", "read"}:
        workflow = os.environ.get("LIFEOS_F3_WORKFLOW_FIXTURES") == "1"
        if workflow or os.environ.get("LIFEOS_F3_HISTORY_FIXTURES") == "1":
            from app.db import history_v14
            from app.db.task_entities_v11 import epoch_microseconds
            now = datetime.fromisoformat(os.environ["LIFEOS_V14_NOW"])
            with patch.object(history_v14, "_CLOCK_US", str(epoch_microseconds(now - timedelta(days=2)))):
                migrations.migrate(engine)
            history_fixture()
        else:
            core_fixture(engine, migrations)
        if workflow or os.environ.get("LIFEOS_F3_EXECUTION_FIXTURES") == "1":
            execution_fixture()
        if workflow:
            workflow_fixture()
    else:
        migrations.migrate(engine)
    migrations.require_current_schema(engine)
    with database.open("rb") as stream:
        header = stream.read(100)
    if (header[:16] != b"SQLite format 3\0" or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
            or int.from_bytes(header[68:72], "big") != MARKER):
        raise SystemExit("Invalid current-schema fixture header.")
    with engine.connect() as connection:
        if (connection.exec_driver_sql("PRAGMA user_version").scalar_one() != SCHEMA_VERSION
                or connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1
                or connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None
                or connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok"):
            raise SystemExit("The isolated database failed its integrity checks.")
    import uvicorn
    from app.main import app

    print(f"Verified isolated SQLite v{SCHEMA_VERSION}, application_id=0x{MARKER:08X}, foreign keys and integrity.", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8088, access_log=False)


if __name__ == "__main__":
    main()
