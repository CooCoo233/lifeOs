from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models import Habit, HabitCheckin, HistorySnapshot, Plan, Task
from app.schemas.history_snapshot import (
    HistorySnapshotData,
    HistorySnapshotResource,
    SnapshotCompletion,
    SnapshotDailyRecord,
    SnapshotHabit,
    SnapshotPlan,
    SnapshotSummary,
    SnapshotTask,
)

# 保存资格只判断服务当前的工作日。现代上海时间固定为 UTC+08:00。
_SHANGHAI = timezone(timedelta(hours=8), "Asia/Shanghai")
_STREAK_LIMIT = 365
_SCHEMA_VERSION = 1


class SnapshotExists(Exception):
    """该账号已经保存过这一天。"""


class FutureSnapshotDate(Exception):
    """未来的工作日期不能保存快照。"""


def _find_snapshot(db: Session, user_id: int, day: date) -> HistorySnapshot | None:
    return db.scalar(select(HistorySnapshot).where(
        HistorySnapshot.user_id == user_id,
        HistorySnapshot.record_date == day,
    ))


def _to_resource(snapshot: HistorySnapshot) -> HistorySnapshotResource:
    return HistorySnapshotResource(
        id=snapshot.id,
        date=snapshot.record_date,
        created_at=snapshot.created_at,
        schema_version=snapshot.schema_version,
        **snapshot.payload,
    )


def get_snapshot(db: Session, user_id: int, day: date) -> HistorySnapshotResource | None:
    """读取已冻结内容，不查询习惯、打卡、计划或任务。"""
    snapshot = _find_snapshot(db, user_id, day)
    return _to_resource(snapshot) if snapshot is not None else None


def _daily_habits(db: Session, user_id: int, day: date) -> list[SnapshotHabit]:
    habits = db.scalars(
        select(Habit).where(Habit.user_id == user_id).order_by(Habit.created_on, Habit.id)
    ).all()
    start = date.fromordinal(max(1, day.toordinal() - _STREAK_LIMIT + 1))
    rows = db.execute(
        select(HabitCheckin.habit_id, HabitCheckin.checkin_date)
        .join(Habit, Habit.id == HabitCheckin.habit_id)
        .where(Habit.user_id == user_id, HabitCheckin.checkin_date.between(start, day))
    )
    checkins: dict[str, set[int]] = defaultdict(set)
    for habit_id, checkin_date in rows:
        checkins[habit_id].add(checkin_date.toordinal())

    result = []
    for habit in habits:
        completed_days = checkins[habit.id]
        streak = 0
        for ordinal in range(day.toordinal(), start.toordinal() - 1, -1):
            if ordinal not in completed_days:
                break
            streak += 1
        result.append(SnapshotHabit(
            id=habit.id, name=habit.name, note=habit.note, createdAt=habit.created_on,
            completed=streak > 0, streak=streak,
        ))
    return result


def _completion(done: int, total: int) -> SnapshotCompletion:
    # 非负数的半入取整，和前端 Math.round 一致。
    return SnapshotCompletion(done=done, total=total, rate=(200 * done + total) // (2 * total) if total else 0)


def _project_day(db: Session, user_id: int, day: date) -> HistorySnapshotData:
    habits = _daily_habits(db, user_id, day)
    plans = [
        SnapshotPlan(id=plan.id, date=plan.plan_date, title=plan.title, time=plan.time, done=plan.done)
        for plan in db.scalars(select(Plan).where(Plan.user_id == user_id, Plan.plan_date == day)
                               .order_by(Plan.time.is_(None), Plan.time, Plan.id))
    ]
    tasks = [
        SnapshotTask(id=task.id, title=task.title, due=day, note=task.note, priority=task.priority, status=task.status)
        for task in db.scalars(select(Task).where(Task.user_id == user_id, Task.due == day)
                               .order_by(Task.created_at, Task.id))
    ]
    habit_summary = _completion(sum(habit.completed for habit in habits), len(habits))
    plan_summary = _completion(sum(plan.done for plan in plans), len(plans))
    task_summary = _completion(sum(task.status == "done" for task in tasks), len(tasks))
    overall = _completion(
        habit_summary.done + plan_summary.done + task_summary.done, len(habits) + len(plans) + len(tasks),
    )
    return HistorySnapshotData(
        record=SnapshotDailyRecord(date=day, habits=habits, plans=plans, tasks=tasks),
        summary=SnapshotSummary(habits=habit_summary, plans=plan_summary, tasks=task_summary, overall=overall),
    )


def create_snapshot(db: Session, user_id: int, day: date) -> HistorySnapshotResource:
    """在明确的 SQLite 写事务内冻结源数据并插入，成功提交后才返回。"""
    # 鉴权依赖已经读取过用户；结束该只读事务，避免在其上再 BEGIN。
    db.rollback()
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        now = datetime.now(UTC)
        if day > now.astimezone(_SHANGHAI).date():
            raise FutureSnapshotDate
        if _find_snapshot(db, user_id, day) is not None:
            raise SnapshotExists
        data = _project_day(db, user_id, day)
        snapshot = db.scalar(
            insert(HistorySnapshot)
            .values(user_id=user_id, record_date=day, schema_version=_SCHEMA_VERSION, created_at=now,
                    payload=data.model_dump(mode="json", by_alias=True, exclude_none=True))
            .on_conflict_do_nothing(index_elements=[HistorySnapshot.user_id, HistorySnapshot.record_date])
            .returning(HistorySnapshot)
        )
        if snapshot is None:
            raise SnapshotExists
        result = _to_resource(snapshot)
    return result
