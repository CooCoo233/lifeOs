import unittest
from datetime import date, timedelta
from sqlite3 import SQLITE_CONSTRAINT_FOREIGNKEY, SQLITE_CONSTRAINT_PRIMARYKEY

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db.database import Base, create_db_engine
from app.models import Habit, HabitCheckin, User


class HabitDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_db_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)
        self.day = date(2026, 11, 7)

        with self.session.begin() as db:
            owner = User(username="habit_test_user", password_hash="unused-in-schema-tests")
            db.add(owner)
            db.flush()
            self.owner_id = owner.id
            habit = Habit(user_id=owner.id, name="阅读", created_on=self.day)
            db.add(habit)
            db.flush()
            self.habit_id = habit.id

    def test_habit_requires_existing_user(self) -> None:
        with self.assertRaises(IntegrityError) as raised, self.session.begin() as db:
            db.add(Habit(user_id=self.owner_id + 1, name="运动", created_on=self.day))

        self.assertEqual(raised.exception.orig.sqlite_errorcode, SQLITE_CONSTRAINT_FOREIGNKEY)

    def test_checkin_requires_existing_habit(self) -> None:
        with self.assertRaises(IntegrityError) as raised, self.session.begin() as db:
            db.add(HabitCheckin(habit_id="missing-habit", checkin_date=self.day))

        self.assertEqual(raised.exception.orig.sqlite_errorcode, SQLITE_CONSTRAINT_FOREIGNKEY)

    def test_same_habit_can_only_check_in_once_per_day(self) -> None:
        next_day = self.day + timedelta(days=1)
        with self.session.begin() as db:
            db.add_all([
                HabitCheckin(habit_id=self.habit_id, checkin_date=self.day),
                HabitCheckin(habit_id=self.habit_id, checkin_date=next_day),
            ])

        with self.assertRaises(IntegrityError) as raised, self.session.begin() as db:
            db.add(HabitCheckin(habit_id=self.habit_id, checkin_date=self.day))

        self.assertEqual(raised.exception.orig.sqlite_errorcode, SQLITE_CONSTRAINT_PRIMARYKEY)
        with self.session() as db:
            self.assertIsNotNone(db.get(HabitCheckin, (self.habit_id, self.day)))
            self.assertIsNotNone(db.get(HabitCheckin, (self.habit_id, next_day)))

    def test_deleting_habit_removes_its_checkins(self) -> None:
        with self.session.begin() as db:
            db.add(HabitCheckin(habit_id=self.habit_id, checkin_date=self.day))

        with self.session.begin() as db:
            db.delete(db.get(Habit, self.habit_id))

        with self.session() as db:
            self.assertIsNone(db.get(HabitCheckin, (self.habit_id, self.day)))
            self.assertIsNotNone(db.get(User, self.owner_id))
