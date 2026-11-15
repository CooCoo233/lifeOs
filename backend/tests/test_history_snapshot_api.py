import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.db.database import create_db_engine
from app.db.migrations import migrate
from app.main import create_app
from app.models import Habit, HabitCheckin, HistorySnapshot, User

SNAPSHOTS = "/api/history/snapshots"
DAY = "2024-02-29"


class HistorySnapshotApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-history-api-")
        self.addCleanup(work.cleanup)
        self.url = f"sqlite:///{Path(work.name, 'test.db').as_posix()}"
        self.engine = create_db_engine(self.url)
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash) for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner_id, self.other_id = (user.id for user in users)
        self.owner = self.bearer(create_access_token(self.owner_id))
        self.other = self.bearer(create_access_token(self.other_id))
        self.lifecycle = ExitStack()
        self.addCleanup(self.lifecycle.close)
        self.client = self.lifecycle.enter_context(self.running_app(self.engine))

    @staticmethod
    @contextmanager
    def running_app(engine: Engine) -> Iterator[TestClient]:
        with patch.multiple("app.db.database", engine=engine, SessionLocal=sessionmaker(bind=engine)):
            with TestClient(create_app()) as client:
                yield client

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def login(self, client: TestClient) -> dict[str, str]:
        response = client.post("/api/auth/login", json={"username": "owner", "password": self.password})
        self.assertEqual(response.status_code, 200)
        return self.bearer(response.json()["access_token"])

    def save(self, day: str = DAY, *, headers: dict[str, str] | None = None):
        return self.client.post(SNAPSHOTS, headers=self.owner if headers is None else headers, json={"date": day})

    def snapshot_count(self) -> int:
        with Session(self.engine) as db:
            return db.execute(select(func.count()).select_from(HistorySnapshot)).scalar_one()

    def test_empty_snapshot_duplicate_and_read(self) -> None:
        path = f"{SNAPSHOTS}/{DAY}"
        missing = self.client.get(path, headers=self.owner)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.headers["Cache-Control"], "no-store")
        saved = self.save()
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.headers["Cache-Control"], "no-store")
        resource = saved.json()
        self.assertEqual(UUID(resource["id"]).version, 4)
        self.assertTrue(resource["created_at"].endswith("Z"))
        self.assertEqual(resource, {
            "id": resource["id"], "date": DAY, "schema_version": 1, "created_at": resource["created_at"],
            "record": {"date": DAY, "habits": [], "plans": [], "tasks": []},
            "summary": dict.fromkeys(("habits", "plans", "tasks", "overall"), {"done": 0, "total": 0, "rate": 0}),
        })
        duplicate = self.save()
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.headers["Cache-Control"], "no-store")
        loaded = self.client.get(path, headers=self.owner)
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(loaded.headers["Cache-Control"], "no-store")
        self.assertEqual(loaded.json(), resource)
        self.assertEqual(self.snapshot_count(), 1)

    def test_shanghai_date_boundary_and_earliest_date(self) -> None:
        with patch("app.services.history_snapshots.datetime") as clock:
            clock.now.return_value = datetime(2024, 2, 29, 15, 59, 59, tzinfo=UTC)
            self.assertEqual(self.save("0001-01-01").status_code, 201)
            self.assertEqual(self.save("2024-02-28").status_code, 201)
            self.assertEqual(self.save().status_code, 201)
            future = self.save("2024-03-01")
            self.assertEqual(future.status_code, 422)
            self.assertEqual(future.json(), {"detail": "不能为未来日期保存历史快照"})
            self.assertEqual(self.client.get(f"{SNAPSHOTS}/2024-03-01", headers=self.owner).status_code, 404)
            clock.now.return_value = datetime(2024, 2, 29, 16, 0, 0, tzinfo=UTC)
            today = self.save("2024-03-01")
            self.assertEqual(today.status_code, 201)
            self.assertEqual(today.json()["created_at"], "2024-02-29T16:00:00Z")
            self.assertEqual(self.save("2024-03-02").status_code, 422)
        self.assertEqual(self.snapshot_count(), 4)

    def test_missing_or_invalid_auth_and_bad_request_never_write(self) -> None:
        for headers in ({}, self.bearer("invalid")):
            for response in (self.save(headers=headers), self.client.get(f"{SNAPSHOTS}/{DAY}", headers=headers)):
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        invalid_dates = ("2023-02-29", "2024-2-29", "2024-02-29T00:00:00Z", "2024-02-30")
        for day in invalid_dates:
            self.assertEqual(self.client.get(f"{SNAPSHOTS}/{day}", headers=self.owner).status_code, 422)
        for payload in (
            {}, [], {"date": None}, {"date": 20240229}, {"date": DAY, "user_id": self.other_id},
            {"date": DAY, "summary": {}}, {"date": DAY, "record": {}},
            *({"date": day} for day in invalid_dates),
        ):
            with self.subTest(payload=payload):
                response = self.client.post(SNAPSHOTS, headers=self.owner, json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "请求参数无效"})
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.snapshot_count(), 0)

    def test_two_accounts_have_independent_snapshots_and_source_data(self) -> None:
        path = f"{SNAPSHOTS}/{DAY}"
        for headers, title in ((self.owner, "我的任务"), (self.other, "另一个任务")):
            created = self.client.post("/api/tasks", headers=headers, json={"title": title, "due": DAY})
            self.assertEqual(created.status_code, 201)
        owner = self.save()
        self.assertEqual(owner.status_code, 201)
        self.assertEqual(self.client.get(path, headers=self.other).status_code, 404)
        other = self.save(headers=self.other)
        self.assertEqual(other.status_code, 201)
        self.assertNotEqual(owner.json()["id"], other.json()["id"])
        for headers, saved, title in ((self.owner, owner, "我的任务"), (self.other, other, "另一个任务")):
            self.assertEqual([task["title"] for task in saved.json()["record"]["tasks"]], [title])
            self.assertEqual(self.client.get(path, headers=headers).json(), saved.json())
        self.assertEqual(self.snapshot_count(), 2)

    def test_concurrent_creates_produce_one_row(self) -> None:
        gate = Barrier(4)

        def submit(_index: int):
            gate.wait(timeout=10)
            return self.save()

        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(submit, range(4)))
        self.assertEqual(sorted(response.status_code for response in responses), [201, 409, 409, 409])
        saved = next(response.json() for response in responses if response.status_code == 201)
        self.assertEqual(self.client.get(f"{SNAPSHOTS}/{DAY}", headers=self.owner).json(), saved)
        self.assertEqual(self.snapshot_count(), 1)

    def test_projection_is_immutable_after_source_changes_and_deletion(self) -> None:
        def request(method: str, path: str, status_code: int, **fields: object):
            result = self.client.request(method, path, headers=self.owner, **({"json": fields} if fields else {}))
            self.assertEqual(result.status_code, status_code)
            return result.json() if result.content else None

        habit = request("POST", "/api/habits", 201, name="阅读", note="每天", createdAt="2024-02-01")
        habit_path = f"/api/habits/{habit['id']}"
        for day in ("2024-02-26", "2024-02-28", DAY):
            request("PUT", f"{habit_path}/checkins/{day}", 200, completed=True)
        later_habit = request("POST", "/api/habits", 201, name="新习惯", createdAt="2024-03-01")
        plan = request("POST", "/api/plans", 201, date=DAY, title="早间计划", time="07:15")
        plan_path = f"/api/plans/{plan['id']}"
        request("PATCH", plan_path, 200, done=True)
        untimed = request("POST", "/api/plans", 201, date=DAY, title="不限时")
        request("POST", "/api/plans", 201, date="2024-03-01", title="次日计划")
        task = request("POST", "/api/tasks", 201, title="写报告", due=DAY, priority="high", note="初稿", status="doing")
        task_path = f"/api/tasks/{task['id']}"
        request("POST", "/api/tasks", 201, title="未安排")

        saved = self.save()
        self.assertEqual(saved.status_code, 201)
        resource = saved.json()
        self.assertEqual(resource["record"], {
            "date": DAY,
            "habits": [{**habit, "completed": True, "streak": 2}, {**later_habit, "completed": False, "streak": 0}],
            "plans": [{**plan, "done": True}, untimed],
            "tasks": [{"id": task["id"], "title": "写报告", "due": DAY, "priority": "high", "note": "初稿", "status": "doing"}],
        })
        self.assertEqual(resource["summary"], {
            "habits": {"done": 1, "total": 2, "rate": 50},
            "plans": {"done": 1, "total": 2, "rate": 50},
            "tasks": {"done": 0, "total": 1, "rate": 0},
            "overall": {"done": 2, "total": 5, "rate": 40},
        })

        request("PUT", f"{habit_path}/checkins/{DAY}", 200, completed=False)
        request("PUT", habit_path, 200, name="改名后的习惯")
        request("DELETE", habit_path, 204)
        request("PATCH", plan_path, 200, title="改名后的计划", time=None, done=False)
        request("PATCH", task_path, 200, due="2024-03-01", status="done")
        self.assertEqual(request("GET", f"{SNAPSHOTS}/{DAY}", 200), resource)
        request("DELETE", plan_path, 204)
        request("DELETE", task_path, 204)
        self.assertEqual(request("GET", f"{SNAPSHOTS}/{DAY}", 200), resource)

    def test_streak_cap_and_half_up_rounding(self) -> None:
        day = date.fromisoformat(DAY)
        with Session(self.engine) as db, db.begin():
            habits = [Habit(user_id=self.owner_id, name=f"习惯 {i}", created_on=date(2023, 1, 1)) for i in range(8)]
            db.add_all(habits)
            db.flush()
            db.add_all(HabitCheckin(habit_id=habits[0].id, checkin_date=day - timedelta(days=i)) for i in range(370))
        saved = self.save()
        self.assertEqual(saved.status_code, 201)
        record = saved.json()
        self.assertEqual(sorted(habit["streak"] for habit in record["record"]["habits"]), [0] * 7 + [365])
        self.assertEqual(record["summary"]["overall"], {"done": 1, "total": 8, "rate": 13})

    def test_restart_and_login_read_same_snapshot(self) -> None:
        saved = self.save(headers=self.login(self.client))
        self.assertEqual(saved.status_code, 201)
        self.lifecycle.close()
        self.engine.dispose()
        reopened = create_db_engine(self.url)
        self.addCleanup(reopened.dispose)
        with self.running_app(reopened) as client:
            response = client.get(f"{SNAPSHOTS}/{DAY}", headers=self.login(client))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), saved.json())

    def test_insert_is_rolled_back_when_response_preparation_fails(self) -> None:
        with (
            patch("app.services.history_snapshots._to_resource", side_effect=SQLAlchemyError("内部错误")),
            self.assertLogs("app.routers.history", level="ERROR"),
        ):
            response = self.save()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "无法处理历史快照"})
        self.assertEqual(self.snapshot_count(), 0)
        self.assertEqual(self.save().status_code, 201)

    def test_sqlite_write_lock_timeout_is_retryable(self) -> None:
        def short_wait(connection, _record, _proxy) -> None:
            connection.execute("PRAGMA busy_timeout=50").close()

        event.listen(self.engine, "checkout", short_wait)
        with self.engine.connect() as lock:
            lock.exec_driver_sql("BEGIN IMMEDIATE")
            response = self.save()
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            lock.rollback()
        self.assertEqual(self.snapshot_count(), 0)
        self.assertEqual(self.save().status_code, 201)
