"""Isolated v12 association, provenance, API concurrency and migration checks."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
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
from app.db.task_actions import apply_task_action
from app.main import create_app
from app.models import AuditEvent, Habit, HabitCheckin, HabitCheckinSource, PlanPhase, ProjectPlan, Task, User
from tests.run_isolated import APPLICATION_ID, prepare_fixture


NOW = datetime(2032, 4, 4, 16, 2, 3, 123456, tzinfo=UTC)
DAY = "2032-04-05"


class HabitLinkageTests(unittest.TestCase):
    def revision(self, habit: str, day: str = DAY) -> int:
        with self.engine.connect() as db:
            value = db.exec_driver_sql(
                "SELECT revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                (habit, day),
            ).scalar()
        return 0 if value is None else value

    def setUp(self) -> None:
        root = self.enterContext(TemporaryDirectory(prefix="lifeos-v12-links-"))
        self.path = Path(root, "test.sqlite").resolve()
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path)
        self.clock = self.enterContext(patch("app.services.habit_rules.utc_now", return_value=NOW))
        with Session(self.engine) as db, db.begin():
            accounts = [User(username=name, password_hash="fixture") for name in ("owner", "other")]
            db.add_all(accounts)
            db.flush()
            self.user_id, other_id = (account.id for account in accounts)
            self.owner, self.other = [{"Authorization": f"Bearer {issue_access_token(db, uid)}"}
                                      for uid in (self.user_id, other_id)]
        self.enterContext(patch.multiple("app.db.database", engine=self.engine,
                                         SessionLocal=sessionmaker(bind=self.engine)))
        self.client = self.enterContext(TestClient(create_app()))

    def habit(self, title: str = "habit", *, headers=None, **fields) -> str:
        response = self.client.post("/api/habits", headers=headers or self.owner, json={"name": title, **fields})
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def task(self, *, headers=None) -> str:
        response = self.client.post("/api/tasks", headers=headers or self.owner, json={"title": "task"})
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def link(self, task: str, habit: str) -> str:
        path = f"/api/v2/tasks/{task}/habits/{habit}"
        self.assertEqual(self.client.put(path, headers=self.owner).status_code, 204)
        return path

    def action(self, task: str, **payload):
        return self.client.post(f"/api/v2/tasks/{task}/actions", json=payload, headers=self.owner)

    def complete_payload(self, ids: list[str], revision: int = 1) -> dict:
        return {"action": "complete", "operation_id": str(uuid4()), "expected_revision": revision,
                "selected_habit_ids": ids}

    def reopen_payload(self, complete: dict, ids: list[str] | None = None) -> dict:
        payload = {"action": "reopen", "operation_id": str(uuid4()), "expected_revision": complete["task_revision"],
                   "target_completion_id": complete["event_id"]}
        if ids is not None:
            payload["undo_habit_ids"] = ids
        return payload

    def complete(self, task: str, ids: list[str], revision: int = 1) -> tuple[dict, dict]:
        payload = self.complete_payload(ids, revision)
        response = self.action(task, **payload)
        self.assertEqual(response.status_code, 200, response.text)
        return payload, response.json()

    def row(self, habit_id: str) -> tuple[bool, list[tuple[str, str, str | None]]]:
        with Session(self.engine) as db:
            row = db.scalar(select(HabitCheckin).where(HabitCheckin.habit_id == habit_id))
            sources = db.execute(select(HabitCheckinSource.kind, HabitCheckinSource.effect, HabitCheckinSource.released_by)
                                 .where(HabitCheckinSource.habit_id == habit_id)
                                 .order_by(HabitCheckinSource.kind, HabitCheckinSource.effect)).all()
            return (row.completed if row else False), sources

    def test_plan_habit_many_to_many_phase_cas_and_old_daily_relation(self) -> None:
        first, second = self.habit(), self.habit("second")
        foreign = self.habit("other", headers=self.other)
        with Session(self.engine) as db, db.begin():
            plans = [ProjectPlan(user_id=self.user_id, name=f"plan{i}", kind="staged", start_date=DAY)
                     for i in range(2)]
            db.add_all(plans)
            db.flush()
            phases = [PlanPhase(user_id=self.user_id, plan_id=p.id, name="phase", position=0, start_date=DAY)
                      for p in plans]
            db.add_all(phases)
            db.flush()
            p1, p2 = (plan.id for plan in plans)
            f1, f2 = (phase.id for phase in phases)
        daily = self.client.post("/api/plans", headers=self.owner, json={"date": DAY, "title": "old"})
        self.assertEqual(daily.status_code, 201)
        legacy = f"/api/habits/{first}/plans"
        self.assertEqual(self.client.put(f"{legacy}/{daily.json()['id']}", headers=self.owner).status_code, 204)
        base = f"/api/v2/plans/{p1}/habits"
        path = f"{base}/{first}"
        for plan, habit, phase in ((p1, first, f1), (p2, first, f2), (p1, second, None), (p1, first, f1)):
            self.assertEqual(self.client.put(f"/api/v2/plans/{plan}/habits/{habit}", headers=self.owner,
                                             json={"phase_id": phase}).status_code, 204)
        self.assertEqual(self.client.put(f"{base}/{foreign}", headers=self.owner, json={"phase_id": None}).status_code, 404)
        self.assertEqual(self.client.put(path, headers=self.owner, json={"phase_id": None}).status_code, 409)
        self.assertEqual(self.client.put(path, headers=self.owner,
                                         json={"phase_id": f2, "expected_phase_id": f1}).status_code, 422)
        self.assertEqual(self.client.put(path, headers=self.owner,
                                         json={"phase_id": None, "expected_phase_id": f1}).status_code, 204)
        self.assertEqual(self.client.get(base, headers=self.other).status_code, 404)
        self.assertEqual(len(self.client.get(base, headers=self.owner).json()), 2)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.put(path, headers=self.owner,
                                         json={"phase_id": f1, "expected_phase_id": None}).status_code, 409)
        self.assertEqual(self.client.get(legacy, headers=self.owner).json(), [daily.json()["id"]])
        self.assertEqual([x["habit_id"] for x in self.client.get(base, headers=self.owner).json()], [second])
        self.assertEqual(len(self.client.get(f"/api/v2/plans/{p2}/habits", headers=self.owner).json()), 1)
        for statement in (
            ("INSERT INTO plan_habits VALUES (?,?,?,?)", (p1, first, f2, self.user_id)),
            ("INSERT INTO plan_habits VALUES (?,?,?,?)", (p1, foreign, None, self.user_id)),
            ("INSERT INTO plan_habits VALUES (?,?,?,?)", (p1, second, None, self.user_id)),
        ):
            with self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(*statement)

    def test_task_habit_defaults_explicit_selection_unbind_and_legacy_empty(self) -> None:
        first, second, draft = self.habit(), self.habit("two"), self.habit("draft", effective_from="2032-04-06")
        task, other = self.task(), self.task()
        foreign = self.habit(headers=self.other)
        for habit_id in (first, second, draft):
            self.link(task, habit_id)
        link = self.link(other, first)
        self.assertEqual(self.client.put(link, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.put(f"/api/v2/tasks/{task}/habits/{foreign}", headers=self.owner).status_code, 404)
        options = self.client.get(f"/api/v2/tasks/{task}/completion-options", headers=self.owner).json()
        self.assertEqual({item["habit_id"] for item in options["candidates"] if item["selected"]}, {first, second})
        request = self.complete_payload([first, draft])
        rejected = self.action(task, **request)
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual(rejected.json()["detail"]["habit_results"][0]["reason"], "inactive_rule")
        self.assertEqual(self.row(first), (False, []))
        self.assertEqual(self.client.get(f"/api/v2/operations/{request['operation_id']}", headers=self.owner).status_code, 404)
        del request["selected_habit_ids"]
        self.assertEqual(self.action(task, **request).status_code, 422)
        _, result = self.complete(task, [first])
        self.assertEqual(result["habit_results"], [{"habit_id": first, "status": "generated", "business_date": DAY}])
        self.assertEqual(self.row(second), (False, []))
        self.assertEqual(self.client.delete(f"/api/v2/tasks/{task}/habits/{first}", headers=self.owner).status_code, 204)
        self.assertTrue(self.row(first)[0])
        response = self.client.patch(f"/api/tasks/{other}", headers=self.owner, json={"status": "done"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.row(first)[1], [("task", "generated", None)])
        self.assertEqual(self.client.get(f"/api/habits/{first}", headers=self.owner).status_code, 200)
        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO task_habits VALUES (?,?,?)", (other, first, self.user_id))

    def test_concurrent_two_tasks_share_a_row_and_release_only_their_sources(self) -> None:
        habit = self.habit()
        tasks = [self.task(), self.task()]
        for task in tasks:
            self.link(task, habit)

        def parallel(payloads):
            barrier = Barrier(2)

            def submit(task, payload):
                barrier.wait(timeout=5)
                return self.action(task, **payload)

            with ThreadPoolExecutor(max_workers=2) as pool:
                return [job.result(timeout=15) for job in
                        [pool.submit(submit, task, request) for task, request in zip(tasks, payloads, strict=True)]]

        complete = parallel([self.complete_payload([habit]), self.complete_payload([habit])])
        self.assertEqual([result.status_code for result in complete], [200, 200])
        self.assertEqual({r.json()["habit_results"][0]["status"] for r in complete}, {"generated", "supported"})
        self.assertTrue(self.row(habit)[0])
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(HabitCheckin)), 1)
        payloads = [self.reopen_payload(result.json(), [habit]) for result in complete]
        reopened = parallel(payloads)
        self.assertEqual([result.status_code for result in reopened], [200, 200])
        self.assertEqual({r.json()["habit_results"][0]["status"] for r in reopened}, {"retained", "reverted"})
        self.assertFalse(self.row(habit)[0])
        self.assertEqual({row.released_by for row in self.row(habit)[1]}, {p["operation_id"] for p in payloads})
        self.assertEqual(self.action(tasks[0], **payloads[0]).json(), reopened[0].json())

    def test_manual_protection_keep_cancel_and_recomplete(self) -> None:
        habit = self.habit()
        task = self.task()
        self.link(task, habit)
        original, completed = self.complete(task, [habit])
        path = f"/api/v2/habits/{habit}/checkins/{DAY}"
        manual = {"operation_id": str(uuid4()), "completed": True, "expected_revision": self.revision(habit)}
        response = self.client.put(path, headers=self.owner, json=manual)
        self.assertEqual(response.status_code, 200)
        self.assertEqual({source["kind"] for source in response.json()["sources"]}, {"manual", "task"})
        undo = self.reopen_payload(completed, [habit])
        self.assertEqual(self.action(task, **undo).json()["habit_results"][0]["reason"], "other_sources")
        self.assertTrue(self.row(habit)[0])
        cancel = {"operation_id": str(uuid4()), "completed": False, "expected_revision": self.revision(habit)}
        canceled = self.client.put(path, headers=self.owner, json=cancel)
        self.assertEqual(canceled.status_code, 200)
        self.assertEqual(canceled.json()["released_source_ids"], [manual["operation_id"]])
        replayed = self.client.put(path, headers=self.owner, json=cancel).json()
        self.assertTrue(replayed["replayed"])
        self.assertFalse(canceled.json()["replayed"])
        self.assertEqual({k: v for k, v in replayed.items() if k != "replayed"},
                         {k: v for k, v in canceled.json().items() if k != "replayed"})
        _, again = self.complete(task, [habit], 3)
        self.assertNotEqual(again["event_id"], completed["event_id"])
        kept = self.action(task, **self.reopen_payload(again))
        self.assertEqual(kept.json()["habit_results"][0]["reason"], "keep")
        self.assertTrue(self.row(habit)[0])
        v1_cancel = self.client.put(f"/api/habits/{habit}/checkins/{DAY}", headers=self.owner, json={"completed": False, "expected_revision": self.revision(habit)})
        self.assertEqual(v1_cancel.status_code, 200)
        self.assertEqual(self.action(task, **original).json(), completed)
        self.assertFalse(self.row(habit)[0])
        self.assertEqual(self.client.get(f"/api/v2/operations/{original['operation_id']}",
                                         headers=self.other).status_code, 404)

    def test_cancel_while_task_completed_and_repeat_completion_across_midnight(self) -> None:
        habit, task = self.habit(), self.task()
        self.link(task, habit)
        payload, result = self.complete(task, [habit])
        path = f"/api/habits/{habit}/checkins/{DAY}"
        self.assertEqual(self.client.put(path, headers=self.owner, json={"completed": False, "expected_revision": self.revision(habit)}).status_code, 200)
        self.clock.return_value = datetime(2032, 4, 5, 16, 2, tzinfo=UTC)
        self.assertEqual(self.action(task, **payload).json(), result)
        self.assertEqual(self.action(task, **{**payload, "selected_habit_ids": []}).status_code, 409)
        self.assertFalse(self.row(habit)[0])
        undo = self.action(task, **self.reopen_payload(result, [habit]))
        self.assertEqual(undo.json()["habit_results"][0]["reason"], "source_already_released")
        self.assertEqual(undo.json()["habit_results"][0]["business_date"], DAY)

    def test_concurrent_same_operation_replays_and_failed_source_rolls_back_task(self) -> None:
        first, second, task = self.habit(), self.habit("second"), self.task()
        for habit in (first, second):
            self.link(task, habit)
        request = self.complete_payload([first, second])
        from app.services.habit_checkins import add_source

        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("fixture interruption")
            add_source(*args)

        with patch("app.services.habit_linkage.add_source", side_effect=fail_second), self.assertRaises(RuntimeError):
            self.action(task, **request)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuditEvent, request["operation_id"]))
            self.assertEqual(db.get(Task, task).outcome, "open")
            self.assertEqual(db.scalar(select(func.count()).select_from(HabitCheckin)), 0)
        gate = Barrier(2)

        def retry():
            gate.wait(timeout=5)
            return self.action(task, **request)

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(retry), pool.submit(retry)
            a, b = a.result(timeout=15), b.result(timeout=15)
        self.assertEqual([a.status_code, b.status_code], [200, 200])
        self.assertEqual(a.json(), b.json())
        for habit in (first, second):
            self.assertEqual(self.row(habit), (True, [("task", "generated", None)]))

    def test_concurrent_unlink_and_completion_leaves_a_consistent_history(self) -> None:
        habit, task = self.habit(), self.task()
        link = self.link(task, habit)
        request = self.complete_payload([habit])
        barrier = Barrier(2)

        def run(kind):
            barrier.wait(timeout=5)
            return (self.action(task, **request) if kind == "complete"
                    else self.client.delete(link, headers=self.owner))

        with ThreadPoolExecutor(max_workers=2) as pool:
            done, unlink = [job.result(timeout=15) for job in [pool.submit(run, kind) for kind in ("complete", "unlink")]]
        self.assertEqual(unlink.status_code, 204)
        self.assertIn(done.status_code, (200, 422))
        self.assertEqual(self.row(habit)[0], done.status_code == 200)
        self.assertEqual(self.client.get(f"/api/v2/tasks/{task}/habits", headers=self.owner).json(), [])

    def test_direct_sql_rejects_cross_owner_source_mutation_and_projection_bypass(self) -> None:
        habit, task = self.habit(), self.task()
        self.link(task, habit)
        _, complete = self.complete(task, [habit])
        for sql, params in (
            ("UPDATE habit_checkin_sources SET released_by=?", (complete["event_id"],)),
            ("DELETE FROM habit_checkin_sources", ()),
            ("UPDATE habit_checkins SET completed=0 WHERE habit_id=?", (habit,)),
            ("INSERT INTO habit_checkins (habit_id,checkin_date,completed,user_id) VALUES (?,'2032-04-06',1,?)",
             (habit, self.user_id)),
            ("INSERT INTO habit_checkin_sources SELECT source_event_id,habit_id,checkin_date,kind,effect,NULL,99"
             " FROM habit_checkin_sources", ()),
        ):
            with self.subTest(sql=sql), self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(sql, params)
        keep = self.action(task, **self.reopen_payload(complete)).json()
        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            db.exec_driver_sql("UPDATE habit_checkin_sources SET released_by=?", (keep["event_id"],))
        verify_database(self.path, migrations.CURRENT_VERSION)

    def test_draft_soft_delete_and_restore_preserve_rule_without_backfilling_obligations(self) -> None:
        habit = self.habit("draft", effective_from="2032-04-06")
        previous = self.client.get(f"/api/habits/{habit}/rules", headers=self.owner).json()
        task = self.task()
        link = self.link(task, habit)
        path = f"/api/habits/{habit}"
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 409)
        self.assertEqual(self.client.delete(link, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        self.clock.return_value = datetime(2032, 4, 7, 2, tzinfo=UTC)
        restore = f"/api/v2/recycle-bin/habits/{habit}/restore"
        command = restore_body(self.client, self.owner, f"habits/{habit}")
        self.assertEqual(self.client.post(restore, headers=self.other, json=command).status_code, 404)
        self.assertEqual(self.client.post(restore, headers=self.owner, json=command).status_code, 204)
        self.assertEqual(self.client.get(f"{path}/rules", headers=self.owner).json(), previous)
        stats = self.client.get("/api/habits/stats", headers=self.owner,
                                params={"start_date": "2032-04-06", "end_date": "2032-04-07"}).json()
        self.assertEqual([day["completion"]["total"] for day in stats["days"]], [0, 1])
        self.assertEqual(self.client.put(f"{path}/checkins/2032-04-06", headers=self.owner,
                                         json={"completed": True}).status_code, 422)
        self.assertEqual(self.client.put(f"{path}/checkins/2032-04-07", headers=self.owner,
                                         json={"completed": True, "expected_revision": 0}).status_code, 200)


class HabitLinkageMigrationTests(unittest.TestCase):
    def test_chains_rollback_and_preserve_nonempty_legacy_rows(self) -> None:
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 12))
        for start in (0, 5, 9, 10, 11):
            with self.subTest(start=start), TemporaryDirectory(prefix="lifeos-v12-upgrade-") as tmp:
                path = Path(tmp, "db.sqlite")
                engine = create_db_engine(f"sqlite:///{path.as_posix()}")
                try:
                    with engine.begin() as db:
                        db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")
                    if start:
                        with patch.object(migrations, "CURRENT_VERSION", 5):
                            migrations.migrate(engine)
                        with engine.begin() as db:
                            db.exec_driver_sql("INSERT INTO users (id,username,password_hash) VALUES (1,'owner','fixture')")
                            db.exec_driver_sql("INSERT INTO habits VALUES ('h',1,'Habit',NULL,'2024-02-28')")
                            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h','2024-02-27')")
                            db.exec_driver_sql("INSERT INTO plans (id,user_id,plan_date,title) VALUES ('old',1,'2024-02-29','Same')")
                            db.exec_driver_sql("""INSERT INTO tasks (id,user_id,title,status,created_at,updated_at)
                                VALUES ('t',1,'Same','done',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
                        with patch.object(migrations, "CURRENT_VERSION", start):
                            migrations.migrate(engine)
                    if start >= 9:
                        with engine.begin() as db:
                            db.exec_driver_sql("INSERT INTO habit_plan_links VALUES ('h','old',1)")
                            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h','2024-02-29',0,NULL,'2024-03-01 12:00:00')")
                    if start == 11:
                        with Session(engine) as db, db.begin():
                            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                            task = db.get(Task, "t")
                            apply_task_action(db, task, "reopen", operation_id=str(uuid4()), expected_revision=1,
                                              target_event_id=task.current_completion_id, now=NOW)
                        with engine.begin() as db:
                            db.exec_driver_sql("""INSERT INTO project_plans (id,user_id,name,start_date,kind)
                                VALUES ('p',1,'Project','2024-02-29','ongoing')""")
                            db.exec_driver_sql("INSERT INTO plan_tasks VALUES ('p','t',NULL,1)")
                            db.exec_driver_sql("""INSERT INTO daily_plan_arrangements (id,user_id,task_id,arrangement_date)
                                VALUES ('a',1,'t','2024-02-29')""")
                        with engine.connect() as db:
                            old_audit = db.exec_driver_sql("SELECT * FROM audit_events ORDER BY id").all()
                    before = path.read_bytes() if path.exists() else b""
                    real = migrations._MIGRATIONS[12]

                    def abort(db):
                        real(db)
                        raise KeyboardInterrupt

                    with patch.dict(migrations._MIGRATIONS, {12: abort}), self.assertRaises(KeyboardInterrupt):
                        migrations.migrate(engine)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(migrations.migrate(engine), 12)
                    verify_database(path, 12)
                    with engine.connect() as db:
                        self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
                        self.assertEqual(db.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])
                        if start:
                            self.assertEqual(db.exec_driver_sql("SELECT id,deleted_at FROM habits").all(), [("h", None)])
                            self.assertEqual(db.exec_driver_sql("SELECT id FROM plans").scalars().all(), ["old"])
                            self.assertEqual(db.exec_driver_sql("SELECT id FROM tasks").scalars().all(), ["t"])
                            self.assertEqual(db.exec_driver_sql("SELECT checkin_date,kind FROM habit_checkin_sources").all(),
                                             [("2024-02-27", "legacy")])
                        if start >= 9:
                            self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_plan_links").all(), [("h", "old", 1)])
                            self.assertEqual(db.exec_driver_sql("""SELECT completed,created_at,updated_at FROM habit_checkins
                                WHERE checkin_date='2024-02-29'""").one(), (0, None, "2024-03-01 12:00:00"))
                        if start == 11:
                            self.assertEqual(db.exec_driver_sql(
                                "SELECT * FROM audit_events WHERE subject_kind='task' ORDER BY id",
                            ).all(), old_audit)
                            self.assertEqual(db.exec_driver_sql("SELECT * FROM plan_tasks").all(), [("p", "t", None, 1)])
                            self.assertEqual(db.exec_driver_sql("SELECT id FROM daily_plan_arrangements").scalars().all(), ["a"])
                        for name in ("plan_habits", "task_habits"):
                            self.assertEqual(db.exec_driver_sql(f"SELECT count(*) FROM {name}").scalar_one(), 0)
                finally:
                    engine.dispose()
