import unittest
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine, get_db
from app.main import app
from app.models import User
from tests.run_isolated import prepare_fixture

HABITS = "/api/habits"
DAY = "2026-11-07"


class HabitApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-habit-api-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        prepare_fixture(engine, path.resolve())
        self.enterContext(patch("app.services.habit_rules.utc_now",
                                return_value=datetime(2026, 11, 10, tzinfo=UTC)))

        with Session(engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused-in-habit-tests")
            other = User(username="other", password_hash="unused-in-habit-tests")
            db.add_all([owner, other])
            db.flush()
            self.owner = {"Authorization": f"Bearer {issue_access_token(db, owner.id)}"}
            self.other = {"Authorization": f"Bearer {issue_access_token(db, other.id)}"}

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def create_habit(self, headers: dict[str, str], name: str = "阅读") -> dict:
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2026, 11, 6, tzinfo=UTC)):
            response = self.client.post(
                HABITS, headers=headers, json={"name": name, "note": "  每天阅读  ", "createdAt": "2026-11-06"},
            )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def checkins(self, headers: dict[str, str], start: str = DAY, end: str = DAY) -> list:
        response = self.client.get(
            f"{HABITS}/checkins", headers=headers, params={"start_date": start, "end_date": end},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.json()

    def test_habit_endpoints_require_authentication(self) -> None:
        routes = (
            ("GET", HABITS, {}),
            ("POST", HABITS, {"json": {"name": "阅读", "createdAt": DAY}}),
            ("PUT", f"{HABITS}/example", {"json": {"name": "阅读"}}),
            ("DELETE", f"{HABITS}/example", {}),
            ("GET", f"{HABITS}/checkins", {"params": {"start_date": DAY, "end_date": DAY}}),
            ("PUT", f"{HABITS}/example/checkins/{DAY}", {"json": {"completed": True}}),
        )
        for method, path, options in routes:
            with self.subTest(method=method, path=path):
                response = self.client.request(method, path, **options)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_create_and_list_habits_by_authenticated_owner(self) -> None:
        habit = self.create_habit(self.owner, "  阅读  ")
        other_habit = self.create_habit(self.other, "运动")
        self.assertEqual(habit, {
            "id": habit["id"], "name": "阅读", "note": "每天阅读", "createdAt": "2026-11-06",
        })
        for headers, expected in [(self.owner, habit), (self.other, other_habit)]:
            response = self.client.get(HABITS, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.json(), [expected])

    def test_edit_schedules_next_day_and_delete_preserves_checkins(self) -> None:
        habit = self.create_habit(self.owner)
        path = f"{HABITS}/{habit['id']}"
        response = self.client.put(path, headers=self.owner, json={"name": "  散步  ", "note": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], habit["name"])
        self.assertEqual(response.json()["scheduled_rule"]["name"], "散步")
        self.assertEqual(response.json()["scheduled_rule"]["effective_from"], "2026-11-11")
        checkin = self.client.put(f"{path}/checkins/{DAY}", headers=self.owner, json={"completed": True, "expected_revision": 0})
        self.assertEqual(checkin.status_code, 200)
        checkin_body = checkin.json()
        # Effective habits soft-delete into the recycle bin (204), keeping check-ins.
        deletion = self.client.delete(path, headers=self.owner)
        self.assertEqual(deletion.status_code, 204)
        self.assertEqual(self.client.get(HABITS, headers=self.owner).json(), [])
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 404)
        self.assertEqual(self.checkins(self.owner), [checkin_body])
        recycled = self.client.get("/api/v2/recycle-bin", headers=self.owner)
        self.assertEqual(recycled.status_code, 200)
        self.assertTrue(any(
            item["kind"] == "habits" and item["id"] == habit["id"] for item in recycled.json()
        ))
        impact = self.client.get(f"/api/v2/habits/{habit['id']}/delete-impact", headers=self.owner)
        self.assertEqual(impact.status_code, 200)
        restore = self.client.post(
            f"/api/v2/recycle-bin/habits/{habit['id']}/restore",
            headers=self.owner,
            json={"operation_id": str(uuid4()), "expected_revision": impact.json()["revision"]},
        )
        self.assertEqual(restore.status_code, 204)
        self.assertEqual(self.client.get(path, headers=self.owner).status_code, 200)
        self.assertEqual(self.checkins(self.owner), [checkin_body])

    def test_repeating_a_checkin_or_cancellation_does_not_flip_the_state(self) -> None:
        habit = self.create_habit(self.owner)
        path = f"{HABITS}/{habit['id']}/checkins/{DAY}"
        revision = 0
        for completed in (True, False):
            for _ in range(2):
                response = self.client.put(path, headers=self.owner, json={"completed": completed, "expected_revision": revision})
                self.assertEqual(response.status_code, 200)
                revision = response.json()["revision"]
                expected = {"habitId": habit["id"], "date": DAY, "completed": completed,
                            "state": "actual" if completed else "missed", "value": None, "revision": revision}
                self.assertEqual(response.json(), expected)
            self.assertEqual(self.checkins(self.owner), [expected] if completed else [])

    def test_checkin_queries_filter_by_owner_and_inclusive_range(self) -> None:
        own = self.create_habit(self.owner)["id"]
        other = self.create_habit(self.other)["id"]
        for headers, habit_id, day in [
            (self.owner, own, "2026-11-06"),
            (self.owner, own, DAY),
            (self.owner, own, "2026-11-08"),
            (self.other, other, DAY),
        ]:
            response = self.client.put(
                f"{HABITS}/{habit_id}/checkins/{day}", headers=headers, json={"completed": True, "expected_revision": 0},
            )
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self.checkins(self.owner, "2026-11-06", DAY), [
            {"habitId": own, "date": "2026-11-06", "completed": True, "state": "actual", "value": None, "revision": 1},
            {"habitId": own, "date": DAY, "completed": True, "state": "actual", "value": None, "revision": 1},
        ])
        self.assertEqual(self.checkins(self.other), [{"habitId": other, "date": DAY, "completed": True, "state": "actual", "value": None, "revision": 1}])

    def test_checkin_range_covers_the_frontend_395_day_window_and_leap_day(self) -> None:
        before, start, end, after = "2023-02-01", "2023-02-02", "2024-03-02", "2024-03-03"
        self.assertEqual((date.fromisoformat(end) - date.fromisoformat(start)).days + 1, 395)
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2023, 2, 1, tzinfo=UTC)):
            created = self.client.post(HABITS, headers=self.owner, json={"name": "阅读", "createdAt": before})
        self.assertEqual(created.status_code, 201)
        habit_id = created.json()["id"]
        included = [start, "2024-02-29", "2024-03-01", end]
        for day in reversed([before, *included, after]):
            response = self.client.put(
                f"{HABITS}/{habit_id}/checkins/{day}", headers=self.owner, json={"completed": True, "expected_revision": 0},
            )
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self.checkins(self.owner, start, end), [
            {"habitId": habit_id, "date": day, "completed": True, "state": "actual", "value": None, "revision": 1} for day in included
        ])
        # 395 天是客户端窗口，后端仍接受更宽的区间。
        self.assertEqual([record["date"] for record in self.checkins(self.owner, start, after)], [*included, after])

    def test_cannot_edit_delete_or_check_in_for_another_user(self) -> None:
        habit = self.create_habit(self.owner)
        other_habit = self.create_habit(self.other, "运动")
        path = f"{HABITS}/{habit['id']}"
        checkin = self.client.put(f"{path}/checkins/{DAY}", headers=self.owner, json={"completed": True, "expected_revision": 0})
        self.assertEqual(checkin.status_code, 200)
        for target in (path, f"{HABITS}/missing"):
            with self.subTest(target=target):
                for response in (
                    self.client.put(target, headers=self.other, json={"name": "已修改"}),
                    self.client.delete(target, headers=self.other),
                    self.client.put(f"{target}/checkins/{DAY}", headers=self.other, json={"completed": False, "expected_revision": 0}),
                ):
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"detail": "习惯不存在"})
        self.assertEqual(self.client.get(HABITS, headers=self.owner).json(), [habit])
        self.assertEqual(self.client.get(HABITS, headers=self.other).json(), [other_habit])
        self.assertEqual(self.checkins(self.owner), [checkin.json()])
        self.assertEqual(self.checkins(self.other), [])

    def test_rejects_invalid_fields_dates_and_ranges(self) -> None:
        habit = self.create_habit(self.owner)
        checkin_path = f"{HABITS}/{habit['id']}/checkins"
        for response in (
            self.client.post(HABITS, headers=self.owner, json={"name": "  ", "createdAt": DAY}),
            self.client.post(HABITS, headers=self.owner, json={"name": "阅读", "createdAt": "2026-02-30"}),
            self.client.put(f"{HABITS}/{habit['id']}", headers=self.owner, json={"name": "  "}),
            self.client.put(f"{checkin_path}/2026-11-07T00:00:00", headers=self.owner, json={"completed": True, "expected_revision": 0}),
            self.client.put(f"{checkin_path}/{DAY}", headers=self.owner, json={"completed": "true"}),
        ):
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json(), {"detail": "请求参数无效"})
        reversed_range = self.client.get(
            f"{HABITS}/checkins", headers=self.owner,
            params={"start_date": "2026-11-08", "end_date": DAY},
        )
        self.assertEqual(reversed_range.status_code, 422)
        self.assertEqual(reversed_range.json(), {"detail": "开始日期不能晚于结束日期"})
        self.assertEqual(self.client.get(HABITS, headers=self.owner).json(), [habit])
        self.assertEqual(self.checkins(self.owner), [])
