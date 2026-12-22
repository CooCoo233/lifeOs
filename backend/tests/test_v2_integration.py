"""Joint acceptance using public APIs for all business setup and assertions."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from tests.test_history_recycle_v14 import restore_body

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, HabitCheckinSource, Task, TaskTemplateRevision
from app.services import core_api
from app.services.habit_rules import business_day
from tests import test_history_snapshot_api as fixture


class V2IntegrationTests(unittest.TestCase):
    setUpClass = classmethod(fixture.HistorySnapshotApiTests.setUpClass.__func__)
    setUp = fixture.HistorySnapshotApiTests.setUp
    running_app = staticmethod(fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(fixture.HistorySnapshotApiTests.bearer)

    def call(self,method,path,code=200,*,body=None,other=False):
        path = path if path.startswith("/api/") else f"/api/v2/{path}"
        response = self.client.request(method,path,headers=self.other if other else self.owner,json=body)
        self.assertEqual(response.status_code,code,response.text)
        return response.json() if response.content else None

    def create(self,collection,**data):
        return self.call("POST",collection,201,body=data)

    def plan(self,name="Plan",**data):
        return self.create("plans",name=name,kind="staged",start_date=business_day().isoformat(),**data)

    def task(self,title="Task",**data):
        return self.create("tasks",title=title,**data)

    def action(self,kind,row,action,code=200,**data):
        return self.call("POST",f"{kind}/{row['id']}/actions",code,body={
            "action":action,"operation_id":str(uuid4()),"expected_revision":row["revision"],**data,
        })

    def relation(self,parent,kind,first,target,second,**data):
        self.call("PUT",f"{parent}/{first['id']}/{target}/{second['id']}",204,
                  body=({"phase_id":None,**data} if kind=="phase" else None))

    def test_a_goal_to_task_through_two_distinct_phases(self):
        today = business_day().isoformat()
        goal = self.create("goals",name="Goal",target_date=today)
        self.assertTrue(goal["needs_review"])
        milestone = self.create(f"goals/{goal['id']}/milestones",name="Checkpoint")
        one = self.plan("One",enable_phases=True)
        two = self.plan("Two")
        default = self.call("GET",f"plans/{one['id']}/phases")[0]
        self.assertEqual((default["id"],default["start_date"]),(one["default_phase_id"],one["start_date"]))
        other = self.create(f"plans/{two['id']}/phases",name="Other",start_date=today)
        item = self.task(scheduled_date=today)
        for plan,phase in ((one,default),(two,other)):
            self.relation("goals","link",goal,"plans",plan)
            self.relation("plans","phase",plan,"tasks",item,phase_id=phase["id"])
        self.relation("milestones","link",milestone,"plans",one)
        self.call("PUT",f"plans/{one['id']}/tasks/{item['id']}",422,
                  body={"phase_id":other["id"],"expected_phase_id":default["id"]})
        done = self.action("tasks",item,"complete",selected_habit_ids=[])
        self.assertEqual(self.call("GET",f"operations/{done['event_id']}"),done)
        for plan,phase in ((one,default),(two,other)):
            edges = self.call("GET",f"plans/{plan['id']}/tasks")
            self.assertEqual([(edge["task_id"],edge["phase_id"],edge["status"]) for edge in edges],
                             [(item["id"],phase["id"],"completed")])
            self.assertEqual(self.call("GET",f"plans/{plan['id']}/progress")["completion"],
                             {"done":1,"total":1,"rate":100})
        progress = self.call("GET",f"goals/{goal['id']}/progress")
        self.assertEqual(progress["completion"],{"done":1,"total":1,"rate":100})
        self.assertEqual({entry["reason"] for entry in progress["contributions"]},{None,"checkpoint"})
        self.assertEqual(self.call("GET",f"goals/{goal['id']}/milestones")[0]["completed"],False)
        pending = self.action("goals",goal,"evaluate")
        self.assertEqual(self.call("GET",f"goals/{goal['id']}")["confirmation"],"pending")
        self.action("goals",{**goal,"revision":pending["revision"]},"confirm")
        confirmed = self.call("GET",f"goals/{goal['id']}")
        self.assertEqual((confirmed["confirmation"],confirmed["completed_on"],confirmed["needs_review"]),
                         ("completed",today,False))
        self.action("plans",one,"confirm")
        self.assertEqual(self.call("GET",f"phases/{default['id']}")["confirmation"],"active")
        self.assertEqual(self.call("GET",f"tasks/{item['id']}")["status"],"completed")

    def test_audit_projection_deduplicates_before_pagination_and_keeps_raw_events(self):
        day = business_day().isoformat()
        plan = self.plan(end_date=day)
        action = self.action("plans", plan, "evaluate")
        self.call("PATCH", f"plans/{plan['id']}", body={
            "expected_revision": action["revision"], "name": "Independent edit",
        })
        other_plan = self.call("POST", "plans", 201, other=True,
                               body={"name": "Other", "kind": "staged", "start_date": day})
        other_action = self.call("POST", f"plans/{other_plan['id']}/actions", other=True, body={
            "action": "start", "operation_id": str(uuid4()), "expected_revision": other_plan["revision"],
        })
        query = (f"history/events?start_date={day}&end_date={day}"
                 "&subject_kind=project_plan&event_type=entity.update&limit=1")
        first = self.call("GET", query)
        self.assertIsNotNone(first["next_cursor"])
        second = self.call("GET", query + "&cursor=" + first["next_cursor"])
        self.assertIsNone(second["next_cursor"])
        items = first["items"] + second["items"]
        self.assertEqual(len(items), 2)
        for item in items:
            self.assertEqual(item["subject_key"], plan["id"])
        receipt = next(item for item in items if item["event_id"] == action["event_id"])
        self.assertEqual((receipt["knowledge"], receipt["actor_kind"], receipt["result"]), ("recorded", "system", action))
        observed = next(item for item in items if item is not receipt)
        self.assertEqual((observed["knowledge"], observed["after"]["name"]), ("observed", "Independent edit"))
        other_page = self.call("GET", query, other=True)
        self.assertEqual([item["event_id"] for item in other_page["items"]], [other_action["event_id"]])
        self.assertIsNone(other_page["next_cursor"])
        self.assertEqual(self.call("GET", "operations/" + action["event_id"]), action)
        with Session(self.engine) as db:
            raw = db.scalars(select(AuditEvent).where(
                AuditEvent.subject_key == plan["id"], AuditEvent.event_type == "entity.update",
            )).all()
            self.assertEqual(len(raw), 3)
            self.assertIn(action["event_id"], {entry.id for entry in raw})

    def test_template_restore_keeps_revision_boundary_and_shows_only_its_receipt(self):
        day = business_day().isoformat()
        template = self.create("task-templates", title="Restore series", frequency="daily", anchor_date=day)
        key = template["id"]
        path = f"task-templates/{key}"
        self.call("DELETE", path, 204)
        command = restore_body(self.client, self.owner, path)
        self.call("POST", f"recycle-bin/{path}/restore", 204, body=command)
        events = self.call("GET", f"history/events?start_date={day}&end_date={day}&subject_kind=task_template")["items"]
        selected = [item for item in events if item["subject_key"] == key]
        self.assertEqual({item["event_type"] for item in selected}, {"template.create", "template.delete", "entity.restore"})
        self.assertEqual(len(selected), 3)
        self.assertIn(command["operation_id"], {item["event_id"] for item in selected})
        with Session(self.engine) as db:
            self.assertEqual(db.get(TaskTemplateRevision, (key, command["expected_revision"] + 1)).event, "restore")

    def test_goal_uses_current_evidence_from_plans_sharing_a_task(self):
        goal = self.create("goals",name="Shared goal")
        plan, other = self.plan("First"), self.plan("Second")
        task = self.task()
        for parent in (plan, other):
            self.relation("goals","link",goal,"plans",parent)
            self.relation("plans","phase",parent,"tasks",task)

        goal_path = f"goals/{goal['id']}"
        self.assertFalse(self.call("GET",goal_path)["confirmation_eligible"])
        completed = self.action("tasks",task,"complete",selected_habit_ids=[])
        for parent in (plan, other):
            self.assertTrue(self.call("GET",f"plans/{parent['id']}")["confirmation_eligible"])
            self.action("plans",parent,"evaluate")
        self.assertTrue(self.call("GET",goal_path)["confirmation_eligible"])
        self.assertEqual(self.call("GET",goal_path+"/progress")["completion"],{"done":1,"total":1,"rate":100})

        task_path = f"tasks/{task['id']}"
        self.action("tasks",self.call("GET",task_path),"reopen",target_completion_id=completed["event_id"])
        for parent in (plan, other):
            details = self.call("GET",f"plans/{parent['id']}")
            self.assertEqual(details["confirmation"],"pending")
            self.assertFalse(details["confirmation_eligible"])
        self.assertFalse(self.call("GET",goal_path)["confirmation_eligible"])
        self.action("goals",goal,"evaluate",409)
        self.assertEqual(self.call("GET",goal_path+"/progress")["completion"],{"done":0,"total":1,"rate":0})

        self.action("tasks",self.call("GET",task_path),"complete",selected_habit_ids=[])
        self.assertTrue(self.call("GET",goal_path)["confirmation_eligible"])
        self.call("DELETE",f"plans/{plan['id']}/tasks/{task['id']}",204)
        self.assertFalse(self.call("GET",goal_path)["confirmation_eligible"])
        self.assertEqual(self.call("GET",goal_path+"/progress")["completion"],{"done":1,"total":1,"rate":100})
        self.relation("plans","phase",plan,"tasks",task)
        self.assertTrue(self.call("GET",goal_path)["confirmation_eligible"])
        self.assertEqual(self.call("GET",goal_path)["confirmation"],"active")

    def test_phase_evidence_and_independent_user_confirmations(self):
        goal = self.create("goals",name="Phased goal")
        plan = self.plan(enable_phases=True)
        phase_path = f"phases/{plan['default_phase_id']}"
        phase = self.call("GET",phase_path)
        plan_path = f"plans/{plan['id']}"
        goal_path = f"goals/{goal['id']}"
        self.relation("goals","link",goal,"plans",plan)
        self.assertFalse(self.call("GET",plan_path)["confirmation_eligible"])
        self.assertFalse(self.call("GET",goal_path)["confirmation_eligible"])

        task = self.task()
        task_path = f"tasks/{task['id']}"
        self.relation("plans","phase",plan,"tasks",task,phase_id=phase["id"])
        done = self.action("tasks",task,"complete",selected_habit_ids=[])
        self.action("phases",phase,"evaluate")
        self.assertTrue(self.call("GET",plan_path)["confirmation_eligible"])
        self.action("tasks",self.call("GET",task_path),"hold")
        self.assertFalse(self.call("GET",phase_path)["confirmation_eligible"])
        self.assertFalse(self.call("GET",plan_path)["confirmation_eligible"])
        self.assertFalse(self.call("GET",goal_path)["confirmation_eligible"])
        self.action("tasks",self.call("GET",task_path),"resume")
        self.assertTrue(self.call("GET",plan_path)["confirmation_eligible"])

        self.action("phases",self.call("GET",phase_path),"confirm")
        self.action("tasks",self.call("GET",task_path),"reopen",target_completion_id=done["event_id"])
        self.assertEqual(self.call("GET",phase_path)["confirmation"],"completed")
        self.assertTrue(self.call("GET",plan_path)["confirmation_eligible"])
        self.action("plans",self.call("GET",plan_path),"confirm")
        self.call("DELETE",f"plans/{plan['id']}/tasks/{task['id']}",204)
        self.assertEqual(self.call("GET",plan_path)["confirmation"],"completed")
        self.assertTrue(self.call("GET",goal_path)["confirmation_eligible"])
        self.assertEqual(self.call("GET",goal_path)["confirmation"],"active")

    def test_b_two_completion_events_and_manual_habit_source(self):
        day = business_day().isoformat()
        habit = self.create("/api/habits",name="Daily")
        item = self.task()
        self.relation("tasks","link",item,"habits",habit)
        options = self.call("GET",f"tasks/{item['id']}/completion-options")
        self.assertEqual([candidate["selected"] for candidate in options["candidates"]],[True])
        self.call("PATCH",f"/api/tasks/{item['id']}",409,body={"status":"done","title":"Must roll back"})
        self.assertEqual(self.call("GET",f"tasks/{item['id']}")["title"],item["title"])
        first = self.action("tasks",item,"complete",selected_habit_ids=[habit["id"]])
        self.assertEqual(first["habit_results"][0]["status"],"generated")
        manual = self.call("PUT",f"habits/{habit['id']}/checkins/{day}",body={
            "operation_id":str(uuid4()),"completed":True,"expected_revision":1,
        })
        kept = self.action("tasks",{**item,"revision":first["task_revision"]},"reopen",
                           target_completion_id=first["event_id"])
        self.assertEqual(kept["habit_results"][0]["reason"],"keep")
        second = self.action("tasks",{**item,"revision":kept["task_revision"]},"complete",
                             selected_habit_ids=[habit["id"]])
        self.assertEqual(second["habit_results"][0]["status"],"supported")
        self.assertNotEqual(first["event_id"],second["event_id"])
        reverted = self.action("tasks",{**item,"revision":second["task_revision"]},"reopen",
                               target_completion_id=second["event_id"],undo_habit_ids=[habit["id"]])
        self.assertEqual(reverted["habit_results"][0]["reason"],"other_sources")
        stats = self.call("GET",f"/api/habits/stats?start_date={day}&end_date={day}")
        self.assertEqual(stats["completion"]["done"],1)
        with Session(self.engine) as db:
            sources = db.scalars(select(HabitCheckinSource).where(HabitCheckinSource.habit_id==habit["id"],
                                                                HabitCheckinSource.user_id==self.owner_id))
            self.assertEqual({(source.kind,source.source_event_id,source.released_by) for source in sources},
                             {("manual",manual["operation_id"],None),("task",first["event_id"],None),
                              ("task",second["event_id"],reverted["event_id"])})
        for event in (first,second,manual):
            receipt = self.call("GET",f"operations/{event.get('event_id',event.get('operation_id'))}")
            if "checkin" in receipt:
                self.assertTrue(receipt["replayed"])
                self.assertEqual({k: v for k, v in receipt.items() if k not in ("replayed", "current")},
                                 {k: v for k, v in event.items() if k not in ("replayed", "current")})
                self.assertEqual(receipt["current"], event["current"])
            else:
                self.assertEqual(receipt, event)

    def test_c_occurrence_completion_survives_template_change(self):
        today = business_day()
        template = self.create("task-templates",title="Original title",frequency="daily",anchor_date=today.isoformat())
        template_path = f"task-templates/{template['id']}"
        occurrence = self.call("GET",template_path+"/occurrences")[0]
        item = self.call("GET",f"tasks/{occurrence['task_id']}")
        plan = self.plan()
        habit = self.create("/api/habits",name="Daily")
        self.relation("plans","phase",plan,"habits",habit)
        self.relation("plans","phase",plan,"tasks",item)
        self.relation("tasks","link",item,"habits",habit)
        arrangement = self.create("arrangements",task_id=item["id"],arrangement_date=today.isoformat())
        day_path = f"daily-plan?date={today}"
        self.assertEqual(self.call("GET",day_path)["tasks"][0]["sources"],["scheduled","arrangement"])
        completion = self.action("tasks",item,"complete",selected_habit_ids=[habit["id"]])
        patched = self.call("PATCH",template_path,body={"title":"Updated template","scope":"future",
                                                       "expected_revision":template["revision"]})
        self.assertIn(item["id"],patched["preserved_task_ids"])
        outcome = self.call("GET",f"tasks/{item['id']}")
        self.assertEqual((outcome["title"],outcome["completed_at"]),("Original title",completion["completed_at"]))
        self.assertEqual(self.call("GET",day_path)["tasks"],[])
        self.assertEqual(self.call("GET",day_path+"&view=all")["tasks"][0]["arrangement_id"],arrangement["id"])
        self.assertEqual(self.call("GET",template_path+"/occurrences")[0]["slot_key"],occurrence["slot_key"])
        self.assertEqual(self.call("GET",f"operations/{completion['event_id']}"),completion)
        self.assertEqual(self.call("GET",f"/api/habits/stats?start_date={today}&end_date={today}")
                         ["completion"]["done"],1)

    def test_d_history_restore_and_final_recovery_through_public_api(self):
        today = business_day()
        tomorrow = today+timedelta(days=1)
        item = self.task(scheduled_date=today.isoformat())
        plans = [self.plan("One"),self.plan("Two")]
        for plan in plans:
            self.relation("plans","phase",plan,"tasks",item)
        edges = [self.create("arrangements",task_id=item["id"],arrangement_date=day.isoformat())
                 for day in (today,tomorrow)]
        self.create("/api/plans",date=tomorrow.isoformat(),title="Legacy")
        self.action("tasks",item,"complete",selected_habit_ids=[])
        self.assertEqual(self.call("GET",f"daily-plan?date={tomorrow}")["tasks"],[])
        calendar = self.call("GET",f"daily-plan?date={tomorrow}&view=all")
        self.assertEqual(calendar["tasks"][0]["arrangement_id"],edges[1]["id"])
        self.assertEqual(calendar["legacy_plans"][0]["title"],"Legacy")
        d1 = "/api/v3/history/snapshots"
        frozen = self.create(d1,date=today.isoformat())
        task = item["id"]
        old = datetime(2024,1,1,tzinfo=UTC)
        with patch("app.services.habit_rules.utc_now",return_value=old) as clock:
            self.call("DELETE",f"tasks/{task}",204)
            self.call("GET",f"tasks/{task}",404)
            clock.return_value += timedelta(seconds=1)
            self.call("POST",f"recycle-bin/tasks/{task}/restore",204, body=restore_body(self.client, self.owner, f"tasks/{task}"))
            self.assertEqual(self.call("GET",f"tasks/{task}")["id"],task)
            self.call("DELETE",f"tasks/{task}",204)
            timeline = self.call("GET",f"history/events?start_date=2024-01-01&end_date={today}")["items"]
            self.assertTrue(any(event["subject_key"]==task and event["event_type"]=="task.restore-from-trash"
                                for event in timeline))
            for edge in edges:
                self.call("DELETE",f"arrangements/{edge['id']}",204)
            clock.return_value += timedelta(days=30)
            impact = self.call("GET",f"tasks/{task}/delete-impact")
            request = {"operation_id":str(uuid4()),"expected_revision":impact["revision"]}
            path = f"recycle-bin/tasks/{task}/purge"
            self.call("POST",path,409,body=request)
            for plan in plans:
                self.call("DELETE",f"plans/{plan['id']}/tasks/{task}",204)
            for edge in edges:
                rev = self.call("GET",f"arrangements/{edge['id']}/delete-impact")["revision"]
                self.call("POST",f"recycle-bin/arrangements/{edge['id']}/purge",body={
                    "operation_id":str(uuid4()),"expected_revision":rev,
                })
            result = self.call("POST",path,body=request)
            self.assertEqual(self.call("POST",path,body=request),result)
            self.assertEqual(self.call("GET",f"operations/{request['operation_id']}"),result)
        self.assertEqual(self.call("GET",f"{d1}/{today}"),frozen)
        self.assertEqual(self.call("GET",f"history/snapshots/{today}")["schema_version"],2)
        self.assertEqual(self.call("GET",f"/api/history/snapshots/{today}")["schema_version"],1)
        for plan in plans:
            self.assertEqual(self.call("GET",f"plans/{plan['id']}/tasks"),[])
        with Session(self.engine) as db:
            self.assertIsNone(db.get(Task,task))
            self.assertIsNotNone(db.get(AuditEvent,request["operation_id"]))
            self.assertEqual(db.connection().exec_driver_sql("PRAGMA foreign_key_check").all(),[])

    def test_e_frozen_goal_progress_rules_and_receipts(self):
        goal = self.create("goals",name="Progress")
        one,two,empty,pending = [self.plan(name) for name in ("First","Second","Empty","Due")]
        # A Plan due today can be proposed for confirmation with an empty Task set.
        pending = self.call("PATCH",f"plans/{pending['id']}",body={"expected_revision":pending["revision"],
                                                                     "end_date":business_day().isoformat()})
        self.action("plans",pending,"evaluate")
        self.action("plans",empty,"confirm")
        tasks = [self.task(title) for title in ("Shared","Hold","Skip","Archive")]
        for item,action in zip(tasks,("complete","hold","skip","archive")):
            self.action("tasks",item,action,**({"selected_habit_ids":[]} if action=="complete" else {}))
            self.relation("plans","phase",one,"tasks",item)
        self.relation("plans","phase",two,"tasks",tasks[0])
        self.relation("goals","link",goal,"tasks",tasks[0])
        for plan in (one,two,empty,pending):
            self.relation("goals","link",goal,"plans",plan)
        independent = self.create(f"goals/{goal['id']}/milestones",name="Independent")
        checkpoint = self.create(f"goals/{goal['id']}/milestones",name="Linked")
        for item in (independent,checkpoint):
            self.action("milestones",item,"confirm")
        self.relation("milestones","link",checkpoint,"plans",one)
        progress = self.call("GET",f"goals/{goal['id']}/progress")
        self.assertEqual(progress["completion"],{"done":3,"total":4,"rate":75})
        shared = next(item for item in progress["contributions"] if item["id"]==tasks[0]["id"])
        self.assertEqual(len(shared["paths"]),3)
        self.assertEqual([item["id"] for item in progress["contributions"] if item["type"]=="taskless_plan"],
                         [empty["id"]])
        frozen = self.create(f"goals/{goal['id']}/progress-snapshots")
        for unit in ("week","month"):
            self.assertEqual(self.call("GET",f"goals/{goal['id']}/progress-snapshots?period={unit}"),[frozen])

    def test_crud_validation_scoping_and_openapi(self):
        day = business_day().isoformat()
        categories = self.call("GET","categories")
        other_category = self.call("GET","categories",other=True)[0]["id"]
        self.call("POST","goals",404,body={"name":"Foreign category","category_id":other_category})
        self.call("POST","goals",422,body={"name":"Impersonation","user_id":self.other_id})
        self.call("POST","plans",422,body={"name":"Dates","kind":"staged","start_date":"2024-02-29",
                                            "end_date":"2024-02-28"})
        goal = self.create("goals",name="Goal",category_id=categories[0]["id"])
        path = f"goals/{goal['id']}"
        self.call("GET",path,404,other=True)
        self.call("PATCH",path,404,body={"expected_revision":1,"name":"Spoof"},other=True)
        self.call("POST",path+"/milestones",404,body={"name":"Spoof"},other=True)
        changed = self.call("PATCH",path,body={"expected_revision":1,"name":"Renamed","category_id":None})
        self.assertEqual(changed["revision"],2)
        self.call("PATCH",path,409,body={"expected_revision":1,"name":"Stale"})
        self.assertEqual(self.call("GET","goals?life=not_started&limit=1&offset=0")[0]["name"],"Renamed")
        self.assertEqual(self.call("GET","goals?offset=1"),[])
        plan = self.plan(enable_phases=True)
        phase = self.call("GET",f"phases/{plan['default_phase_id']}")
        phase = self.call("PATCH",f"phases/{phase['id']}",body={"expected_revision":1,"position":1,"name":"Second"})
        self.action("phases",phase,"archive")
        self.assertEqual(self.call("GET",f"phases/{phase['id']}")["life"],"archived")
        self.assertEqual(self.call("GET",f"plans/{plan['id']}/phases"),[])
        self.assertEqual(self.call("GET",f"plans/{plan['id']}/phases?life=archived")[0]["id"],phase["id"])
        task = self.task(due=day)
        self.call("PUT",f"plans/{plan['id']}/tasks/{task['id']}",404,other=True,body={"phase_id":None})
        self.call("POST","arrangements",404,other=True,body={"task_id":task["id"],"arrangement_date":day})
        patch_body = {"expected_revision":1,"scheduled_date":day}
        task = self.call("PATCH",f"tasks/{task['id']}",body=patch_body)
        self.assertNotIn("user_id",task)
        self.assertEqual(self.call("GET",f"tasks?due={day}&scheduled_date={day}")[0]["id"],task["id"])
        self.call("DELETE",path,204)
        self.call("GET",path,404)
        self.call("POST",f"recycle-bin/{path}/restore",204, body=restore_body(self.client, self.owner, f"{path}"))
        self.assertEqual(self.call("GET",path)["id"],goal["id"])
        schema = self.client.get("/openapi.json").json()
        for relationship, parameter, component in (("tasks", "task_id", "PlanTaskUpdate"),
                                                   ("habits", "habit_id", "PlanHabitUpdate")):
            endpoint = f"/api/v2/plans/{{plan_id}}/{relationship}/{{{parameter}}}"
            ref = schema["paths"][endpoint]["put"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            self.assertEqual(ref, "#/components/schemas/" + component)
            dto = schema["components"]["schemas"][component]
            self.assertEqual(set(dto["properties"]), {"phase_id", "expected_phase_id"})
            self.assertEqual(dto["required"], ["phase_id"])
            self.assertFalse(dto["additionalProperties"])
        for path,verb,code in (("/api/v2/goals","post","201"),("/api/v2/plans/{key}/phases","post","201"),
                               ("/api/v2/tasks/{key}","patch","200"),("/api/v2/daily-plan","get","200"),
                               ("/api/v2/arrangements/{key}","get","200"),
                               ("/api/v3/history/snapshots/{date}","get","200")):
            self.assertIn("schema",schema["paths"][path][verb]["responses"][code]["content"]["application/json"])
        self.assertIn("discriminator",schema["paths"]["/api/v2/tasks/{task_id}/actions"]["post"]
                      ["requestBody"]["content"]["application/json"]["schema"])
        patch_errors = schema["paths"]["/api/v2/tasks/{key}"]["patch"]["responses"]
        self.assertEqual(set(patch_errors),{"200","401","404","409","422","503"})
        self.assertEqual(patch_errors["422"]["content"]["application/json"]["schema"]["$ref"],
                         "#/components/schemas/ErrorResponse")

    def test_lifecycle_conflicts_snooze_and_decline_until_evidence_changes(self):
        goal = self.create("goals",name="Lifecycle")
        key = goal["id"]
        path = f"goals/{key}"
        first = self.create(path+"/milestones",name="Trigger")
        self.action("goals",goal,"evaluate",409)
        self.action("milestones",first,"confirm")
        pending = self.action("goals",goal,"evaluate")
        goal = self.call("GET",path)
        self.assertTrue(goal["reminder_due"])
        self.action("goals",goal,"snooze")
        goal = self.call("GET",path)
        self.assertEqual(goal["remind_on"],(business_day()+timedelta(days=7)).isoformat())
        self.assertFalse(goal["reminder_due"])
        self.action("goals",goal,"decline")
        goal = self.call("GET",path)
        self.assertEqual((goal["life"],goal["confirmation"]),("in_progress","active"))
        self.action("goals",goal,"evaluate",409)
        new = self.create(path+"/milestones",name="Another condition")
        self.action("milestones",new,"confirm")
        self.action("goals",goal,"pause")
        goal = self.call("GET",path)
        self.assertFalse(goal["confirmation_eligible"])
        self.action("goals",goal,"resume")
        self.assertEqual(self.call("GET",path)["confirmation"],"pending")
        self.assertEqual(self.call("GET",f"operations/{pending['event_id']}"),pending)
        task = self.task()
        path = f"tasks/{task['id']}"
        for action,status in (("start","in_progress"),("hold","on_hold"),("archive","archived"),("resume","in_progress"),
                              ("skip","skipped"),("restore-skip","not_started"),("complete","completed")):
            options = {"restored_life":"not_started"} if action=="restore-skip" else (
                {"selected_habit_ids":[]} if action=="complete" else {})
            self.action("tasks",task,action,**options)
            task = self.call("GET",path)
            self.assertEqual(task["status"],status)

    def test_concurrent_lifecycle_receipts_and_injected_rollback(self):
        goal = self.create("goals",name="Race")
        path = f"/api/v2/goals/{goal['id']}/actions"
        request = {"action":"start","expected_revision":1,"operation_id":str(uuid4())}
        standard = core_api.record_event

        def fail_after_receipt(*a,**kw):
            standard(*a,**kw)
            raise RuntimeError("fault after receipt insert")

        with patch.object(core_api,"record_event",side_effect=fail_after_receipt), self.assertRaises(RuntimeError):
            self.client.post(path,headers=self.owner,json=request)
        self.call("GET",f"operations/{request['operation_id']}",404)
        self.assertEqual(self.call("GET",f"goals/{goal['id']}")["revision"],1)
        barrier = Barrier(3)

        def submit(payload):
            barrier.wait(timeout=5)
            return self.client.post(path,headers=self.owner,json=payload)

        competing = {**request,"operation_id":str(uuid4())}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(submit,data) for data in (request,request,competing)]
            responses = [future.result(timeout=15) for future in futures]
        if responses[2].status_code==200:
            self.assertEqual([result.status_code for result in responses],[409,409,200])
        else:
            self.assertEqual([result.status_code for result in responses],[200,200,409])
            self.assertEqual(responses[0].json(),responses[1].json())
        with Session(self.engine) as db:
            events = db.scalars(select(AuditEvent).where(AuditEvent.id.in_(
                (request["operation_id"],competing["operation_id"]),
            ))).all()
            self.assertEqual(len(events),1)
            self.assertEqual(events[0].user_id,self.owner_id)

    def test_single_occurrence_revision_protects_unified_task_edit(self):
        today = business_day().isoformat()
        template = self.create("task-templates",title="Daily",frequency="daily",anchor_date=today)
        path = f"task-templates/{template['id']}"
        self.assertEqual(self.call("GET",path),template)
        self.call("GET",path,404,other=True)
        occurrence = self.call("GET",path+"/occurrences")[0]
        task_path = f"tasks/{occurrence['task_id']}"
        latest = self.call("PATCH",task_path,body={"title":"Independent","expected_revision":occurrence["revision"]})
        payload = {"scope":"current","expected_revision":template["revision"],"boundary_task_id":latest["id"],
                   "expected_task_revision":occurrence["revision"],"title":"Stale"}
        self.call("PATCH",path,409,body=payload)
        self.assertEqual(self.call("GET",task_path)["title"],"Independent")
        self.call("PATCH",path,body={**payload,"expected_task_revision":latest["revision"],"title":"Fresh"})
        self.assertEqual(self.call("GET",task_path)["title"],"Fresh")
