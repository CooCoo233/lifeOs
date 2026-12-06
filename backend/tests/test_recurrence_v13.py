"""Slot math, isolated recurring Task APIs, preservation, and migration rollback."""

import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from tests.test_history_recycle_v14 import restore_body

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from tests.access_tokens import issue_access_token
from app.db import migrations
from app.db.database import create_db_engine
from app.db.safety import verify_database
from app.main import create_app
from app.models import AuditEvent, DailyPlanArrangement, PlanTask, ProjectPlan, Task, TaskOccurrence, User
from app.routers.recurrence import _generate_daily
from app.services.habit_rules import business_day
from app.services.recurrence_calendar import recurrence_slot
from app.services import recurring_tasks
from app.services.recurring_tasks import generate_due_templates
from tests.run_isolated import APPLICATION_ID, prepare_fixture


NOW = datetime(2032, 1, 1, 3, tzinfo=UTC)
BASE = "/api/v2/task-templates"


class CalendarTests(unittest.TestCase):
    def test_daily_weekly_and_shanghai_midnight(self) -> None:
        anchor = date(2024, 12, 25)
        before = business_day(datetime(2024, 12, 31, 15, 59, 59, tzinfo=UTC))
        after = business_day(datetime(2024, 12, 31, 16, tzinfo=UTC))
        self.assertEqual((before, after), (date(2024, 12, 31), date(2025, 1, 1)))
        self.assertEqual(recurrence_slot("daily", anchor, after).key, "daily:2025-01-01")
        weekly = recurrence_slot("weekly", anchor, before)
        self.assertEqual((weekly.key, weekly.day, weekly.start, weekly.end),
                         ("weekly:2025-W01", after, date(2024, 12, 30), date(2025, 1, 5)))

    def test_month_end_uses_each_original_anchor(self) -> None:
        for day in (28, 29, 30, 31):
            anchor = date(2023, 1, day)
            dates = [recurrence_slot("monthly", anchor, date(2023, month, 1)).day for month in range(1, 6)]
            self.assertEqual([item.day for item in dates], [day, 28, day, min(day, 30), day])
            self.assertEqual(recurrence_slot("monthly", anchor, date(2024, 2, 1)).day.day, min(29, day))

    def test_leap_year_rule_restores_leap_day(self) -> None:
        anchor = date(2024, 2, 29)
        slots = [recurrence_slot("yearly", anchor, date(year, 1, 1)) for year in (2024, 2025, 2100, 2104)]
        self.assertEqual([slot.day for slot in slots], [anchor, date(2025, 2, 28), date(2100, 2, 28),
                                                       date(2104, 2, 29)])
        self.assertEqual([slot.key for slot in slots], ["yearly:2024", "yearly:2025", "yearly:2100", "yearly:2104"])


class RecurrenceSchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def test_daily_driver_runs_once_per_shanghai_day(self) -> None:
        later = datetime(2032, 1, 1, 16, tzinfo=UTC)
        sleep = AsyncMock(side_effect=[None, None, None, asyncio.CancelledError()])
        with (patch("app.routers.recurrence.asyncio.sleep", new=sleep),
              patch("app.routers.recurrence.utc_now", side_effect=[NOW, NOW, later]),
              patch("app.routers.recurrence.run_in_threadpool", new_callable=AsyncMock) as run):
            with self.assertRaises(asyncio.CancelledError):
                await _generate_daily()
            self.assertEqual([call.args[-1] for call in run.await_args_list], [NOW, later])


