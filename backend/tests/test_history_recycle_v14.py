"""Source-independent history and final recovery on isolated SQLite files."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import history_v14, migrations
from app.db.database import create_db_engine
from app.db.safety import verify_database
from app.db.task_actions import apply_task_action
from app.db.task_entities_v11 import SHANGHAI, epoch_microseconds
from app.models import AuditEvent, Goal, PlanPhase, ProjectPlan, Task
from app.services import recycle_bin
from app.services.daily_history import read_daily
from app.services.habit_rules import business_day
from tests import test_history_snapshot_api as history_fixture
from tests.run_isolated import APPLICATION_ID


def restore_body(client, owner, resource):
    impact = client.get(f"/api/v2/{resource}/delete-impact", headers=owner)
    impact.raise_for_status()
    return {"operation_id": str(uuid4()), "expected_revision": impact.json()["revision"]}


class HistoryV14Tests(unittest.TestCase):
    setUpClass = classmethod(history_fixture.HistorySnapshotApiTests.setUpClass.__func__)
    running_app = staticmethod(history_fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(history_fixture.HistorySnapshotApiTests.bearer)

    def setUp(self):
        start = datetime.now(UTC) - timedelta(days=2)
        with patch.object(history_v14,"_CLOCK_US",str(epoch_microseconds(start))):
            history_fixture.HistorySnapshotApiTests.setUp(self)

    def call(self, method, path, code, *, other=False, **kwargs):
        result = self.client.request(method,f"/api/v2/{path}",headers=self.other if other else self.owner,**kwargs)
        self.assertEqual(result.status_code,code,result.text)
        return result.json() if result.content else None

    def task(self, **fields):
        result = self.client.post("/api/tasks",headers=self.owner,json={"title":"Original",**fields})
        self.assertEqual(result.status_code,201,result.text)
        return result.json()["id"]

    def purge_body(self, kind, key):
        impact = self.call("GET",f"{kind}/{key}/delete-impact",200)
        return {"operation_id":str(uuid4()),"expected_revision":impact["revision"]}

    def test_v3_multiple_phases_freeze_progress_and_survive_source_purge(self):
        day = business_day().isoformat()
        task = self.task(due=day)
        with Session(self.engine) as db, db.begin():
            goal = Goal(user_id=self.owner_id,name="Original goal")
            first = ProjectPlan(user_id=self.owner_id,name="First",start_date=day,kind="staged")
            second = ProjectPlan(user_id=self.owner_id,name="Second",start_date=day,kind="staged")
            db.add_all((goal,first,second))
            db.flush()
            goal_id = goal.id
            pairs = []
            for index,plan in enumerate((first,second)):
                phase = PlanPhase(user_id=self.owner_id,plan_id=plan.id,name=f"Phase {index}",start_date=day,position=0)
                db.add(phase)
                db.flush()
                pairs.append((plan.id,phase.id))
        self.call("PUT",f"goals/{goal_id}/tasks/{task}",204)
        for plan,phase in pairs:
            self.call("PUT",f"goals/{goal_id}/plans/{plan}",204)
            self.call("PUT",f"plans/{plan}/tasks/{task}",204,json={"phase_id":phase})
        arrangement = self.call("POST","arrangements",201,json={"task_id":task,"arrangement_date":day})
        goal_snapshot = self.call("POST",f"goals/{goal_id}/progress-snapshots",201)
        self.assertEqual(goal_snapshot["completion"]["total"],1)
        self.assertEqual(len(goal_snapshot["contributions"][0]["paths"]),3)
        self.assertEqual(self.call("POST",f"plans/{pairs[0][0]}/progress-snapshots",201)["completion"]["total"],1)
        url = "/api/v3/history/snapshots"
        response = self.client.post(url,headers=self.owner,json={"date":day})
        self.assertEqual(response.status_code,201,response.text)
        frozen = response.json()
        self.assertEqual(frozen["schema_version"],3)
        self.assertEqual({(path["plan_id"],path["phase_id"]) for path in frozen["task_paths"][task]},set(pairs))
        self.assertEqual(frozen["daily_history"]["task_plan"]["total"],1)
        self.assertEqual(self.client.get(f"{url}/{day}",headers=self.other).status_code,404)
        self.assertEqual(self.call("GET",f"history/snapshots/{day}",200)["schema_version"],2)
        self.assertEqual(self.client.get(f"/api/history/snapshots/{day}",headers=self.owner).json()["schema_version"],1)
        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            db.exec_driver_sql("UPDATE history_snapshots SET payload='{}'")
        with Session(self.engine) as db,db.begin():
            db.get(Task,task).title = "Changed"
        with patch("app.services.habit_rules.utc_now",return_value=datetime(2024,1,1,tzinfo=UTC)):
            self.call("DELETE",f"tasks/{task}",204)
            self.call("DELETE",f"arrangements/{arrangement['id']}",204)
        self.assertEqual(self.client.get(f"{url}/{day}",headers=self.owner).json(),frozen)
        with patch("app.services.habit_rules.utc_now",return_value=datetime(2024,2,1,tzinfo=UTC)):
            task_body = self.purge_body("tasks",task)
            self.call("POST",f"recycle-bin/tasks/{task}/purge",409,json=task_body)
            self.call("DELETE",f"goals/{goal_id}/tasks/{task}",204)
            for plan,_ in pairs:
                self.call("DELETE",f"plans/{plan}/tasks/{task}",204)
            key = arrangement["id"]
            self.call("POST",f"recycle-bin/arrangements/{key}/purge",200,json=self.purge_body("arrangements",key))
            self.call("POST",f"recycle-bin/tasks/{task}/purge",200,json=task_body)
        self.assertEqual(self.client.get(f"{url}/{day}",headers=self.owner).json(),frozen)
        self.assertEqual(self.call("GET",f"goals/{goal_id}/progress-snapshots?period=month",200),[goal_snapshot])
        timeline = self.call("GET",f"history/events?start_date=2024-01-01&end_date={day}",200)["items"]
        self.assertTrue(any(e["event_type"]=="relation.unlink" and e["before"]["phase_id"] for e in timeline
                            if e["before"] and "phase_id" in e["before"]))
        self.assertTrue(any(e["subject_key"]==task and e["event_type"]=="entity.purge" for e in timeline))

    def test_retention_concurrent_restore_purge_replay_and_rollback(self):
        task = self.task()
        deleted = datetime(2024,1,1,17,tzinfo=UTC)
        with patch("app.services.habit_rules.utc_now",return_value=deleted) as clock:
            self.call("DELETE",f"tasks/{task}",204)
            self.assertEqual(self.call("GET","recycle-bin",200,other=True),[])
            self.call("GET",f"tasks/{task}/delete-impact",404,other=True)
            body = self.purge_body("tasks",task)
            route = f"recycle-bin/tasks/{task}"
            clock.return_value = deleted+timedelta(days=30,microseconds=-1)
            rejection = self.call("POST",route+"/purge",409,json=body)
            self.assertEqual(rejection["detail"]["blockers"],["retention_period"])
            clock.return_value += timedelta(microseconds=1)
            self.assertTrue(self.call("GET",f"tasks/{task}/delete-impact",200)["can_purge"])
            original = recycle_bin.record_event

            def fail_after_record(*args,**kwargs):
                original(*args,**kwargs)
                raise RuntimeError("failed after recording receipt")

            with patch.object(recycle_bin,"record_event",side_effect=fail_after_record), self.assertRaises(RuntimeError):
                self.client.post(f"/api/v2/{route}/purge",headers=self.owner,json=body)
            with Session(self.engine) as db:
                self.assertIsNone(db.get(AuditEvent,body["operation_id"]))
                self.assertIsNotNone(db.get(Task,task))
            restore_command = {**body, "operation_id": str(uuid4())}
            barrier = Barrier(2)

            def submit(action):
                barrier.wait(timeout=10)
                return self.client.post(f"/api/v2/{route}/{action}",headers=self.owner,
                                        json=body if action=="purge" else restore_command)

            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = {action:pool.submit(submit,action) for action in ("restore","purge")}
                restore,purge = (futures[action].result(timeout=15) for action in ("restore","purge"))
            if restore.status_code==204:
                self.assertEqual(purge.status_code,409,purge.text)
                self.assertEqual(self.client.get(f"/api/tasks?date=2024-01-01",headers=self.owner).status_code,200)
                with Session(self.engine) as db:
                    self.assertIsNone(db.get(Task,task).deleted_at)
                clock.return_value = deleted
                self.call("DELETE",f"tasks/{task}",204)
                body = self.purge_body("tasks",task)
                clock.return_value += timedelta(days=30)
                first = self.call("POST",route+"/purge",200,json=body)
            else:
                self.assertEqual((restore.status_code,purge.status_code),(404,200),(restore.text,purge.text))
                first = purge.json()
            self.assertEqual(self.call("POST",route+"/purge",200,json=body),first)
            self.call("POST",route+"/purge",409,other=True,json=body)
        with Session(self.engine) as db:
            events = db.scalars(select(AuditEvent).where(AuditEvent.subject_key==task,AuditEvent.event_type=="entity.purge")).all()
            self.assertEqual(len(events),1)
            self.assertIsNone(db.get(Task, task))

    def test_timeline_reopen_checkins_and_unknown_prior_coverage(self):
        day = business_day().isoformat()
        task = self.task()
        complete = {"action":"complete","operation_id":str(uuid4()),"expected_revision":1,"selected_habit_ids":[]}
        path = f"tasks/{task}/actions"
        first = self.call("POST",path,200,json=complete)
        self.assertEqual(self.call("POST",path,200,json=complete),first)
        reopen = {"action":"reopen","operation_id":str(uuid4()),"expected_revision":first["task_revision"],
                  "target_completion_id":first["event_id"],"undo_habit_ids":[]}
        self.call("POST",path,200,json=reopen)
        habits = self.client.post("/api/habits",headers=self.owner,json={"name":"Read"})
        self.assertEqual(habits.status_code,201,habits.text)
        habit = habits.json()["id"]
        manual = {"completed":True,"operation_id":str(uuid4())}
        manual = {**manual, "expected_revision": 0}
        self.call("PUT",f"habits/{habit}/checkins/{day}",200,json=manual)
        path = f"history/events?start_date={day}&end_date={day}"
        items = self.call("GET",path,200)["items"]
        self.assertEqual(sum(e["event_id"]==first["event_id"] for e in items),1)
        self.assertTrue(any(e["related_event_id"]==first["event_id"] and e["event_type"]=="task.reopen" for e in items))
        self.assertTrue(any(e["event_id"]==manual["operation_id"] for e in items))
        self.assertTrue(all("request_hash" not in e and "password_hash" not in str(e) for e in items))
        self.assertEqual(self.call("GET",path,200,other=True)["items"],[])
        unknown = self.call("GET","daily-summary?date=2024-01-01",200)
        self.assertEqual(unknown["knowledge"],"unknown")
        self.assertIsNone(unknown["task_plan"]["rate"])
        self.assertIsNone(unknown["actual_completion_count"]["value"])

    def test_daily_summary_survives_missing_history_coverage_row(self):
        # Legacy databases can reach v22 without the singleton coverage row;
        # the dashboard must not 500 (NoResultFound) on every load.
        day = business_day().isoformat()
        self.task(due=day)
        with self.engine.begin() as db:
            db.exec_driver_sql("DROP TRIGGER v14_history_coverage_delete")
            db.exec_driver_sql("DELETE FROM history_coverage")
        view = self.call("GET", f"daily-summary?date={day}", 200)
        self.assertEqual(view["date"], day)
        self.assertIn("habits", view)

    def test_legacy_daily_plan_restore_respects_unlink_and_habit_draft(self):
        day = "2024-01-01"
        headers = self.owner
        deleted = datetime(2024,1,1,tzinfo=UTC)
        with patch("app.services.habit_rules.utc_now",return_value=deleted) as clock:
            plan = self.client.post("/api/plans",headers=headers,json={"title":"Daily","date":day})
            self.assertEqual(plan.status_code,201,plan.text)
            plan_id = plan.json()["id"]
            future = (business_day(datetime.now(UTC)) + timedelta(days=1)).isoformat()
            habit = self.client.post("/api/habits",headers=headers,json={"name":"Future","effective_from":future})
            self.assertEqual(habit.status_code,201,habit.text)
            habit_id = habit.json()["id"]
            link = f"/api/habits/{habit_id}/plans/{plan_id}"
            self.assertEqual(self.client.put(link,headers=headers).status_code,204)
            self.assertEqual(self.client.delete(f"/api/plans/{plan_id}",headers=headers).status_code,204)
            self.assertEqual(self.client.put(link,headers=headers).status_code,404)
            self.assertEqual(self.client.delete(link,headers=headers).status_code,204)
            clock.return_value += timedelta(seconds=1)
            self.call("POST",f"recycle-bin/legacy-plans/{plan_id}/restore",204,
                      json=self.purge_body("legacy-plans", plan_id))
            with self.engine.connect() as db:
                self.assertEqual(db.exec_driver_sql("SELECT id FROM plans WHERE deleted_at IS NULL").all(),[(plan_id,)])
                self.assertEqual(db.exec_driver_sql("SELECT * FROM habit_plan_links").all(),[])
            self.call("DELETE",f"habits/{habit_id}",204)
            clock.return_value += timedelta(days=30)
            self.call("POST",f"recycle-bin/habits/{habit_id}/purge",200,json=self.purge_body("habits",habit_id))
            events = self.call("GET","history/events?start_date=2024-01-01&end_date=2024-02-02",200)["items"]
            deletion = next(e for e in events if e["subject_key"]==habit_id and e["event_type"]=="habit.soft-delete")
            self.assertEqual(deletion["before"]["rules"][0]["name"],"Future")

    def test_effective_habit_soft_delete_and_restore_keep_history(self):
        day = business_day().isoformat()
        habit = self.client.post("/api/habits", headers=self.owner, json={"name": "Effective"})
        self.assertEqual(habit.status_code, 201, habit.text)
        habit_id = habit.json()["id"]
        self.call("PUT", f"habits/{habit_id}/checkins/{day}", 200,
                  json={"completed": True, "operation_id": str(uuid4()), "expected_revision": 0})
        impact = self.call("GET", f"habits/{habit_id}/delete-impact", 200)
        self.assertTrue(impact["can_soft_delete"])
        self.call("DELETE", f"habits/{habit_id}", 204)
        self.assertEqual(self.client.get(f"/api/habits/{habit_id}", headers=self.owner).status_code, 404)
        recycled = self.call("GET", "recycle-bin", 200)
        self.assertTrue(any(item["kind"] == "habits" and item["id"] == habit_id for item in recycled))
        self.call("POST", f"recycle-bin/habits/{habit_id}/restore", 204,
                  json=self.purge_body("habits", habit_id))
        self.assertEqual(self.client.get(f"/api/habits/{habit_id}", headers=self.owner).status_code, 200)
        stats = self.client.get("/api/habits/stats", headers=self.owner,
                                params={"start_date": day, "end_date": day}).json()
        item = next(row for row in stats["days"][0]["items"] if row["habit_id"] == habit_id)
        self.assertTrue(item["completed"])

    def test_restore_same_name_requires_rename(self):
        first = self.client.post("/api/habits", headers=self.owner, json={"name": "晨跑"})
        self.assertEqual(first.status_code, 201, first.text)
        habit_id = first.json()["id"]
        self.call("DELETE", f"habits/{habit_id}", 204)
        second = self.client.post("/api/habits", headers=self.owner, json={"name": "晨跑"})
        self.assertEqual(second.status_code, 201, second.text)
        impact = self.call("GET", f"habits/{habit_id}/delete-impact", 200)
        self.assertTrue(impact["name_conflict"])
        body = self.purge_body("habits", habit_id)
        rejected = self.call("POST", f"recycle-bin/habits/{habit_id}/restore", 409, json=body)
        self.assertEqual(rejected["detail"]["code"], "name_conflict")
        renamed = {**self.purge_body("habits", habit_id), "new_name": "晨跑（旧）"}
        self.call("POST", f"recycle-bin/habits/{habit_id}/restore", 204, json=renamed)
        detail = self.client.get(f"/api/habits/{habit_id}", headers=self.owner)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["name"], "晨跑（旧）")

    def test_occurrence_retirement_preserves_slot_and_template_history(self):
        now = datetime(2024,1,1,tzinfo=UTC)
        day = now.date().isoformat()
        with (patch("app.services.recurring_tasks.utc_now",return_value=now),
              patch("app.services.habit_rules.utc_now",return_value=now) as clock):
            template = self.call("POST","task-templates",201,json={"title":"Repeat","frequency":"daily","anchor_date":day})
            key = template["id"]
            children = f"task-templates/{key}/occurrences"
            task = self.call("GET",children,200)[0]["task_id"]
            self.call("DELETE",f"occurrences/{task}",204)
            clock.return_value += timedelta(days=30)
            self.call("POST",f"recycle-bin/occurrences/{task}/purge",200,json=self.purge_body("occurrences",task))
            self.call("POST",children,200,json={"start_date":day,"end_date":day})
            self.assertEqual(self.call("GET",children,200),[])
            self.call("DELETE",f"task-templates/{key}",204)
            self.call("POST",f"recycle-bin/task-templates/{key}/purge",200,json=self.purge_body("task-templates",key))
        events = self.call("GET","history/events?start_date=2024-01-01&end_date=2024-02-02",200)["items"]
        self.assertTrue(any(e["subject_key"]==key and e["event_type"]=="template.create" for e in events))
        retired = next(e for e in events if e["subject_key"]==task and e["event_type"]=="entity.purge")
        self.assertEqual(retired["result"]["occurrence"]["template_id"],key)

    def test_day_plan_deduplicates_and_ignores_completion_written_next_day(self):
        day = business_day()
        key = self.task(due=day.isoformat())
        due_only = self.task(due=day.isoformat())
        self.call("POST","arrangements",201,json={"task_id":key,"arrangement_date":day.isoformat()})
        with Session(self.engine) as db,db.begin():
            db.get(Task,key).scheduled_date = day.isoformat()
        tomorrow = datetime.combine(day + timedelta(days=1),time.min,SHANGHAI)
        with Session(self.engine) as db,db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            row = db.get(Task,key)
            apply_task_action(db,row,"complete",operation_id=str(uuid4()),expected_revision=row.revision,now=tomorrow)
        with Session(self.engine) as db:
            view = read_daily(db,self.owner_id,day,tomorrow + timedelta(minutes=1))
            self.assertEqual(view["knowledge"],"known")
            self.assertEqual(view["task_plan"],{"done":0,"total":1,"rate":0,"unknown_count":0,"reason":None})
            self.assertEqual({item["id"] for item in view["due_tasks"]},{key,due_only})
            self.assertEqual(view["planned_tasks"][0]["sources"],["scheduled","arrangement"])
            self.assertEqual(view["actual_completion_count"]["value"],0)
            next_day = read_daily(db,self.owner_id,tomorrow.date(),tomorrow + timedelta(minutes=1))
            self.assertEqual(next_day["actual_completion_count"]["value"],1)
            self.assertEqual(next_day["task_plan"]["total"],0)


class HistoryMigrationV14Tests(unittest.TestCase):
    def test_upgrade_chains_and_interruption(self):
        self.enterContext(patch.object(migrations, "CURRENT_VERSION", 14))
        for version in (0,5,9,10,11,12,13):
            with self.subTest(version=version), TemporaryDirectory() as folder:
                path = Path(folder,"test.sqlite")
                engine = create_db_engine(f"sqlite:///{path.as_posix()}")
                try:
                    with engine.begin() as db:
                        db.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")
                    if version:
                        with patch.object(migrations,"CURRENT_VERSION",5):
                            migrations.migrate(engine)
                        with engine.begin() as db:
                            db.exec_driver_sql("INSERT INTO users(id,username,password_hash) VALUES (1,'owner','fixture')")
                            db.exec_driver_sql("INSERT INTO plans(id,user_id,title,plan_date) VALUES ('daily',1,'Old','2024-01-01')")
                            db.exec_driver_sql("INSERT INTO habits VALUES ('h',1,'Habit',NULL,'2024-01-01')")
                            db.exec_driver_sql("INSERT INTO habit_checkins VALUES ('h','2024-01-01')")
                            db.exec_driver_sql("""INSERT INTO tasks(id,user_id,title,status,created_at,updated_at)
                                VALUES ('t',1,'Old','done',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
                            db.exec_driver_sql("INSERT INTO history_snapshots VALUES ('s',1,'2024-01-01',1,'{}',CURRENT_TIMESTAMP)")
                        with patch.object(migrations,"CURRENT_VERSION",version):
                            migrations.migrate(engine)
                    previous = path.read_bytes()
                    upgrade = migrations._MIGRATIONS[14]

                    def interrupted(db):
                        upgrade(db)
                        raise KeyboardInterrupt()

                    with patch.dict(migrations._MIGRATIONS,{14:interrupted}), self.assertRaises(KeyboardInterrupt):
                        migrations.migrate(engine)
                    self.assertEqual(path.read_bytes(),previous)
                    self.assertEqual(migrations.migrate(engine),14)
                    verify_database(path,14)
                    if version:
                        with engine.connect() as db:
                            self.assertEqual(db.exec_driver_sql("SELECT id,deleted_at FROM plans").all(),[("daily",None)])
                            self.assertEqual(db.exec_driver_sql("SELECT id,completed_at FROM tasks").all(),[("t",None)])
                            self.assertEqual(db.exec_driver_sql("SELECT payload FROM history_snapshots").all(),[("{}",)])
                            self.assertEqual(db.exec_driver_sql("SELECT habit_id,kind FROM habit_checkin_sources").all(),[("h","legacy")])
                            self.assertEqual(db.exec_driver_sql("SELECT COUNT(*) FROM plan_tasks").scalar_one(),0)
                finally:
                    engine.dispose()
