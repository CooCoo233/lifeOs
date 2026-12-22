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
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.main import create_app
from app.models import DailyPlanArrangement, Habit, HabitRuleVersion, HistorySnapshot, Task, User
from app.services.habit_audit import record_event
from app.services.habit_checkins import add_source, checkin_row
from tests.run_isolated import prepare_fixture

SNAPSHOTS = "/api/history/snapshots"
SNAPSHOTS_V2 = "/api/v2/history/snapshots"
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
        prepare_fixture(self.engine, Path(work.name, "test.db").resolve())
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash=self.password_hash) for name in ("owner", "other")]
            db.add_all(users)
            db.flush()
            self.owner_id, self.other_id = (user.id for user in users)
            self.owner = self.bearer(issue_access_token(db, self.owner_id))
            self.other = self.bearer(issue_access_token(db, self.other_id))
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

    def test_v2_freezes_task_and_completion_and_serves_old_projection(self) -> None:
        timestamp = datetime(2024, 2, 29, 13, tzinfo=UTC)
        with (patch("app.routers.tasks.datetime") as task_clock,
              patch("app.services.habit_rules.utc_now", return_value=timestamp),
              patch("app.services.history_snapshots.datetime", wraps=datetime) as snapshot_clock):
            task_clock.now.return_value = snapshot_clock.now.return_value = timestamp
            created = self.client.post("/api/tasks", headers=self.owner,
                                       json={"title": "完成报告", "due": DAY, "status": "done"})
            self.assertEqual(created.status_code, 201)
            task_id = created.json()["id"]
            with Session(self.engine) as db, db.begin():
                task = db.get(Task, task_id)
                task.scheduled_date = DAY
                arrangement = DailyPlanArrangement(task_id=task_id, user_id=self.owner_id, arrangement_date=DAY,
                                                   time="14:00")
                db.add(arrangement)
                db.flush()
                arrangement_id = arrangement.id
            saved = self.client.post(SNAPSHOTS_V2, headers=self.owner, json={"date": DAY})
            self.assertEqual(saved.status_code, 201)
            frozen = saved.json()
            self.assertEqual((frozen["schema_version"], frozen["formula_version"]), (2, 1))
            self.assertEqual(frozen["record"]["due_task_ids"], [task_id])
            self.assertEqual(len(frozen["record"]["tasks"]), 1)
            task = frozen["record"]["tasks"][0]
            self.assertEqual((task["scheduled_date"], task["arrangement_date"], task["arrangement_time"],
                              task["due"], task["outcome"], task["title"]),
                             (DAY, DAY, "14:00", DAY, "completed", "完成报告"))
            self.assertEqual(task["completed_at"], "2024-02-29T13:00:00Z")
            self.assertEqual(frozen["record"]["completions"][0]["title"], "完成报告")
            self.assertEqual(frozen["summary"]["recorded_task_completions"], 1)
            self.assertEqual(frozen["summary"]["task_plan"]["total"], 1)
            self.assertEqual(frozen["summary"]["task_plan"]["done"], 1)
            path = f"{SNAPSHOTS}/{DAY}"
            legacy = self.client.get(path, headers=self.owner).json()
            self.assertEqual((legacy["schema_version"], legacy["id"]), (1, frozen["id"]))
            self.assertEqual(legacy["record"]["tasks"][0]["status"], "done")
            self.assertEqual(self.client.get(f"{SNAPSHOTS_V2}/{DAY}", headers=self.other).status_code, 404)
            self.assertEqual(self.client.patch(f"/api/tasks/{task_id}", headers=self.owner,
                                               json={"title": "改名"}).status_code, 200)
            self.assertEqual(self.client.delete(f"/api/tasks/{task_id}", headers=self.owner).status_code, 204)
            self.assertEqual(self.client.delete(f"/api/v2/arrangements/{arrangement_id}",
                                                headers=self.owner).status_code, 204)
        with patch("app.services.habit_rules.utc_now", return_value=timestamp + timedelta(days=30)):
            for kind, key in (("arrangements", arrangement_id), ("tasks", task_id)):
                impact = self.client.get(f"/api/v2/{kind}/{key}/delete-impact", headers=self.owner).json()
                purged = self.client.post(f"/api/v2/recycle-bin/{kind}/{key}/purge", headers=self.owner,
                                          json={"operation_id": str(uuid4()), "expected_revision": impact["revision"]})
                self.assertEqual(purged.status_code, 200, purged.text)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(Task, task_id))
            self.assertIsNone(db.get(DailyPlanArrangement, arrangement_id))
        self.assertEqual(self.client.get(f"{SNAPSHOTS_V2}/{DAY}", headers=self.owner).json(), frozen)
        self.assertEqual(self.client.get(path, headers=self.owner).json(), legacy)
        self.assertEqual(self.save().status_code, 409)

    def test_v2_extended_state_returns_406_on_legacy_endpoint_and_keeps_v1_rows_intact(self) -> None:
        v1 = self.save("2024-02-28").json()
        with self.engine.connect() as db:
            persisted_v1 = db.exec_driver_sql("SELECT payload FROM history_snapshots WHERE id = ?", (v1["id"],)).scalar_one()
        created = self.client.post("/api/tasks", headers=self.owner, json={"title": "暂停中", "due": DAY})
        self.assertEqual(created.status_code, 201)
        with self.engine.begin() as db:
            db.exec_driver_sql("UPDATE tasks SET life = 'on_hold' WHERE id = ?", (created.json()["id"],))
        self.assertEqual(self.save().status_code, 406)
        self.assertEqual(self.snapshot_count(), 1)
        saved = self.client.post(SNAPSHOTS_V2, headers=self.owner, json={"date": DAY})
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.json()["record"]["tasks"][0]["life"], "on_hold")
        self.assertIsNone(saved.json()["record"]["tasks"][0]["completed_at"])
        self.assertIsNone(saved.json()["summary"]["task_plan"]["rate"])
        self.assertEqual(self.client.get(f"{SNAPSHOTS}/{DAY}", headers=self.owner).status_code, 406)
        self.assertEqual(self.save().status_code, 409)
        self.assertEqual(self.client.get(f"{SNAPSHOTS_V2}/2024-02-28", headers=self.owner).json(), v1)
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT payload FROM history_snapshots WHERE id = ?", (v1["id"],))
                             .scalar_one(), persisted_v1)

    def test_v1_and_v2_compete_for_one_snapshot_per_account_day(self) -> None:
        barrier = Barrier(2)

        def save_version(path: str):
            barrier.wait(timeout=5)
            return self.client.post(path, headers=self.owner, json={"date": DAY})

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(save_version, path) for path in (SNAPSHOTS, SNAPSHOTS_V2)]
            self.assertEqual(sorted(result.result(timeout=15).status_code for result in results), [201, 409])
        self.assertEqual(self.snapshot_count(), 1)
        self.assertEqual(self.client.get(f"{SNAPSHOTS}/{DAY}", headers=self.owner).json()["schema_version"], 1)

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

        with patch("app.services.habit_rules.utc_now", return_value=datetime(2024, 2, 1, tzinfo=UTC)):
            habit = request("POST", "/api/habits", 201, name="阅读", note="每天", createdAt="2024-02-01")
        habit_path = f"/api/habits/{habit['id']}"
        for day in ("2024-02-26", "2024-02-28", DAY):
            request("PUT", f"{habit_path}/checkins/{day}", 200, completed=True, expected_revision=0)
        with patch("app.services.habit_rules.utc_now", return_value=datetime(2024, 3, 1, tzinfo=UTC)):
            request("POST", "/api/habits", 201, name="新习惯", createdAt="2024-03-01")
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
        def frozen_plan(item: dict, **changes: object) -> dict:
            body = {key: item[key] for key in ("id", "date", "title", "time", "done") if item.get(key) is not None}
            body.update(changes)
            return body

        self.assertEqual(resource["record"], {
            "date": DAY,
            "habits": [{**habit, "completed": True, "streak": 2}],
            "plans": [frozen_plan(plan, done=True), frozen_plan(untimed)],
            "tasks": [{"id": task["id"], "title": "写报告", "due": DAY, "priority": "high", "note": "初稿", "status": "doing"}],
        })
        self.assertEqual(resource["summary"], {
            "habits": {"done": 1, "total": 1, "rate": 100},
            "plans": {"done": 1, "total": 2, "rate": 50},
            "tasks": {"done": 0, "total": 1, "rate": 0},
            "overall": {"done": 2, "total": 4, "rate": 50},
        })

        with self.engine.connect() as db:
            revision = db.exec_driver_sql(
                "SELECT revision FROM habit_checkins WHERE habit_id = ? AND checkin_date = ?",
                (habit["id"], DAY),
            ).scalar()
        request("PUT", f"{habit_path}/checkins/{DAY}", 200, completed=False,
                expected_revision=0 if revision is None else revision)
        request("PUT", habit_path, 200, name="改名后的习惯")
        # Soft-delete the source habit; frozen snapshot must stay identical.
        request("DELETE", habit_path, 204)
        self.assertEqual(self.client.get(habit_path, headers=self.owner).status_code, 404)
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
            db.add_all(HabitRuleVersion(habit_id=habit.id, effective_from=habit.created_on,
                                      name=habit.name, status="active", frequency_kind="daily") for habit in habits)
            db.flush()
            now = datetime(2024, 3, 1, tzinfo=UTC)
            habit_id = habits[0].id
            for i in range(370):
                checkin_day = day - timedelta(days=i)
                row = checkin_row(db, self.owner_id, habit_id, checkin_day, now)
                event_id = record_event(db, self.owner_id, "habit.checkin", "habit", habit_id, checkin_day, now,
                                        {"completed": False}, {"completed": True, "manual_source_created": True},
                                        {"completed": True})
                add_source(db, row, event_id, "manual", "generated", now)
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