class RecurrenceApiTests(unittest.TestCase):
    def setUp(self) -> None:
        workspace = self.enterContext(TemporaryDirectory(prefix="lifeos-v13-"))
        self.path = Path(workspace, "test.sqlite").resolve()
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path)
        self.sessions = sessionmaker(bind=self.engine)
        with self.sessions.begin() as db:
            users = [User(username=name, password_hash="fixture") for name in ("first", "second")]
            db.add_all(users)
            db.flush()
            self.user_id, self.other_id = (user.id for user in users)
            self.owner, self.other = [{"Authorization": f"Bearer {issue_access_token(db, uid)}"}
                                      for uid in (self.user_id, self.other_id)]
        self.clock = self.enterContext(patch("app.services.recurring_tasks.utc_now", return_value=NOW))
        self.habit_clock = self.enterContext(patch("app.services.habit_rules.utc_now", return_value=NOW))
        self.enterContext(patch.multiple("app.db.database", engine=self.engine, SessionLocal=self.sessions))
        self.client = self.enterContext(TestClient(create_app()))

    def set_day(self, day: int) -> None:
        self.clock.return_value = self.habit_clock.return_value = datetime(2032, 1, day, 3, tzinfo=UTC)

    def test_automatic_generation_rolls_back_one_template_and_retries_the_same_day(self):
        flaky = self.create(title="Retry this template")["id"]
        healthy = self.create(title="Independent template")["id"]
        self.set_day(2)
        original = recurring_tasks._generate

        def failing_generation(db, template, *args):
            result = original(db, template, *args)
            if template.id == flaky:
                raise RuntimeError("fixture failure after insert")
            return result

        def todays_templates():
            with self.sessions() as db:
                return sorted(db.scalars(select(TaskOccurrence.template_id).join(
                    Task, Task.id == TaskOccurrence.task_id,
                ).where(Task.scheduled_date == "2032-01-02")))

        with (patch.object(recurring_tasks, "_generate", side_effect=failing_generation),
              self.assertLogs(recurring_tasks.__name__, level="WARNING") as logs,
              self.assertRaises(recurring_tasks.RecurrenceBatchError)):
            generate_due_templates(self.sessions, self.clock.return_value)
        self.assertNotIn("fixture failure", str(logs.output))
        self.assertEqual(todays_templates(), [healthy])
        self.assertEqual(generate_due_templates(self.sessions, self.clock.return_value), 1)
        self.assertEqual(todays_templates(), sorted([flaky, healthy]))
        self.assertEqual(generate_due_templates(self.sessions, self.clock.return_value), 0)

    def create(self, **fields) -> dict:
        payload = {"title": "Original", "frequency": "daily", "anchor_date": "2032-01-01", **fields}
        response = self.client.post(BASE, json=payload, headers=self.owner)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def generate(self, template: dict, start: str, end: str | None = None) -> dict:
        result = self.client.post(f"{BASE}/{template['id']}/occurrences", headers=self.owner,
                                  json={"start_date": start, "end_date": end or start})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def occurrences(self, template: dict) -> list[dict]:
        response = self.client.get(f"{BASE}/{template['id']}/occurrences", headers=self.owner)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def edit(self, template: dict, **fields):
        return self.client.patch(f"{BASE}/{template['id']}", headers=self.owner,
                                 json={"scope": "future", "expected_revision": template["revision"], **fields})

    def action(self, occurrence: dict, action: str, **payload) -> dict:
        response = self.client.post(f"/api/v2/tasks/{occurrence['task_id']}/actions", headers=self.owner,
                                    json={"action": action, "expected_revision": occurrence["revision"],
                                          "operation_id": str(uuid4()), **payload})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_creation_read_only_and_automatic_shanghai_generation(self) -> None:
        item = self.create(anchor_date="2032-01-02")
        self.assertEqual(self.occurrences(item), [])
        self.assertEqual(generate_due_templates(self.sessions, datetime(2032, 1, 1, 15, 59, 59, tzinfo=UTC)), 0)
        boundary = datetime(2032, 1, 1, 16, tzinfo=UTC)
        self.assertEqual(generate_due_templates(self.sessions, boundary), 1)
        self.assertEqual(generate_due_templates(self.sessions, boundary), 0)
        row = self.occurrences(item)[0]
        self.assertEqual((row["scheduled_date"], row["due"], row["slot_key"]),
                         ("2032-01-02", None, "daily:2032-01-02"))
        self.assertEqual(self.generate(item, "2032-01-02")["occurrences"], [row])
        self.assertEqual(self.client.get(BASE, headers=self.other).json(), [])
        for method, path in (("GET", f"{BASE}/{item['id']}/occurrences"),
                             ("POST", f"{BASE}/{item['id']}/occurrences"),
                             ("DELETE", f"{BASE}/{item['id']}")):
            self.assertEqual(self.client.request(method, path, headers=self.other).status_code, 404)

    def test_concurrent_retries_create_one_task_and_keep_slot_after_soft_delete(self) -> None:
        item = self.create(anchor_date="2032-01-02")
        gate = Barrier(2)

        def generate():
            gate.wait(timeout=5)
            return self.generate(item, "2032-01-02")

        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(generate) for _ in range(2)]
            results = [call.result(timeout=20) for call in calls]
        self.assertEqual(sum(len(item["created_task_ids"]) for item in results), 1)
        self.assertEqual(results[0]["occurrences"], results[1]["occurrences"])
        task_id = results[0]["occurrences"][0]["task_id"]
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}", headers=self.owner).status_code, 204)
        again = self.generate(item, "2032-01-02")
        self.assertEqual(again["created_task_ids"], [])
        self.assertEqual(again["occurrences"][0]["task_id"], task_id)
        self.assertIsNotNone(again["occurrences"][0]["deleted_at"])
        restore = f"/api/v2/recycle-bin/tasks/{task_id}/restore"
        command = restore_body(self.client, self.owner, f"tasks/{task_id}")
        self.set_day(3)
        self.assertEqual(self.client.post(restore, headers=self.other, json=command).status_code, 404)
        self.assertEqual(self.client.post(restore, headers=self.owner, json=command).status_code, 204)
        self.assertIsNone(self.occurrences(item)[0]["deleted_at"])
        self.action(self.occurrences(item)[0], "skip")
        self.assertEqual(self.client.delete(f"/api/v2/tasks/{task_id}", headers=self.owner).status_code, 204)
        command = restore_body(self.client, self.owner, f"tasks/{task_id}")
        self.assertEqual(self.client.post(restore, headers=self.owner, json=command).status_code, 204)
        self.assertEqual(self.occurrences(item)[0]["outcome"], "skipped")
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Task)), 1)
            self.assertEqual(set(db.scalars(select(AuditEvent.event_type).where(AuditEvent.subject_key == task_id))),
                             {"entity.create", "task.soft-delete", "task.restore-from-trash", "task.skip"})

    def test_pause_resume_archive_and_template_restore_preserve_instances(self) -> None:
        item = self.create()
        first = self.occurrences(item)[0]
        self.set_day(2)
        paused = self.edit(item, state="paused").json()
        self.assertEqual(paused["state"], "paused")
        self.assertEqual(self.generate(paused, "2032-01-02", "2032-01-04")["occurrences"], [])
        self.set_day(4)
        resumed = self.edit(paused, state="active").json()
        self.assertEqual(len(self.generate(resumed, "2032-01-02", "2032-01-05")["created_task_ids"]), 1)
        self.assertEqual([row["scheduled_date"] for row in self.occurrences(item)], ["2032-01-01", "2032-01-05"])
        archived = self.edit(resumed, state="archived").json()
        self.assertEqual(archived["state"], "archived")
        self.assertEqual(self.generate(archived, "2032-01-06")["occurrences"], [])
        self.assertEqual(self.client.delete(f"{BASE}/{item['id']}", headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(BASE, headers=self.owner).json(), [])
        self.assertEqual(self.occurrences(item)[0], first)
        path = f"/api/v2/recycle-bin/task-templates/{item['id']}/restore"
        command = restore_body(self.client, self.owner, f"task-templates/{item['id']}")
        self.assertEqual(self.client.post(path, headers=self.other, json=command).status_code, 404)
        self.assertEqual(self.client.post(path, headers=self.owner, json=command).status_code, 204)
        restored = self.client.get(BASE, headers=self.owner).json()[0]
        self.assertEqual(restored["state"], "archived")
        active = self.edit(restored, state="active").json()
        self.assertEqual([x["scheduled_date"] for x in self.generate(active, "2032-01-05", "2032-01-06")["occurrences"]],
                         ["2032-01-05", "2032-01-06"])

    def test_scoped_batch_edits_protect_states_overrides_and_reopened_history(self) -> None:
        item = self.create()
        self.generate(item, "2032-01-02", "2032-01-10")
        rows = {row["scheduled_date"]: row for row in self.occurrences(item)}
        custom, active, hold, archived, skipped, completed, reopened, eligible, removed = (
            rows[f"2032-01-{day:02d}"] for day in range(2, 11)
        )
        self.assertEqual(self.client.patch(f"/api/tasks/{custom['task_id']}", headers=self.owner,
                                           json={"title": "Local title"}).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/tasks/{active['task_id']}", headers=self.owner,
                                           json={"status": "doing"}).status_code, 200)
        with self.sessions.begin() as db:
            db.get(Task, hold["task_id"]).life = "on_hold"
            db.get(Task, archived["task_id"]).life = "archived"
        self.action(skipped, "skip")
        self.action(completed, "complete", selected_habit_ids=[])
        action = self.action(reopened, "complete", selected_habit_ids=[])
        self.action({**reopened, "revision": action["task_revision"]}, "reopen", target_completion_id=action["event_id"])
        self.assertEqual(self.client.delete(f"/api/tasks/{removed['task_id']}", headers=self.owner).status_code, 204)
        result = self.edit(item, scope="current_and_generated_unfinished",
                           boundary_task_id=custom["task_id"], title="Changed")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["modified_task_ids"], [eligible["task_id"]])
        self.assertEqual(result.json()["preserved_count"], 9)
        after = {row["task_id"]: row for row in self.occurrences(item)}
        self.assertEqual(after[custom["task_id"]]["title"], "Local title")
        self.assertTrue(after[custom["task_id"]]["instance_overridden"])
        self.assertEqual(after[reopened["task_id"]]["rule_snapshot"]["title"], "Original")
        self.assertEqual(after[eligible["task_id"]]["rule_snapshot"]["title"], "Changed")
        self.assertEqual(self.edit(item, title="Stale").status_code, 409)

    def test_single_edit_keeps_nominal_identity_and_frequency_change_has_boundary(self) -> None:
        item = self.create(frequency="monthly", anchor_date="2032-01-31")
        row = self.generate(item, "2032-01-31")["occurrences"][0]
        single = self.edit(item, scope="current", boundary_task_id=row["task_id"], scheduled_date="2032-02-03")
        self.assertEqual(single.status_code, 200, single.text)
        single = single.json()["occurrence"]
        self.assertEqual((single["scheduled_date"], single["rule_snapshot"]["slot_date"], single["slot_key"]),
                         ("2032-02-03", "2032-01-31", "monthly:2032-01"))
        changed = self.edit(item, frequency="daily")
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["effective_on"], "2032-02-01")
        generated = self.generate(changed.json()["template"], "2032-01-30", "2032-02-02")["occurrences"]
        self.assertEqual([occ["slot_key"] for occ in generated], ["monthly:2032-01", "daily:2032-02-01", "daily:2032-02-02"])
        self.assertEqual(generated[0]["task_id"], row["task_id"])
        self.assertEqual(generated[0]["rule_snapshot"]["anchor_date"], "2032-01-31")

    def test_occurrence_participates_in_task_habit_plan_arrangement_and_snapshot(self) -> None:
        item = self.create()
        task = self.occurrences(item)[0]
        task_id = task["task_id"]
        habit_response = self.client.post("/api/habits", headers=self.owner, json={"name": "Habit"})
        self.assertEqual(habit_response.status_code, 201)
        habit_id = habit_response.json()["id"]
        self.assertEqual(self.client.put(f"/api/v2/tasks/{task_id}/habits/{habit_id}",
                                         headers=self.owner).status_code, 204)
        with self.sessions.begin() as db:
            plan = ProjectPlan(user_id=self.user_id, name="Plan", kind="staged", start_date="2032-01-01")
            db.add(plan)
            db.flush()
            db.add_all([PlanTask(user_id=self.user_id, task_id=task_id, plan_id=plan.id),
                        DailyPlanArrangement(user_id=self.user_id, task_id=task_id, arrangement_date="2032-01-01")])
        done = self.action(task, "complete", selected_habit_ids=[habit_id])
        self.assertEqual(done["habit_results"][0]["status"], "generated")
        with patch("app.services.history_snapshots.datetime", wraps=datetime) as snapshot_clock:
            snapshot_clock.now.return_value = NOW
            frozen = self.client.post("/api/v2/history/snapshots", headers=self.owner, json={"date": "2032-01-01"})
        self.assertEqual(frozen.status_code, 201, frozen.text)
        self.assertEqual(frozen.json()["record"]["tasks"][0]["id"], task_id)
        self.assertEqual(frozen.json()["record"]["completions"][0]["event_id"], done["event_id"])
        undo = self.action({**task, "revision": done["task_revision"]}, "reopen", target_completion_id=done["event_id"],
                           undo_habit_ids=[habit_id])
        self.assertEqual(undo["habit_results"][0]["status"], "reverted")
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(PlanTask)), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(DailyPlanArrangement)), 1)
            self.assertEqual(db.get(AuditEvent, undo["event_id"]).related_event_id, done["event_id"])
        self.assertEqual(self.client.get("/api/v2/history/snapshots/2032-01-01", headers=self.owner).json(), frozen.json())

    def test_sql_constraints_reject_duplicate_slots_and_preserve_identity(self) -> None:
        item = self.create()
        occurrence = self.occurrences(item)[0]
        with self.sessions.begin() as db:
            other, own = [Task(user_id=uid, title="Independent", created_at=NOW, updated_at=NOW)
                          for uid in (self.other_id, self.user_id)]
            db.add_all([other, own])
            db.flush()
            other_id, own_id = other.id, own.id
        statements = (
            ("INSERT INTO task_occurrences (task_id,user_id,template_id,slot_key,template_revision,rule_snapshot)"
             " SELECT ?,user_id,template_id,slot_key,template_revision,rule_snapshot FROM task_occurrences", (own_id,)),
            ("UPDATE task_occurrences SET task_id=?", (other_id,)),
            ("DELETE FROM task_occurrences", ()),
            ("UPDATE task_template_revisions SET effective_on='2032-01-02'", ()),
            ("DELETE FROM task_templates", ()),
        )
        for sql, params in statements:
            with self.subTest(sql=sql), self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(sql, params)
        self.assertEqual(self.occurrences(item), [occurrence])
        verify_database(self.path, migrations.CURRENT_VERSION)


class RecurrenceMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 13))

    def test_v13_adds_tables_without_rewriting_v12_rows_or_schema(self) -> None:
        root = self.enterContext(TemporaryDirectory(prefix="lifeos-v13-reconcile-"))
        path = Path(root, "sample.sqlite")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        with engine.begin() as db:
            db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")
        with patch.object(migrations, "CURRENT_VERSION", 5):
            migrations.migrate(engine)
        with engine.begin() as db:
            db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES (1,'owner','fixture'),(2,'other','fixture')")
            db.exec_driver_sql("INSERT INTO plans(id,user_id,plan_date,title) VALUES (?,?,'2024-01-01','Same')",
                               [(f"p{i}", 1 + i % 2) for i in range(49)])
            db.exec_driver_sql("""INSERT INTO tasks (id,user_id,title,status,created_at,updated_at)
                VALUES ('t1',1,'Same','doing',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP),
                       ('t2',2,'Same','done',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
            db.exec_driver_sql("INSERT INTO habits VALUES (?,?,'Habit',NULL,'2024-01-01')",
                               [(f"h{i}", 1 + i % 2) for i in range(9)])
            db.exec_driver_sql("INSERT INTO habit_checkins VALUES (?,?)",
                               [(f"h{i % 9}", f"2024-01-{1 + i // 9:02}") for i in range(66)])
        with patch.object(migrations, "CURRENT_VERSION", 12):
            migrations.migrate(engine)
        with engine.begin() as db:
            db.exec_driver_sql("INSERT INTO habit_plan_links VALUES ('h0','p0',1)")
            objects = db.exec_driver_sql("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY name").all()
            tables = [name for kind, name, _, _ in objects if kind == "table" and not name.startswith("sqlite_")]
            rows = {table: db.exec_driver_sql(f'SELECT * FROM "{table}" ORDER BY 1,2').all() for table in tables}
        self.assertEqual(migrations.migrate(engine), 13)
        verify_database(path, 13)
        with engine.connect() as db:
            self.assertEqual([row for row in db.exec_driver_sql(
                "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY name",
            ) if row.tbl_name in tables], [row for row in objects if row.tbl_name in tables])
            for table, original in rows.items():
                self.assertEqual(db.exec_driver_sql(f'SELECT * FROM "{table}" ORDER BY 1,2').all(), original)
            for table in ("task_templates", "task_template_revisions", "task_occurrences"):
                self.assertEqual(db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one(), 0)

    def test_all_prior_versions_upgrade_and_fail_atomically(self) -> None:
        for version in (0, 5, 9, 10, 11, 12):
            with self.subTest(version=version), TemporaryDirectory(prefix="lifeos-v13-upgrade-") as work:
                path = Path(work, "db.sqlite")
                engine = create_db_engine(f"sqlite:///{path.as_posix()}")
                try:
                    with engine.begin() as db:
                        db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")
                    if version:
                        with patch.object(migrations, "CURRENT_VERSION", 5):
                            migrations.migrate(engine)
                        with engine.begin() as db:
                            db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES (1,'owner','fixture')")
                            db.exec_driver_sql("INSERT INTO habits VALUES ('habit',1,'Habit',NULL,'2024-01-01')")
                            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('habit','2024-01-01')")
                            db.exec_driver_sql("INSERT INTO plans(id,user_id,plan_date,title) VALUES ('old',1,'2024-01-01','Old')")
                            db.exec_driver_sql("""INSERT INTO tasks (id,user_id,title,status,created_at,updated_at)
                                VALUES ('task',1,'Old','done',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
                        with patch.object(migrations, "CURRENT_VERSION", version):
                            migrations.migrate(engine)
                    before = path.read_bytes()
                    upgrade = migrations._MIGRATIONS[13]

                    def interrupted(db):
                        upgrade(db)
                        raise KeyboardInterrupt()

                    with patch.dict(migrations._MIGRATIONS, {13: interrupted}), self.assertRaises(KeyboardInterrupt):
                        migrations.migrate(engine)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(migrations.migrate(engine), 13)
                    verify_database(path, 13)
                    with engine.connect() as db:
                        self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
                        self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])
                        for table in ("task_templates", "task_template_revisions", "task_occurrences"):
                            self.assertEqual(db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one(), 0)
                        if version:
                            self.assertEqual(db.exec_driver_sql("SELECT id,plan_date FROM plans").all(), [("old", "2024-01-01")])
                            self.assertEqual(db.exec_driver_sql("SELECT id,completed_at FROM tasks").all(), [("task", None)])
                            self.assertEqual(db.exec_driver_sql(
                                "SELECT habit_id,checkin_date,kind FROM habit_checkin_sources",
                            ).all(), [("habit", "2024-01-01", "legacy")])
                finally:
                    engine.dispose()
