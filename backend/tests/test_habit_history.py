import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine, get_db
from app.db.migrations import CURRENT_VERSION
from app.db.safety import verify_database
from app.main import create_app
from app.models import User
from app.services.habit_stats import daily_stats
from tests.run_isolated import prepare_fixture

HABITS = "/api/habits"


class HabitHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2032, 4, 4, 16, tzinfo=UTC)  # Monday in Shanghai
        self.enterContext(patch("app.services.habit_rules.utc_now", side_effect=lambda: self.now))
        work = self.enterContext(TemporaryDirectory(prefix="lifeos-habit-history-"))
        path = Path(work, "habit-history.sqlite").resolve()
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, path)
        verify_database(path, CURRENT_VERSION)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash="fixture-hash") for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner_id, self.other_id = (user.id for user in users)
            self.owner, self.other = [
                {"Authorization": f"Bearer {issue_access_token(db, uid)}"} for uid in (self.owner_id, self.other_id)
            ]
        app = create_app()

        def database() -> Iterator[Session]:
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = database
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def request(self, method: str, path: str, status: int, fields: dict | None = None, *, other: bool = False):
        response = self.client.request(method, path, headers=self.other if other else self.owner,
                                       **({"json": fields} if fields is not None else {}))
        self.assertEqual(response.status_code, status, response.text)
        return response.json() if response.content else None

    def habit(self, **fields: object) -> str:
        return self.request("POST", HABITS, 201, {"name": "阅读", "note": "原备注", **fields})["id"]

    def historic_habit(self) -> str:
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2020, 1, 1, tzinfo=UTC)):
            return self.habit()

    def day(self, day: int) -> None:
        self.now = datetime(2032, 4, day, 1, tzinfo=UTC)

    def mark(self, habit: str, day: str, completed: bool = True, status: int = 200):
        with self.engine.connect() as db:
            revision = db.exec_driver_sql(
                "SELECT revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                (habit, day),
            ).scalar()
        return self.request("PUT", f"{HABITS}/{habit}/checkins/{day}?include_audit=true",
                            status, {"completed": completed, "expected_revision": 0 if revision is None else revision})

    def range(self, endpoint: str, start: str, end: str):
        return self.request("GET", f"{HABITS}/{endpoint}?start_date={start}&end_date={end}", 200)

    def test_rule_schedule_replaces_future_only_and_resolves_boundaries(self) -> None:
        habit = self.habit()
        path = f"{HABITS}/{habit}"
        self.assertEqual(self.request("GET", path, 200)["current_rule"]["effective_from"], "2032-04-05")
        self.mark(habit, "2032-04-05")
        self.request("POST", f"{path}/rules", 422, {"frequency_kind": "weekly"})
        scheduled = self.request("PUT", path, 200, {"frequency_kind": "weekly", "weekly_target": 3,
                                                     "name": "精读", "note": "新备注"})
        self.assertEqual(scheduled["name"], "阅读")
        self.assertEqual(scheduled["scheduled_rule"]["effective_from"], "2032-04-06")
        self.request("POST", f"{path}/rules", 409, {"status": "paused", "effective_from": "2032-04-06"})
        self.request("POST", f"{path}/rules", 422, {"name": "不可回写", "effective_from": "2032-04-05"})
        self.request("POST", f"{path}/rules", 422, {"frequency_kind": "weekly", "weekly_target": True})
        self.request("PATCH", f"{path}/rules/2032-04-06", 200, {"weekly_target": 4})
        self.request("POST", f"{path}/rules", 201, {"status": "paused", "effective_from": "2032-04-09"})
        self.request("GET", f"{path}/rule?date=2032-04-04", 404)
        old = self.request("GET", f"{path}/rule?date=2032-04-05", 200)
        self.assertEqual((old["name"], old["note"]), ("阅读", "原备注"))
        self.assertEqual(self.request("GET", f"{path}/rule?date=2032-04-08", 200)["weekly_target"], 4)
        self.day(6)
        self.request("PATCH", f"{path}/rules/2032-04-06", 422, {"name": "不能覆盖"})
        self.assertEqual(len(self.request("GET", f"{path}/rules", 200)), 3)
        self.assertEqual(self.request("GET", path, 200)["name"], "精读")
        self.assertEqual(self.range("stats", "2032-04-05", "2032-04-05")["completion"]["rate"], 100)

    def test_archive_pause_restore_and_past_checkin_audit(self) -> None:
        habit = self.historic_habit()
        path = f"{HABITS}/{habit}"
        self.request("POST", f"{path}/rules", 201, {"status": "paused", "effective_from": "2032-04-06"})
        self.request("POST", f"{path}/archive", 201, {"effective_from": "2032-04-07"})
        self.request("POST", f"{path}/restore", 201, {"effective_from": "2032-04-09"})
        self.mark(habit, "2019-12-31", status=422)
        self.mark(habit, "2032-04-06", status=422)  # future
        self.day(8)
        self.assertEqual(self.request("GET", path, 200)["status"], "archived")
        self.mark(habit, "2032-04-06", status=422)  # paused
        self.mark(habit, "2032-04-07", status=422)  # archived
        first = self.mark(habit, "2020-02-29")
        self.assertTrue(first["created_at"].endswith("Z"))
        self.day(9)
        self.assertEqual(self.mark(habit, "2020-02-29"), first)
        cancelled = self.mark(habit, "2020-02-29", False)
        self.assertEqual(cancelled["created_at"], first["created_at"])
        self.assertNotEqual(cancelled["updated_at"], first["updated_at"])
        self.assertEqual(self.mark(habit, "2020-02-29", False), cancelled)
        self.assertEqual(self.range("checkins", "2020-02-29", "2020-02-29"), [])
        self.assertEqual(self.request("GET", f"{HABITS}/checkins?include_incomplete=true"
                                          "&start_date=2020-02-29&end_date=2020-02-29", 200), [cancelled])
        self.day(10)
        corrected = self.mark(habit, "2020-02-29")
        self.assertEqual(corrected["created_at"], first["created_at"])
        self.assertNotEqual(corrected["updated_at"], cancelled["updated_at"])
        self.mark(habit, "2032-04-09")
        past = self.range("checkins", "2020-02-29", "2020-02-29")
        self.assertEqual(len(past), 1)
        self.assertTrue(past[0]["completed"])
        # Soft-delete keeps historical check-ins; restore uses recycle-bin rules.
        self.request("DELETE", path, 204)
        self.assertEqual(self.request("GET", path, 404), {"detail": "习惯不存在"})
        self.assertEqual(self.range("checkins", "2020-02-29", "2020-02-29"), past)
        recycled = self.request("GET", "/api/v2/recycle-bin", 200)
        self.assertTrue(any(item["kind"] == "habits" and item["id"] == habit for item in recycled))
        impact = self.request("GET", f"/api/v2/habits/{habit}/delete-impact", 200)
        self.request(
            "POST",
            f"/api/v2/recycle-bin/habits/{habit}/restore",
            204,
            {"operation_id": str(uuid4()), "expected_revision": impact["revision"]},
        )
        self.assertEqual(self.request("GET", path, 200)["id"], habit)
        self.assertEqual(self.range("checkins", "2020-02-29", "2020-02-29"), past)
        stats = self.range("stats", "2032-04-06", "2032-04-09")
        self.assertEqual([day["completion"]["rate"] for day in stats["days"]], [None, None, None, 100])

    def test_weekly_targets_are_separate_capped_and_split_midweek(self) -> None:
        habit = self.habit(frequency_kind="weekly", weekly_target=2)
        path = f"{HABITS}/{habit}"
        self.request("POST", f"{path}/rules", 201, {"frequency_kind": "weekly", "weekly_target": 4,
                                                    "effective_from": "2032-04-08"})
        self.day(11)
        for d in (5, 5, 6, 7, 8, 10):
            self.mark(habit, f"2032-04-{d:02}")
        self.assertEqual(self.range("stats", "2032-04-05", "2032-04-11")["completion"],
                         {"done": 0, "total": 0, "rate": None})
        segments = self.range("weekly-progress", "2032-04-05", "2032-04-11")
        self.assertEqual([(x["start_date"], x["end_date"], x["done"], x["target"], x["partial"]) for x in segments], [
            ("2032-04-05", "2032-04-07", 2, 2, True),
            ("2032-04-08", "2032-04-11", 2, 4, True),
        ])
        self.assertEqual(segments[0]["week_start"], "2032-04-05")
        self.assertTrue(all(item["rule_changed"] for item in segments))
        self.assertEqual(len(segments[0]["completed_dates"]), 3)
        self.assertEqual(self.range("weekly-progress", "2032-04-10", "2032-04-10"), segments)

    def test_weighted_seven_days_and_new_habit_do_not_rewrite_prior_obligations(self) -> None:
        first = self.habit()
        self.day(6)
        self.habit(name="第二项", createdAt="2020-01-01")
        self.mark(first, "2032-04-05")
        stats = self.range("stats", "2032-04-01", "2032-04-07")
        self.assertEqual(stats["completion"], {"done": 1, "total": 5, "rate": 20})
        self.assertEqual([item["completion"]["total"] for item in stats["days"]], [0, 0, 0, 0, 1, 2, 2])
        with Session(self.engine) as db:
            self.assertEqual(daily_stats(db, self.owner_id, date(2032, 4, 1), date(2032, 4, 7)).completion.rate, 20)

    def test_plan_links_are_multi_directional_and_protect_drafts(self) -> None:
        a, b = self.habit(effective_from="2032-04-09"), self.habit(name="运动")
        pa, pb = [self.request("POST", "/api/plans", 201, {"title": title, "date": "2032-04-05"})["id"]
                  for title in ("甲", "乙")]
        other_plan = self.request("POST", "/api/plans", 201, {"title": "另一账号", "date": "2032-04-05"},
                                  other=True)["id"]
        for h, p in ((a, pa), (a, pa), (a, pb), (b, pa)):
            self.request("PUT", f"{HABITS}/{h}/plans/{p}", 204)
        self.assertEqual(self.request("GET", f"{HABITS}/{a}", 200)["status"], "draft")
        self.assertEqual(set(self.request("GET", f"{HABITS}/{a}/plans", 200)), {pa, pb})
        self.assertEqual({x["id"] for x in self.request("GET", f"{HABITS}?plan_id={pa}", 200)}, {a, b})
        self.request("PUT", f"{HABITS}/{a}/plans/{other_plan}", 404)
        self.request("DELETE", f"{HABITS}/{a}/plans/{pa}", 404, other=True)
        self.request("GET", f"{HABITS}/{a}/rules", 404, other=True)
        self.request("DELETE", f"{HABITS}/{a}", 409)
        with self.assertRaises(IntegrityError), self.engine.begin() as db:
            db.exec_driver_sql("INSERT INTO habit_plan_links VALUES (?, ?, ?)", (a, other_plan, self.owner_id))
        self.mark(b, "2032-04-05")
        self.assertFalse(self.request("GET", "/api/plans?date=2032-04-05", 200)[0]["done"])
        self.request("DELETE", f"/api/plans/{pa}", 204)
        self.assertEqual(self.request("GET", f"{HABITS}/{b}/plans", 200), [])
        self.request("DELETE", f"{HABITS}/{a}/plans/{pb}", 204)
        self.request("DELETE", f"{HABITS}/{a}", 204)
        self.assertEqual(len(self.range("checkins", "2032-04-05", "2032-04-05")), 1)
        self.assertEqual(len(self.request("GET", "/api/plans?date=2032-04-05", 200)), 1)

    def test_immutable_checkins_and_rule_constraints_in_sqlite(self) -> None:
        habit = self.historic_habit()
        self.mark(habit, "2020-02-29")
        for sql in (
            "DELETE FROM habit_checkins",
            "DELETE FROM habit_rule_versions",
            "UPDATE habit_rule_versions SET status='bad'",
            "UPDATE habit_rule_versions SET frequency_kind='weekly', weekly_target=8",
            "UPDATE habit_rule_versions SET frequency_kind='weekly', weekly_target=NULL",
            "UPDATE habit_rule_versions SET frequency_kind='daily', weekly_target=3",
            "UPDATE habit_checkins SET completed=2",
        ):
            with self.subTest(sql=sql), self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(sql)

    def test_concurrent_checkins_and_rule_schedule_keep_one_row(self) -> None:
        habit = self.habit()
        gate = Barrier(3)

        def action(index: int):
            gate.wait(timeout=10)
            if index == 2:
                return self.request("POST", f"{HABITS}/{habit}/archive", 201, {})
            response = self.client.put(
                f"{HABITS}/{habit}/checkins/2032-04-05?include_audit=true",
                headers=self.owner,
                json={"completed": True, "expected_revision": 0},
            )
            self.assertIn(response.status_code, (200, 409), response.text)
            return response.json()

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(action, range(3)))
        statuses = sorted(item.get("revision", -1) if isinstance(item, dict) else -1 for item in results[:2])
        self.assertEqual(sum(1 for item in results[:2] if isinstance(item, dict) and item.get("completed") is True), 1)
        self.assertTrue(any(isinstance(item, dict) and item.get("detail", {}).get("code") == "revision_conflict" for item in results[:2]))
        self.assertEqual(len(self.range("checkins", "2032-04-05", "2032-04-05")), 1)
        self.assertEqual(results[2]["effective_from"], "2032-04-06")
