import unittest
from collections import Counter
from collections.abc import Collection, Iterator
from datetime import date, timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import Base, create_db_engine, get_db
from app.main import app
from app.models import Habit, HabitCheckin, Plan, User
from scripts.seed_demo import build_demo, run_demo

ANCHOR = date(2026, 11, 10)


class SeedDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        directory = TemporaryDirectory(prefix="lifeos-seed-test-")
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "test.db")
        self.engine = create_db_engine(f"sqlite:///{path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)

        with Session(self.engine) as db, db.begin():
            other = User(username="other", password_hash=self.password_hash)
            admin = User(username="admin", password_hash=self.password_hash, nickname="原有昵称")
            db.add_all([other, admin])
            db.flush()
            self.admin_id, self.other_id = admin.id, other.id
            db.add_all([
                Habit(id="real-admin-habit", user_id=admin.id, name="晨间阅读", created_on=ANCHOR),
                Habit(id="real-other-habit", user_id=other.id, name="晨间阅读", created_on=ANCHOR),
                Plan(id="real-admin-plan", user_id=admin.id, plan_date=ANCHOR, title="晨间阅读与摘录"),
                Plan(id="real-other-plan", user_id=other.id, plan_date=ANCHOR, title="晨间阅读与摘录"),
            ])
            db.flush()
            db.add_all([
                HabitCheckin(habit_id="real-admin-habit", checkin_date=ANCHOR),
                HabitCheckin(habit_id="real-other-habit", checkin_date=ANCHOR),
            ])

    def test_repeated_seed_and_precise_cleanup_preserve_existing_data(self) -> None:
        with Session(self.engine) as db:
            before = self._existing_values(db)
        run_demo(self.engine, "seed", ANCHOR)
        self.assertIn("0 / 0 / 0", run_demo(self.engine, "seed", ANCHOR))
        self.assertIn(str(ANCHOR), run_demo(self.engine, "seed"))
        with self.assertRaises(ValueError):
            run_demo(self.engine, "seed", ANCHOR + timedelta(days=1))

        expected = build_demo(self.admin_id, ANCHOR)
        with Session(self.engine) as db:
            self.assertEqual(set(db.scalars(select(Habit.id))), set(expected.habits) | {
                "real-admin-habit", "real-other-habit",
            })
            self.assertEqual(set(db.scalars(select(Plan.id))), set(expected.plans) | {
                "real-admin-plan", "real-other-plan",
            })
            self.assertEqual(set(db.execute(select(HabitCheckin.habit_id, HabitCheckin.checkin_date))),
                             expected.checkins | {("real-admin-habit", ANCHOR), ("real-other-habit", ANCHOR)})
            self.assertEqual(self._existing_values(db), before)

        run_demo(self.engine, "cleanup")
        with Session(self.engine) as db:
            self.assertEqual(self._existing_values(db), before)
            self.assertEqual(set(db.scalars(select(Habit.id))), {"real-admin-habit", "real-other-habit"})
            self.assertEqual(set(db.scalars(select(Plan.id))), {"real-admin-plan", "real-other-plan"})
            self.assertEqual(set(db.scalars(select(HabitCheckin.habit_id))), {"real-admin-habit", "real-other-habit"})

    def test_seeded_records_are_visible_only_to_the_correct_signed_in_user(self) -> None:
        run_demo(self.engine, "seed", ANCHOR)

        def get_test_db() -> Iterator[Session]:
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        client = TestClient(app)
        self.addCleanup(client.close)

        expected = build_demo(self.admin_id, ANCHOR)
        for username in ("admin", "other"):
            login = client.post("/api/auth/login", json={"username": username, "password": self.password})
            self.assertEqual(login.status_code, 200)
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            params = {"start_date": str(ANCHOR - timedelta(days=14)), "end_date": str(ANCHOR + timedelta(days=7))}
            paths = ("/api/habits", "/api/habits/checkins", "/api/plans")
            responses = [client.get(path, params=params, headers=headers) for path in paths]
            self.assertEqual([response.status_code for response in responses], [200, 200, 200])
            habits, checkins, plans = [response.json() for response in responses]
            owner_key = f"real-{username}"
            seeded = username == "admin"
            self.assertEqual({row["id"] for row in habits}, {f"{owner_key}-habit"} | (expected.habits.keys() if seeded else set()))
            self.assertEqual({row["id"] for row in plans}, {f"{owner_key}-plan"} | (expected.plans.keys() if seeded else set()))
            self.assertEqual(
                {(row["habitId"], date.fromisoformat(row["date"])) for row in checkins},
                {(f"{owner_key}-habit", ANCHOR)} | (expected.checkins if seeded else set()),
            )
            if seeded:
                self._assert_daily_distribution(habits, checkins, plans, expected.habits.keys())

    def test_cleanup_refuses_to_remove_custom_checkins(self) -> None:
        run_demo(self.engine, "seed", ANCHOR)
        habit_id = next(iter(build_demo(self.admin_id, ANCHOR).habits))
        with Session(self.engine) as db, db.begin():
            db.add(HabitCheckin(habit_id=habit_id, checkin_date=ANCHOR + timedelta(days=1)))
        with self.assertRaisesRegex(ValueError, "额外打卡"):
            run_demo(self.engine, "cleanup")
        with Session(self.engine) as db:
            self.assertIsNotNone(db.get(HabitCheckin, (habit_id, ANCHOR + timedelta(days=1))))
            self.assertEqual(len(list(db.scalars(select(Habit.id)))), 10)

    def test_failed_seed_rolls_back_habits_and_checkins(self) -> None:
        with self.engine.begin() as connection:
            connection.exec_driver_sql("""
                CREATE TRIGGER reject_demo_plans BEFORE INSERT ON plans
                BEGIN SELECT RAISE(ABORT, 'test failure'); END
            """)
        with self.assertRaises(IntegrityError):
            run_demo(self.engine, "seed", ANCHOR)
        with Session(self.engine) as db:
            self.assertEqual(set(db.scalars(select(Habit.id))), {"real-admin-habit", "real-other-habit"})
            self.assertEqual(set(db.scalars(select(HabitCheckin.habit_id))), {"real-admin-habit", "real-other-habit"})

    def _existing_values(self, db: Session) -> tuple[list[tuple], ...]:
        return (
            list(db.execute(select(User.id, User.username, User.nickname, User.password_hash).order_by(User.id))),
            list(db.execute(select(Habit.id, Habit.name).where(Habit.id.like("real-%")).order_by(Habit.id))),
            list(db.execute(select(Plan.id, Plan.title, Plan.done).where(Plan.id.like("real-%")).order_by(Plan.id))),
        )

    def _assert_daily_distribution(
        self, habits: list[dict], checkins: list[dict], plans: list[dict], demo_ids: Collection[str],
    ) -> None:
        day_counts = Counter(row["date"] for row in checkins if row["habitId"] in demo_ids)
        self.assertEqual(day_counts[str(ANCHOR - timedelta(days=12))], 8)
        self.assertEqual(day_counts[str(ANCHOR - timedelta(days=10))], 0)
        self.assertTrue(0 < day_counts[str(ANCHOR)] < 8)
        reading = next(row for row in habits if row["name"] == "晨间阅读" and row["id"] in demo_ids)
        reading_days = {row["date"] for row in checkins if row["habitId"] == reading["id"]}
        self.assertTrue(all(str(ANCHOR - timedelta(days=lag)) in reading_days for lag in range(10)))
        self.assertNotIn(str(ANCHOR - timedelta(days=10)), reading_days)

        demo_plans = [plan for plan in plans if not plan["id"].startswith("real-")]
        today = [plan for plan in demo_plans if plan["date"] == str(ANCHOR)]
        self.assertEqual({plan["done"] for plan in today}, {True, False})
        self.assertTrue(any("time" not in plan for plan in today))
        self.assertFalse(any(plan["date"] == str(ANCHOR - timedelta(days=3)) for plan in demo_plans))
        self.assertTrue(any(plan["date"] == str(ANCHOR + timedelta(days=7)) and not plan["done"] for plan in demo_plans))
