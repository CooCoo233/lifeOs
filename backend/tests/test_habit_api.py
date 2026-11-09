import unittest
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.database import Base, create_db_engine, get_db
from app.main import app
from app.models import User

HABITS = "/api/habits"
DAY = "2026-11-07"


class HabitApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-habit-api-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)

        with Session(engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused-in-habit-tests")
            other = User(username="other", password_hash="unused-in-habit-tests")
            db.add_all([owner, other])
            db.flush()
            self.owner = {"Authorization": f"Bearer {create_access_token(owner.id)}"}
            self.other = {"Authorization": f"Bearer {create_access_token(other.id)}"}

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def create_habit(self, headers: dict[str, str], name: str = "阅读") -> dict:
        response = self.client.post(
            HABITS, headers=headers, json={"name": name, "note": "  每天阅读  ", "createdAt": DAY},
        )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def checkins(self, headers: dict[str, str], start: str = DAY, end: str = DAY) -> list:
        response = self.client.get(
            f"{HABITS}/checkins", headers=headers, params={"start_date": start, "end_date": end},
        )
        self.assertEqual(response.status_code, 200)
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

    def test_create_and_list_habits_by_authenticated_owner(self) -> None:
        habit = self.create_habit(self.owner, "  阅读  ")
        other_habit = self.create_habit(self.other, "运动")
        self.assertEqual(habit, {
            "id": habit["id"], "name": "阅读", "note": "每天阅读", "createdAt": DAY,
        })
        for headers, expected in [(self.owner, habit), (self.other, other_habit)]:
            response = self.client.get(HABITS, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [expected])

    def test_edit_and_delete_habit_and_its_checkins(self) -> None:
        habit = self.create_habit(self.owner)
        path = f"{HABITS}/{habit['id']}"
        response = self.client.put(path, headers=self.owner, json={"name": "  散步  ", "note": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"id": habit["id"], "name": "散步", "createdAt": DAY})
        checkin = self.client.put(f"{path}/checkins/{DAY}", headers=self.owner, json={"completed": True})
        self.assertEqual(checkin.status_code, 200)
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(HABITS, headers=self.owner).json(), [])
        self.assertEqual(self.checkins(self.owner), [])

    def test_repeating_a_checkin_or_cancellation_does_not_flip_the_state(self) -> None:
        habit = self.create_habit(self.owner)
        path = f"{HABITS}/{habit['id']}/checkins/{DAY}"
        for completed in (True, False):
            expected = {"habitId": habit["id"], "date": DAY, "completed": completed}
            for _ in range(2):
                response = self.client.put(path, headers=self.owner, json={"completed": completed})
                self.assertEqual(response.status_code, 200)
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
                f"{HABITS}/{habit_id}/checkins/{day}", headers=headers, json={"completed": True},
            )
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self.checkins(self.owner, "2026-11-06", DAY), [
            {"habitId": own, "date": "2026-11-06", "completed": True},
            {"habitId": own, "date": DAY, "completed": True},
        ])
        self.assertEqual(self.checkins(self.other), [{"habitId": other, "date": DAY, "completed": True}])

    def test_cannot_edit_delete_or_check_in_for_another_user(self) -> None:
        habit = self.create_habit(self.owner)
        path = f"{HABITS}/{habit['id']}"
        for response in (
            self.client.put(path, headers=self.other, json={"name": "已修改"}),
            self.client.delete(path, headers=self.other),
            self.client.put(f"{path}/checkins/{DAY}", headers=self.other, json={"completed": True}),
        ):
            self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(HABITS, headers=self.owner).json(), [habit])
        self.assertEqual(self.checkins(self.owner), [])

    def test_rejects_invalid_fields_dates_and_ranges(self) -> None:
        habit = self.create_habit(self.owner)
        checkin_path = f"{HABITS}/{habit['id']}/checkins"
        for response in (
            self.client.post(HABITS, headers=self.owner, json={"name": "  ", "createdAt": DAY}),
            self.client.post(HABITS, headers=self.owner, json={"name": "阅读", "createdAt": "2026-02-30"}),
            self.client.put(f"{checkin_path}/2026-11-07T00:00:00", headers=self.owner, json={"completed": True}),
            self.client.put(f"{checkin_path}/{DAY}", headers=self.owner, json={"completed": "true"}),
            self.client.get(
                f"{HABITS}/checkins", headers=self.owner,
                params={"start_date": "2026-11-08", "end_date": DAY},
            ),
        ):
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.checkins(self.owner), [])
