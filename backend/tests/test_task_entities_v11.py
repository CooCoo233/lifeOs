"""Isolated v11 migration, Task events, long-term membership and daily arrangements."""

import json
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import migrations
from app.db.database import create_db_engine
from app.db.safety import verify_database
from app.db.task_actions import TaskActionConflict, apply_task_action
from app.db.task_entities_v11 import TABLES, epoch_microseconds
from app.models import AuditEvent, DailyPlanArrangement, PlanTask, Task
from app.services.history_snapshots import get_snapshot
from tests.run_isolated import APPLICATION_ID


_NOW = datetime(2024, 2, 29, 16, 0, 0, 123456, tzinfo=UTC)
_SNAPSHOT_ID = UUID("b111a0f6-a8fb-46fa-9d75-15deeacf2073")
_USERS = "INSERT INTO users (id,username,password_hash) VALUES (1,'owner','hash'), (2,'other','hash')"
_LEGACY_TASKS = """INSERT INTO tasks (id,user_id,title,status,due,note,created_at,updated_at)
    VALUES ('t1',1,'Same title','todo','2024-02-29','note','2024-02-20','2024-02-29'),
           ('t2',2,'Same title','doing',NULL,NULL,'2024-02-20','2024-02-29')"""


class TaskEntitiesV11Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 11))
        parent = self.enterContext(TemporaryDirectory(prefix="lifeos-task-v11-"))
        self.path = Path(parent, "tasks.sqlite")
        self.engine = create_db_engine(URL.create("sqlite", database=str(self.path)))
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as db:
            db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")

    def migrate_to(self, version: int) -> None:
        with patch.object(migrations, "CURRENT_VERSION", version):
            self.assertEqual(migrations.migrate(self.engine), version)

    def assert_integrity(self) -> None:
        verify_database(self.path, 11)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])

    def reject(self, sql: str, reason: str) -> None:
        with self.assertRaises(IntegrityError) as rejected, self.engine.begin() as db:
            db.exec_driver_sql(sql)
        self.assertIn(reason, str(rejected.exception.orig))

    def test_blank_full_chain_and_repeat(self) -> None:
        self.assertEqual(migrations.migrate(self.engine), 11)
        migrations.require_current_schema(self.engine)
        self.assert_integrity()
        before = self.path.read_bytes()
        self.assertEqual(migrations.migrate(self.engine), 11)
        self.assertEqual(self.path.read_bytes(), before)

    def test_v5_preserves_tasks_and_49_daily_plans_without_new_links(self) -> None:
        self.migrate_to(5)
        with self.engine.begin() as db:
            db.exec_driver_sql(_USERS)
            db.exec_driver_sql(_LEGACY_TASKS)
            db.exec_driver_sql("""INSERT INTO plans (id,user_id,plan_date,title,time,done)
                VALUES (?, ?, '2024-02-29', 'Same title', '08:00', ?)""", [
                (f"p{i}", i % 2 + 1, i % 2) for i in range(49)
            ])
            old_plans = db.exec_driver_sql("SELECT * FROM plans ORDER BY user_id,id").all()
            old_tasks = db.exec_driver_sql(
                "SELECT id,user_id,title,priority,due,note,created_at,updated_at FROM tasks ORDER BY user_id,id",
            ).all()
        self.assertEqual(migrations.migrate(self.engine), 11)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT * FROM plans ORDER BY user_id,id").all(), old_plans)
            self.assertEqual(db.exec_driver_sql(
                "SELECT id,user_id,title,priority,due,note,created_at,updated_at FROM tasks ORDER BY user_id,id",
            ).all(), old_tasks)
            self.assertEqual(db.exec_driver_sql(
                "SELECT life,outcome,scheduled_date,completed_at FROM tasks ORDER BY id",
            ).all(), [("not_started", "open", None, None), ("in_progress", "open", None, None)])
            for table in ("plan_tasks", "daily_plan_arrangements", "project_plans", "audit_events", "habit_plan_links"):
                self.assertEqual(db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one(), 0)
        self.assert_integrity()

    def prepare_v9_with_history(self) -> None:
        self.migrate_to(9)
        record = {"date": "2024-02-29", "habits": [], "plans": [], "tasks": []}
        summary = {kind: {"done": 0, "total": 0, "rate": 0} for kind in ("habits", "plans", "tasks", "overall")}
        with self.engine.begin() as db:
            db.exec_driver_sql(_USERS)
            db.exec_driver_sql(_LEGACY_TASKS)
            db.exec_driver_sql("UPDATE tasks SET status='done' WHERE id='t1'")
            db.exec_driver_sql("""INSERT INTO history_snapshots (id,user_id,record_date,schema_version,payload,created_at)
                VALUES (?,1,'2024-02-29',1,?,'2024-02-29 12:00:00')""",
                               (str(_SNAPSHOT_ID), json.dumps({"record": record, "summary": summary})))
            db.exec_driver_sql("INSERT INTO habits (id,user_id,name,created_on) VALUES ('h1',1,'Habit','2024-02-29')")
            db.exec_driver_sql("INSERT INTO plans (id,user_id,plan_date,title) VALUES ('old',1,'2024-02-29','Daily')")
            db.exec_driver_sql("INSERT INTO habit_plan_links VALUES ('h1','old',1)")

    def test_v9_preserves_habit_link_and_d1_snapshot_payload_and_read(self) -> None:
        self.prepare_v9_with_history()
        with self.engine.connect() as db:
            before = db.exec_driver_sql("SELECT * FROM history_snapshots").one()
        self.assertEqual(migrations.migrate(self.engine), 11)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_plan_links").all(), [("h1", "old", 1)])
            self.assertEqual(db.exec_driver_sql("SELECT * FROM history_snapshots").one(), before)
        with Session(self.engine) as db:
            snapshot = get_snapshot(db, 1, date(2024, 2, 29))
            self.assertEqual((snapshot.id, snapshot.schema_version, snapshot.record.tasks), (_SNAPSHOT_ID, 1, []))
        self.assert_integrity()

    def test_v10_done_baseline_reopen_and_real_completion(self) -> None:
        self.prepare_v9_with_history()
        self.migrate_to(10)
        self.assertEqual(migrations.migrate(self.engine), 11)
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            task = db.get(Task, "t1")
            baseline = db.get(AuditEvent, task.current_completion_id)
            self.assertEqual((task.outcome, task.completion_time_known, task.completed_at), ("completed", 0, None))
            self.assertEqual((baseline.event_type, baseline.actor_kind, baseline.subject_key),
                             ("migration.baseline", "migration", task.id))
            self.assertIsNone(json.loads(baseline.result_json)["completed_at"])
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditEvent)
                                       .where(AuditEvent.event_type == "task.complete")), 0)
            operation_id = str(uuid4())
            arguments = dict(operation_id=operation_id, expected_revision=1, target_event_id=baseline.id,
                             restored_life="in_progress", now=_NOW)
            result = apply_task_action(db, task, "reopen", **arguments)
            self.assertEqual(apply_task_action(db, task, "reopen", **arguments), result)
            self.assertEqual(db.get(AuditEvent, operation_id).related_event_id, baseline.id)
            self.assertEqual((task.life, task.outcome, task.current_completion_id), ("in_progress", "open", None))
            with self.assertRaises(TaskActionConflict):
                apply_task_action(db, task, "reopen", operation_id=str(uuid4()), expected_revision=2,
                                  target_event_id=baseline.id, now=_NOW)
            renewed = apply_task_action(db, task, "complete", operation_id=str(uuid4()), expected_revision=2, now=_NOW)
            self.assertEqual((renewed["business_date"], renewed["completed_at"]),
                             ("2024-03-01", "2024-02-29T16:00:00.123456Z"))
            self.assertEqual((task.completed_at, task.completion_time_known), (epoch_microseconds(_NOW), 1))
        self.reject("UPDATE audit_events SET actor_kind='user' WHERE event_type='migration.baseline'", "immutable")
        self.reject("DELETE FROM audit_events WHERE event_type='migration.baseline'", "immutable")

    def test_v5_and_v10_rollback_after_task_rebuild(self) -> None:
        self.migrate_to(5)
        with self.engine.begin() as db:
            db.exec_driver_sql(_USERS)
            db.exec_driver_sql(_LEGACY_TASKS)
            db.exec_driver_sql("UPDATE tasks SET status='done' WHERE id='t1'")
        upgrade = migrations._MIGRATIONS[11]

        def interrupted(db):
            upgrade(db)
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM audit_events").scalar_one(), 1)
            raise KeyboardInterrupt()

        for version in (5, 10):
            with self.subTest(version=version):
                self.migrate_to(version)
                before = self.path.read_bytes()
                with patch.dict(migrations._MIGRATIONS, {11: interrupted}), self.assertRaises(KeyboardInterrupt):
                    migrations.migrate(self.engine)
                self.assertEqual(self.path.read_bytes(), before)
                verify_database(self.path, version)
        self.assertEqual(migrations.migrate(self.engine), 11)
        self.assert_integrity()

    def prepare_current(self) -> None:
        self.assertEqual(migrations.migrate(self.engine), 11)
        with self.engine.begin() as db:
            db.exec_driver_sql(_USERS)
            db.exec_driver_sql("""INSERT INTO tasks (id,user_id,title,due,scheduled_date,created_at,updated_at)
                VALUES ('t1',1,'Task','2024-03-10','2024-02-28',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP),
                       ('t2',2,'Other',NULL,NULL,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
            db.exec_driver_sql("""INSERT INTO project_plans (id,user_id,name,start_date,kind) VALUES
                ('p1',1,'One','2024-01-01','staged'), ('p2',1,'Two','2024-01-01','staged'),
                ('p3',2,'Other','2024-01-01','staged')""")
            db.exec_driver_sql("""INSERT INTO plan_phases (id,user_id,plan_id,name,start_date,position) VALUES
                ('f1',1,'p1','One','2024-01-01',0), ('f2',1,'p2','Two','2024-01-01',0),
                ('f3',2,'p3','Other','2024-01-01',0)""")

    def test_shared_task_membership_uses_distinct_optional_phases(self) -> None:
        self.prepare_current()
        with Session(self.engine) as db, db.begin():
            self.assertEqual(db.scalar(select(func.count()).select_from(Task)), 2)
            self.assertEqual(db.scalars(select(PlanTask)).all(), [])
            db.add_all((PlanTask(plan_id="p1", task_id="t1", phase_id="f1", user_id=1),
                        PlanTask(plan_id="p2", task_id="t1", phase_id="f2", user_id=1)))
        for sql, reason in (
            ("INSERT INTO plan_tasks VALUES ('p1','t1',NULL,1)", "UNIQUE"),
            ("INSERT INTO plan_tasks VALUES ('p1','t2',NULL,1)", "FOREIGN KEY"),
            ("INSERT INTO plan_tasks VALUES ('p3','t1',NULL,1)", "FOREIGN KEY"),
            ("UPDATE plan_tasks SET phase_id='f1' WHERE plan_id='p2'", "FOREIGN KEY"),
            ("UPDATE plan_tasks SET phase_id='f3' WHERE plan_id='p2'", "FOREIGN KEY"),
            ("UPDATE plan_tasks SET plan_id='p3' WHERE plan_id='p1'", "immutable"),
        ):
            with self.subTest(sql=sql):
                self.reject(sql, reason)
        with self.engine.begin() as db:
            db.exec_driver_sql("UPDATE plan_tasks SET phase_id=NULL WHERE plan_id='p1'")
            db.exec_driver_sql("DELETE FROM plan_tasks WHERE plan_id='p1'")
            self.assertEqual(db.exec_driver_sql("SELECT plan_id,task_id,phase_id FROM plan_tasks").all(),
                             [("p2", "t1", "f2")])
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM tasks").scalar_one(), 2)
        self.assert_integrity()

    def test_arrangement_uniqueness_dates_soft_delete_and_restore_conflict(self) -> None:
        self.prepare_current()
        with Session(self.engine) as db, db.begin():
            db.add_all((
                DailyPlanArrangement(id="a1", user_id=1, task_id="t1", arrangement_date="2024-03-02", time="15:30"),
                DailyPlanArrangement(id="a2", user_id=1, task_id="t1", arrangement_date="2024-03-03"),
            ))
        insert = "INSERT INTO daily_plan_arrangements (id,user_id,task_id,arrangement_date,time) VALUES "
        self.reject(insert + "('dup',1,'t1','2024-03-02',NULL)", "UNIQUE")
        self.reject(insert + "('other',2,'t1','2024-03-04',NULL)", "FOREIGN KEY")
        self.reject(insert + "('bad',1,'t1','2024-02-30',NULL)", "CHECK")
        self.reject(insert + "('bad',1,'t1','2024-03-04','24:00')", "CHECK")
        self.reject("DELETE FROM daily_plan_arrangements WHERE id='a1'", "30-day")
        with self.engine.begin() as db:
            db.exec_driver_sql("UPDATE daily_plan_arrangements SET deleted_at=1700000000000000 WHERE id='a1'")
            db.exec_driver_sql(insert + "('replacement',1,'t1','2024-03-02',NULL)")
        self.reject("UPDATE daily_plan_arrangements SET deleted_at=NULL WHERE id='a1'", "UNIQUE")
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            replacement = db.get(DailyPlanArrangement, "replacement")
            replacement.deleted_at = epoch_microseconds(_NOW)
            db.flush()
            db.get(DailyPlanArrangement, "a1").deleted_at = None
            task = db.get(Task, "t1")
            self.assertEqual([row.id for row in db.scalars(DailyPlanArrangement.pending_on(1, date(2024, 3, 3)))],
                             ["a2"])
            apply_task_action(db, task, "complete", operation_id=str(uuid4()), expected_revision=1, now=_NOW)
            self.assertEqual((task.due, task.scheduled_date), (date(2024, 3, 10), "2024-02-28"))
            self.assertEqual(db.get(DailyPlanArrangement, "a2").arrangement_date, "2024-03-03")
            self.assertEqual(db.scalars(DailyPlanArrangement.pending_on(1, date(2024, 3, 3))).all(), [])
            self.assertEqual(db.scalar(select(func.count()).select_from(DailyPlanArrangement)
                                       .where(DailyPlanArrangement.deleted_at.is_(None))), 2)
        self.assert_integrity()

    def test_skip_restore_removal_and_reference_protection(self) -> None:
        self.prepare_current()
        self.reject("UPDATE tasks SET outcome='skipped' WHERE id='t1'", "missing task skip event")
        self.reject("UPDATE tasks SET deleted_at=1 WHERE id='t1'", "missing task trash event")
        self.reject("UPDATE tasks SET life='done' WHERE id='t1'", "CHECK")
        self.reject("UPDATE tasks SET scheduled_date='2024-02-30' WHERE id='t1'", "CHECK")
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            db.add(PlanTask(plan_id="p1", task_id="t1", phase_id=None, user_id=1))
            task = db.get(Task, "t1")
            skipped = apply_task_action(db, task, "skip", operation_id=str(uuid4()), expected_revision=1, now=_NOW)
            restored = apply_task_action(db, task, "restore-skip", operation_id=str(uuid4()), expected_revision=2,
                                         restored_life="in_progress", now=_NOW)
            self.assertEqual(db.get(AuditEvent, restored["event_id"]).related_event_id, skipped["event_id"])
            self.assertEqual((task.life, task.outcome), ("in_progress", "open"))
            apply_task_action(db, task, "soft-delete", operation_id=str(uuid4()), expected_revision=3, now=_NOW)
        self.reject("INSERT INTO plan_tasks VALUES ('p2','t1','f2',1)", "soft-deleted parent")
        self.reject("DELETE FROM tasks WHERE id='t1'", "FOREIGN KEY")
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            task = db.get(Task, "t1")
            apply_task_action(db, task, "restore-from-trash", operation_id=str(uuid4()), expected_revision=4, now=_NOW)
            self.assertEqual((task.deleted_at, task.life, task.outcome), (None, "in_progress", "open"))
            self.assertIsNotNone(db.get(PlanTask, ("p1", "t1")))
        self.assert_integrity()

    def test_schema_verification_rejects_missing_phase_trigger(self) -> None:
        self.assertEqual(migrations.migrate(self.engine), 11)
        with self.engine.begin() as db:
            self.assertEqual(len(TABLES), 4)
            db.exec_driver_sql("DROP TRIGGER v11_plan_tasks_phase_update")
        with self.assertRaises(migrations.MigrationError):
            migrations.require_current_schema(self.engine)
