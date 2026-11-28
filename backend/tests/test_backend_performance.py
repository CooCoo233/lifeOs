"""Query budgets and semantic regression cases for the v15 read paths."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event

from app.services import daily_history
from app.services.habit_rules import business_day
from tests import test_history_snapshot_api as history_fixture


class ReadPerformanceTests(unittest.TestCase):
    setUpClass = classmethod(history_fixture.HistorySnapshotApiTests.setUpClass.__func__)
    setUp = history_fixture.HistorySnapshotApiTests.setUp
    running_app = staticmethod(history_fixture.HistorySnapshotApiTests.running_app)
    bearer = staticmethod(history_fixture.HistorySnapshotApiTests.bearer)

    def request(self, method, path, status=200, body=None):
        reply = self.client.request(method, "/api/v2/" + path, headers=self.owner, json=body)
        self.assertEqual(reply.status_code, status, reply.text)
        return reply.json() if reply.content else None

    def bounded_read(self, path, budget):
        statements = []

        def count(_connection, _cursor, statement, *_):
            statements.append(statement)

        event.listen(self.engine, "before_cursor_execute", count)
        try:
            result = self.request("GET", path)
        finally:
            event.remove(self.engine, "before_cursor_execute", count)
        self.assertLessEqual(len(statements), budget, path)
        return result

    def test_lists_share_page_evidence_and_preserve_decline_and_parent_rules(self):
        today = business_day().isoformat()
        plan = self.request("POST", "plans", 201, {"name": "Plan", "kind": "staged", "start_date": today})
        path = f"plans/{plan['id']}"
        for number in range(12):
            self.request("POST", path + "/phases", 201, {
                "name": f"Phase {number}", "start_date": today, "end_date": today, "position": number,
            })
            goal = self.request("POST", "goals", 201, {"name": f"Goal {number}"})
            self.request("PUT", f"goals/{goal['id']}/{path}", 204)
        page = self.bounded_read(path + "/phases?offset=2&limit=5", 7)
        self.assertEqual([item["position"] for item in page], [2, 3, 4, 5, 6])
        for item in page:
            self.assertEqual(item, self.request("GET", f"phases/{item['id']}"))
        self.assertTrue(all(item["confirmation_eligible"] for item in page))
        goal = self.request("GET", "goals?limit=1")[0]
        command_path = f"goals/{goal['id']}/actions"
        evaluated = self.request("POST", command_path, body={
            "action": "evaluate", "expected_revision": goal["revision"], "operation_id": str(uuid4()),
        })
        self.request("POST", command_path, body={
            "action": "decline", "expected_revision": evaluated["revision"], "operation_id": str(uuid4()),
        })
        goals = self.bounded_read("goals?limit=12", 8)
        self.assertFalse(goals[0]["confirmation_eligible"])
        self.assertEqual(goals[0], self.request("GET", f"goals/{goal['id']}"))
        self.assertTrue(all(item["confirmation_eligible"] for item in goals[1:]))
        self.assertEqual(self.bounded_read("plans?limit=12", 7), [self.request("GET", path)])

    def test_edge_and_recycle_queries_are_bounded_and_impact_matches(self):
        today = business_day().isoformat()
        plan = self.request("POST", "plans", 201, {"name": "Plan", "kind": "staged", "start_date": today})
        for number in range(12):
            task = self.request("POST", "tasks", 201, {"title": f"Task {number}"})
            self.request("PUT", f"plans/{plan['id']}/tasks/{task['id']}", 204, {"phase_id": None})
            self.request("DELETE", f"tasks/{task['id']}", 204)
        edges = self.bounded_read(f"plans/{plan['id']}/tasks", 4)
        recycled = self.bounded_read("recycle-bin", 17)
        self.assertEqual({edge["task_id"] for edge in edges}, {item["id"] for item in recycled})
        self.assertTrue(all(edge["status"] == "deleted" for edge in edges))
        for item in recycled:
            self.assertEqual(item, self.request("GET", f"tasks/{item['id']}/delete-impact"))
            self.assertIn({"type": "plan_tasks", "count": 1, "field": "task_id"}, item["references"])

    def test_daily_projection_replays_moves_and_unlinks_without_decoding_unrelated_events(self):
        today = business_day()
        day = today.isoformat()
        tomorrow = (today + timedelta(days=1)).isoformat()
        for number in range(18):
            self.request("POST", "tasks", 201, {"title": f"Unrelated {number}", "scheduled_date": tomorrow})
        task = self.request("POST", "tasks", 201, {"title": "Kept", "scheduled_date": day})
        moved = self.request("POST", "tasks", 201, {"title": "Moved", "scheduled_date": day})
        self.request("PATCH", f"tasks/{moved['id']}", body={"scheduled_date": tomorrow, "expected_revision": moved["revision"]})
        arrangement = self.request("POST", "arrangements", 201, {"task_id": moved["id"], "arrangement_date": day})
        self.request("PATCH", f"arrangements/{arrangement['id']}", body={
            "arrangement_date": tomorrow, "expected_revision": arrangement["revision"],
        })
        plan = self.request("POST", "plans", 201, {"name": "Plan", "kind": "staged", "start_date": day})
        edge = f"plans/{plan['id']}/tasks/{task['id']}"
        self.request("PUT", edge, 204, {"phase_id": None})
        self.request("DELETE", edge, 204)
        with patch.object(daily_history, "loads", wraps=daily_history.loads) as decoded:
            result = self.request("GET", "daily-summary?date=" + day)
        self.assertEqual([item["id"] for item in result["planned_tasks"]], [task["id"]])
        self.assertEqual(result["task_paths"], {})
        self.assertEqual(result["arrangements"], [])
        self.assertLess(decoded.call_count, 12)

    def test_goal_habit_edges_select_only_the_rule_effective_today(self):
        today = business_day()
        tomorrow = (today + timedelta(days=1)).isoformat()
        goal = self.request("POST", "goals", 201, {"name": "Goal"})
        edge = f"goals/{goal['id']}/habits"
        expected = {}
        for name, effective, status in (("Active", today.isoformat(), "active"), ("Draft", tomorrow, "draft")):
            response = self.client.post("/api/habits", headers=self.owner,
                                        json={"name": name, "effective_from": effective})
            self.assertEqual(response.status_code, 201, response.text)
            habit = response.json()["id"]
            self.request("PUT", f"{edge}/{habit}", 204)
            expected[habit] = name, status
        self.assertEqual({row["habit_id"]: (row["name"], row["status"])
                          for row in self.bounded_read(edge, 4)}, expected)
