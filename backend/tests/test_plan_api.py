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

PLANS = "/api/plans"
DAY = "2026-11-07"
NEXT_DAY = "2026-11-08"


class PlanApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-plan-api-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)

        with Session(engine) as db, db.begin():
            owner = User(username="owner", password_hash="unused-in-plan-tests")
            other = User(username="other", password_hash="unused-in-plan-tests")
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

    def create_plan(
        self, headers: dict[str, str], title: str, day: str = DAY, time: str | None = None,
    ) -> dict[str, object]:
        response = self.client.post(PLANS, headers=headers, json={"title": title, "date": day, "time": time})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_queries_are_scoped_to_user_and_sort_each_day_by_time(self) -> None:
        unscheduled = self.create_plan(self.owner, "无时间")
        later = self.create_plan(self.owner, "晚间计划", time="18:00")
        first = self.create_plan(self.owner, "  阅读  ", time="07:30")
        tomorrow = self.create_plan(self.owner, "明天的计划", NEXT_DAY, "06:00")
        other = self.create_plan(self.other, "另一位用户的计划", time="06:00")
        self.create_plan(self.owner, "范围外", "2026-11-09")

        self.assertEqual(first, {"id": first["id"], "date": DAY, "title": "阅读", "time": "07:30", "done": False})
        daily = self.client.get(PLANS, headers=self.owner, params={"date": DAY})
        self.assertEqual(daily.status_code, 200)
        self.assertEqual(daily.json(), [first, later, unscheduled])
        period = self.client.get(PLANS, headers=self.owner, params={"start_date": DAY, "end_date": NEXT_DAY})
        self.assertEqual(period.status_code, 200)
        self.assertEqual(period.json(), [first, later, unscheduled, tomorrow])
        self.assertEqual(self.client.get(PLANS, headers=self.other, params={"date": DAY}).json(), [other])

    def test_patch_keeps_omitted_fields_and_accepts_repeated_completion(self) -> None:
        plan = self.create_plan(self.owner, "阅读", time="08:00")
        path = f"{PLANS}/{plan['id']}"
        for _ in range(2):
            response = self.client.patch(path, headers=self.owner, json={"done": True})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {**plan, "done": True})

        response = self.client.patch(path, headers=self.owner, json={"title": "复习", "time": None})
        expected = {"id": plan["id"], "date": DAY, "title": "复习", "done": True}
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        response = self.client.patch(path, headers=self.owner, json={"done": False})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {**expected, "done": False})

    def test_mutations_require_the_plan_owner(self) -> None:
        plan = self.create_plan(self.owner, "阅读")
        path = f"{PLANS}/{plan['id']}"
        self.assertEqual(self.client.patch(path, headers=self.other, json={"done": True}).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(PLANS, headers=self.owner, params={"date": DAY}).json(), [plan])
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(PLANS, headers=self.owner, params={"date": DAY}).json(), [])

    def test_invalid_fields_and_date_filters_are_rejected(self) -> None:
        plan = self.create_plan(self.owner, "阅读")
        for params in ({}, {"start_date": DAY}, {"date": "2026-02-30"}, {"start_date": NEXT_DAY, "end_date": DAY},
                       {"date": DAY, "start_date": DAY, "end_date": DAY}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(PLANS, headers=self.owner, params=params).status_code, 422)
        for data in ({"title": " ", "date": DAY}, {"title": "阅读", "date": DAY, "time": "24:00"}):
            with self.subTest(create=data):
                self.assertEqual(self.client.post(PLANS, headers=self.owner, json=data).status_code, 422)
        path = f"{PLANS}/{plan['id']}"
        for data in ({}, {"done": "true"}, {"done": None}, {"title": None}, {"date": NEXT_DAY}):
            with self.subTest(patch=data):
                self.assertEqual(self.client.patch(path, headers=self.owner, json=data).status_code, 422)

    def test_all_plan_endpoints_require_authentication(self) -> None:
        path = f"{PLANS}/example"
        responses = (
            self.client.get(PLANS, params={"date": DAY}),
            self.client.post(PLANS, json={"title": "阅读", "date": DAY}),
            self.client.patch(path, json={"done": True}),
            self.client.delete(path),
        )
        self.assertEqual([response.status_code for response in responses], [401, 401, 401, 401])
