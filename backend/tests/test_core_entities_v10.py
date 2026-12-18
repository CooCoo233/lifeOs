"""V1.0 core schema checks using only isolated SQLite fixtures."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from sqlalchemy.engine import Connection, URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import migrations
from app.db.database import create_db_engine
from app.db.migrations import MigrationError, migrate, require_current_schema
from app.db.safety import SafetyError, verify_database
from app.models import Category, Goal, GoalPlan, Milestone, MilestonePlan, PlanPhase, ProjectPlan
from tests.run_isolated import APPLICATION_ID


class CoreEntitiesV10Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 10))
        root = self.enterContext(TemporaryDirectory(prefix="lifeos-core-"))
        self.path = Path(root, "core.sqlite")
        self.engine = create_db_engine(URL.create("sqlite", database=str(self.path)))
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as db:
            db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")

    def upgrade_from_empty(self, version: int) -> None:
        with patch.object(migrations, "CURRENT_VERSION", version):
            self.assertEqual(migrate(self.engine), version)

    @staticmethod
    def add_users(db: Connection) -> None:
        db.exec_driver_sql("INSERT INTO users(id, username, password_hash) VALUES (1, 'owner', 'hash'), (2, 'other', 'hash')")

    def assert_integrity(self) -> None:
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
            self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])

    def assert_rejected(self, statement: str, error: str = "") -> None:
        with self.assertRaises(IntegrityError) as caught, self.engine.begin() as db:
            db.exec_driver_sql(statement)
        if error:
            self.assertIn(error, str(caught.exception.orig))

    def test_empty_chain_and_repeat(self) -> None:
        self.assertEqual(migrate(self.engine), 10)
        require_current_schema(self.engine)
        verify_database(self.path, 10)
        self.assert_integrity()
        before = self.path.read_bytes()
        self.assertEqual(migrate(self.engine), 10)
        self.assertEqual(self.path.read_bytes(), before)

    def test_v5_preserves_daily_plans_independent_tasks_habits_and_checkins(self) -> None:
        self.upgrade_from_empty(5)
        with self.engine.begin() as db:
            self.add_users(db)
            db.exec_driver_sql("""INSERT INTO plans (id,user_id,plan_date,time,title,done)
                VALUES (?, ?, '2024-02-29', '08:00', 'Same title', ?)""", [
                (f"p{i}", 1 + i % 2, i % 2) for i in range(49)
            ])
            db.exec_driver_sql("""INSERT INTO tasks (id, user_id, title, status, due, note, created_at, updated_at)
                VALUES ('t1', 1, 'Same title', 'todo', '2024-02-29', 'note', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
                       ('t2', 2, 'Same title', 'doing', NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""")
            db.exec_driver_sql("INSERT INTO habits (id, user_id, name, created_on) VALUES (?, ?, ?, '2024-01-01')", [
                (f"h{i}", 1 + i % 2, f"Habit {i}") for i in range(9)
            ])
            db.exec_driver_sql("INSERT INTO habit_checkins VALUES (?, ?)", [
                (f"h{i % 9}", f"2024-02-{1 + i // 9:02}") for i in range(66)
            ])
            before = {
                table: db.exec_driver_sql(f"SELECT * FROM {table} ORDER BY 1, 2").all()
                for table in ("plans", "tasks", "habits", "habit_checkins")
            }
        self.assertEqual(migrate(self.engine), 10)
        with self.engine.connect() as db:
            for table in ("plans", "tasks", "habits"):
                self.assertEqual(db.exec_driver_sql(f"SELECT * FROM {table} ORDER BY 1, 2").all(), before[table])
            self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_checkins ORDER BY 1, 2").all(), [
                (*row, 1, None, None) for row in before["habit_checkins"]
            ])
            for table in ("project_plans", "goal_plans", "milestone_plans", "habit_plan_links"):
                self.assertEqual(db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one(), 0)
            self.assertEqual(db.exec_driver_sql("""SELECT count(*) FROM sqlite_schema
                WHERE name IN ('plan_tasks', 'daily_plan_arrangements', 'task_habits', 'task_occurrences')""").scalar_one(), 0)
            self.assertEqual(db.exec_driver_sql("SELECT user_id, count(*) FROM categories GROUP BY user_id").all(),
                             [(1, 6), (2, 6)])
        verify_database(self.path, 10)
        self.assert_integrity()

    def test_v9_nonempty_history_and_legacy_habit_plan_link_survive(self) -> None:
        self.upgrade_from_empty(9)
        with self.engine.begin() as db:
            self.add_users(db)
            db.exec_driver_sql("""INSERT INTO plans (id,user_id,plan_date,time,title,done)
                VALUES ('p1', 1, '2024-01-02', NULL, 'Daily', 1)""")
            db.exec_driver_sql("INSERT INTO habits (id,user_id,name,created_on) VALUES ('h1',1,'Habit','2024-01-01')")
            db.exec_driver_sql("""INSERT INTO habit_rule_versions (habit_id,effective_from,status,name,frequency_kind)
                VALUES ('h1','2024-01-01','active','Habit','daily')""")
            db.exec_driver_sql("INSERT INTO habit_plan_links VALUES ('h1','p1',1)")
            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h1','2024-01-02',0,NULL,'2024-01-02 02:00:00')")
            db.exec_driver_sql("INSERT INTO history_snapshots VALUES ('s1',1,'2024-01-02',1,'{}',CURRENT_TIMESTAMP)")
            db.exec_driver_sql("""INSERT INTO create_idempotency VALUES
                (1, 'tasks.create', 'key', ?, '{"original":true}', 2000000000000000)""", ("a" * 64,))
            db.exec_driver_sql("""INSERT INTO tasks (id,user_id,title,status,created_at,updated_at)
                VALUES ('legacy-done',1,'Done','done',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
            tables = ("plans", "habits", "habit_plan_links", "habit_checkins", "habit_rule_versions", "history_snapshots",
                      "create_idempotency", "tasks")
            before = {table: db.exec_driver_sql(f"SELECT * FROM {table}").all() for table in tables}
        self.assertEqual(migrate(self.engine), 10)
        verify_database(self.path, 10)
        with self.engine.begin() as db:
            for table, rows in before.items():
                self.assertEqual(db.exec_driver_sql(f"SELECT * FROM {table}").all(), rows)
            self.assertEqual(db.exec_driver_sql("SELECT * FROM project_plans").all(), [])
            db.exec_driver_sql("DELETE FROM plans WHERE id = 'p1'")
            self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_plan_links").all(), [])
            self.assertEqual(db.exec_driver_sql("SELECT * FROM habits").all(), before["habits"])
            self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_checkins").all(), before["habit_checkins"])
        self.assert_integrity()

    def test_interrupted_upgrade_rolls_back_from_v5_and_v9(self) -> None:
        self.upgrade_from_empty(5)
        with self.engine.begin() as db:
            self.add_users(db)
        upgrade = migrations._MIGRATIONS[10]

        def interrupt(db: Connection) -> None:
            self.assertEqual(db.exec_driver_sql("PRAGMA user_version").scalar_one(), 9)
            upgrade(db)
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM categories").scalar_one(), 12)
            raise KeyboardInterrupt()

        for version in (5, 9):
            with self.subTest(version=version):
                self.upgrade_from_empty(version)
                before = self.path.read_bytes()
                with patch.dict(migrations._MIGRATIONS, {10: interrupt}), self.assertRaises(KeyboardInterrupt):
                    migrate(self.engine)
                self.assertEqual(self.path.read_bytes(), before)
                verify_database(self.path, version)
        self.assertEqual(migrate(self.engine), 10)
        verify_database(self.path, 10)

    def insert_core_rows(self) -> None:
        migrate(self.engine)
        with self.engine.begin() as db:
            self.add_users(db)
            db.exec_driver_sql("INSERT INTO goals (id,user_id,name) VALUES ('g1',1,'Goal'), ('g2',2,'Other')")
            db.exec_driver_sql("INSERT INTO milestones (id,user_id,goal_id,name) VALUES ('m1',1,'g1','Milestone')")
            db.exec_driver_sql("""INSERT INTO project_plans (id,user_id,name,start_date,kind) VALUES
                ('p1',1,'Stage plan','2024-01-01','staged'), ('p2',1,'Another','2024-01-01','temporary'),
                ('p3',2,'Other','2024-01-01','ongoing')""")
            db.exec_driver_sql("""INSERT INTO plan_phases (id,user_id,plan_id,name,start_date,position)
                VALUES ('f1',1,'p1','Phase','2024-01-01',0)""")

    def test_cross_owner_and_unknown_parent_rejected(self) -> None:
        self.insert_core_rows()
        for sql in (
            "INSERT INTO milestones (id,user_id,goal_id,name) VALUES ('bad',2,'g1','Bad')",
            "INSERT INTO plan_phases (id,user_id,plan_id,name,start_date,position) VALUES ('bad',2,'p1','Bad','2024-01-01',0)",
            "INSERT INTO plan_phases (id,user_id,plan_id,name,start_date,position) VALUES ('bad',1,'missing','Bad','2024-01-01',0)",
            "INSERT INTO goal_plans VALUES ('g1','p3',1)",
            "INSERT INTO milestone_plans VALUES ('m1','p3',1)",
            "UPDATE goals SET category_id = (SELECT id FROM categories WHERE user_id=2 AND system_key='work') WHERE id='g1'",
            "INSERT INTO goals (id,user_id,name) VALUES ('bad',99,'Bad')",
        ):
            with self.subTest(sql=sql):
                self.assert_rejected(sql, "FOREIGN KEY")
        self.assert_integrity()

    def test_identity_and_phase_membership_are_immutable(self) -> None:
        self.insert_core_rows()
        for sql in (
            "UPDATE goals SET user_id=2 WHERE id='g1'",
            "UPDATE goals SET id='new' WHERE id='g1'",
            "UPDATE users SET rowid=99 WHERE id=1",
            "UPDATE plan_phases SET plan_id='p2' WHERE id='f1'",
        ):
            with self.subTest(sql=sql):
                self.assert_rejected(sql, "immutable identity")
        self.assert_rejected("""INSERT OR REPLACE INTO plan_phases (id,user_id,plan_id,name,start_date,position)
            VALUES ('f1',1,'p2','Phase','2024-01-01',0)""", "30-day recovery period")
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT plan_id FROM plan_phases WHERE id='f1'").scalar_one(), "p1")

    def test_shared_plans_unique_edges_and_independent_milestone(self) -> None:
        self.insert_core_rows()
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO goals (id,user_id,name) VALUES ('g3',1,'Shared')")
            db.exec_driver_sql("INSERT INTO goal_plans VALUES ('g1','p1',1), ('g3','p1',1)")
            db.exec_driver_sql("INSERT INTO milestone_plans VALUES ('m1','p1',1), ('m1','p2',1)")
        self.assert_rejected("INSERT INTO goal_plans VALUES ('g1','p1',1)", "UNIQUE")
        self.assert_rejected("INSERT INTO milestone_plans VALUES ('m1','p1',1)", "UNIQUE")
        with self.engine.begin() as db:
            db.exec_driver_sql("UPDATE project_plans SET confirmation='completed', completed_at=1704067200000000 WHERE id='p1'")
            self.assertIsNone(db.exec_driver_sql("SELECT completed_at FROM milestones WHERE id='m1'").scalar_one())
            self.assertEqual(db.exec_driver_sql("SELECT confirmation FROM plan_phases WHERE id='f1'").scalar_one(),
                             "active")
            db.exec_driver_sql("DELETE FROM goal_plans WHERE goal_id='g1' AND plan_id='p1'")
            self.assertEqual(db.exec_driver_sql("SELECT * FROM goal_plans").all(), [("g3", "p1", 1)])

    def test_date_state_and_scalar_constraints(self) -> None:
        self.insert_core_rows()
        for sql in (
            "UPDATE goals SET start_date='2023-02-29' WHERE id='g1'",
            "UPDATE goals SET start_date='0000-01-01' WHERE id='g1'",
            "UPDATE goals SET life='pending' WHERE id='g1'",
            "UPDATE goals SET time_type='weekly' WHERE id='g1'",
            "UPDATE goals SET confirmation='completed' WHERE id='g1'",
            "UPDATE goals SET completed_at=1 WHERE id='g1'",
            "UPDATE goals SET name=char(9)||'Goal' WHERE id='g1'",
            "UPDATE goals SET revision=1.5 WHERE id='g1'",
            "UPDATE goals SET deleted_at='yesterday' WHERE id='g1'",
            "UPDATE project_plans SET kind='unknown' WHERE id='p1'",
            "UPDATE project_plans SET end_date='2023-12-31' WHERE id='p1'",
            "UPDATE milestones SET expected_on='2024-02-30' WHERE id='m1'",
            "UPDATE plan_phases SET position=-1 WHERE id='f1'",
            "UPDATE plan_phases SET position=0.25 WHERE id='f1'",
        ):
            with self.subTest(sql=sql):
                self.assert_rejected(sql, "CHECK")
        completion = "UPDATE goals SET confirmation='completed', completed_at=1704038400000000, completed_on="
        self.assert_rejected(completion + "'2023-12-31' WHERE id='g1'", "CHECK")
        with self.engine.begin() as db:
            db.exec_driver_sql(completion + "'2024-01-01' WHERE id='g1'")
            db.exec_driver_sql("UPDATE milestones SET expected_on='2024-02-29' WHERE id='m1'")

    def test_soft_delete_blocks_new_edges_and_preserves_existing_references(self) -> None:
        self.insert_core_rows()
        self.assert_rejected("DELETE FROM project_plans WHERE id='p1'", "30-day recovery period")
        with self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO goal_plans VALUES ('g1','p1',1)")
            db.exec_driver_sql("UPDATE project_plans SET deleted_at=1700000000000000 WHERE id='p1'")
            db.exec_driver_sql("UPDATE plan_phases SET deleted_at=1700000000000000 WHERE id='f1'")
            self.assertEqual(db.exec_driver_sql("SELECT * FROM goal_plans").all(), [("g1", "p1", 1)])
        self.assert_rejected("INSERT INTO milestone_plans VALUES ('m1','p1',1)", "soft-deleted parent")
        self.assert_rejected("""INSERT INTO plan_phases (id,user_id,plan_id,name,start_date,position)
            VALUES ('f2',1,'p1','Phase','2024-01-01',1)""", "soft-deleted parent")
        self.assert_rejected("DELETE FROM project_plans WHERE id='p1'", "FOREIGN KEY")
        self.assert_rejected("DELETE FROM users WHERE id=1", "FOREIGN KEY")
        with self.engine.begin() as db:
            db.exec_driver_sql("UPDATE project_plans SET deleted_at=NULL WHERE id='p1'")
            self.assertIsNotNone(db.exec_driver_sql("SELECT deleted_at FROM plan_phases WHERE id='f1'").scalar_one())
            db.exec_driver_sql("INSERT INTO milestone_plans VALUES ('m1','p1',1)")

    def test_default_and_archived_categories(self) -> None:
        self.insert_core_rows()
        with self.engine.begin() as db:
            rows = db.exec_driver_sql("SELECT id, user_id, system_key FROM categories").all()
            self.assertEqual(len(rows), 12)
            self.assertTrue(all(UUID(row.id).version == 4 for row in rows))
            db.exec_driver_sql("""UPDATE goals SET category_id=(SELECT id FROM categories
                WHERE user_id=1 AND system_key='work') WHERE id='g1'""")
            db.exec_driver_sql("UPDATE categories SET archived_at=1 WHERE user_id=1 AND system_key='work'")
            db.exec_driver_sql("UPDATE goals SET name='Still assigned' WHERE id='g1'")
            self.assertIsNotNone(db.exec_driver_sql("SELECT category_id FROM goals WHERE id='g1'").scalar_one())
        self.assert_rejected("""UPDATE project_plans SET category_id=(SELECT id FROM categories
            WHERE user_id=1 AND system_key='work') WHERE id='p1'""", "unavailable category")
        self.assert_rejected("""INSERT INTO goals (id,user_id,name,category_id)
            SELECT 'new',1,'Goal',id FROM categories WHERE user_id=1 AND system_key='work'""", "unavailable category")
        self.assert_rejected("""INSERT INTO categories (id,user_id,name,name_key)
            VALUES ('duplicate',1,'Other display','工作')""", "UNIQUE")

    def test_orm_models_write_to_migrated_schema(self) -> None:
        # ORM models track the current schema (v18 threshold columns), so
        # write against a fully migrated database, not the pinned v10 one.
        with patch.object(migrations, "CURRENT_VERSION", 18):
            migrate(self.engine)
        with self.engine.begin() as db:
            self.add_users(db)
        with Session(self.engine) as session, session.begin():
            category = Category(user_id=1, name="Custom", name_key="custom")
            session.add(category)
            session.flush()
            goal = Goal(user_id=1, name="Goal", category_id=category.id)
            plan = ProjectPlan(user_id=1, name="Plan", kind="staged", start_date="2024-01-01")
            session.add_all((goal, plan))
            session.flush()
            self.assertEqual((goal.life, goal.confirmation, goal.revision, goal.time_type),
                             ("not_started", "active", 1, "long"))
            self.assertRegex(goal.start_date, r"^\d{4}-\d{2}-\d{2}$")
            self.assertEqual(UUID(plan.id).version, 4)
            phase = PlanPhase(user_id=1, plan_id=plan.id, name="Phase", start_date=plan.start_date, position=0)
            milestone = Milestone(user_id=1, goal_id=goal.id, name="Milestone")
            session.add_all((phase, milestone))
            session.flush()
            session.add_all((GoalPlan(user_id=1, goal_id=goal.id, plan_id=plan.id),
                             MilestonePlan(user_id=1, milestone_id=milestone.id, plan_id=plan.id)))
        self.assert_integrity()

    def test_startup_and_offline_validation_reject_missing_constraint_trigger(self) -> None:
        migrate(self.engine)
        with self.engine.begin() as db:
            db.exec_driver_sql("DROP TRIGGER v10_plan_phases_identity")
        with self.assertRaises(MigrationError):
            require_current_schema(self.engine)
        with self.assertRaises(SafetyError):
            verify_database(self.path, 10)
