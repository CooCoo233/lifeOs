from datetime import UTC, date, datetime, time, timedelta
from json import loads
from typing import Literal

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.task_entities_v11 import EPOCH, SHANGHAI, epoch_microseconds
from app.models import AuditEvent, DailyPlanArrangement, HistorySnapshot, Plan, Task
from app.schemas.history_snapshot import (
    HistorySnapshotData,
    HistorySnapshotResource,
    HistorySnapshotResourceV2,
    HistorySnapshotResourceV3,
    SnapshotCompletion,
    SnapshotDailyRecord,
    SnapshotDailyRecordV2,
    SnapshotHabit,
    SnapshotPlan,
    SnapshotPlanCompletionV2,
    SnapshotSummary,
    SnapshotSummaryV2,
    SnapshotTask,
    SnapshotTaskCompletionV2,
    SnapshotTaskV2,
)
from app.core.business_time import business_day
from app.db.transactions import immediate_transaction
from app.services.daily_history import read_daily
from app.services.habit_stats import completion, daily_stats

SnapshotVersion = Literal[1, 2, 3]
SnapshotResource = HistorySnapshotResource | HistorySnapshotResourceV2 | HistorySnapshotResourceV3


class SnapshotExists(Exception):
    """该账号已经保存过这一天。"""


class FutureSnapshotDate(Exception):
    """未来的工作日期不能保存快照。"""


class SnapshotNeedsUpgrade(Exception):
    """当前日或已保存的 v2 无法完整表示为 v1。"""


def _find_snapshot(db: Session, user_id: int, day: date) -> HistorySnapshot | None:
    return db.scalar(select(HistorySnapshot).where(
        HistorySnapshot.user_id == user_id,
        HistorySnapshot.record_date == day,
    ))


def _to_resource(snapshot: HistorySnapshot, version: SnapshotVersion = 1) -> SnapshotResource:
    # v1 projection stays: the default frontend history path still reads these routes.
    identity = dict(id=snapshot.id, date=snapshot.record_date, created_at=snapshot.created_at)
    if snapshot.schema_version == 3:
        if version == 3:
            return HistorySnapshotResourceV3(schema_version=3, **identity, **snapshot.payload)
        if version == 2:
            return HistorySnapshotResourceV2(schema_version=2, **identity, **snapshot.payload["legacy_v2"])
        legacy = snapshot.payload.get("legacy_v1")
        if legacy is None:
            raise SnapshotNeedsUpgrade
        return HistorySnapshotResource(schema_version=1, **identity, **legacy)
    if snapshot.schema_version == 2:
        if version in (2,3):
            return HistorySnapshotResourceV2(schema_version=2, **identity, **snapshot.payload)
        legacy = snapshot.payload.get("legacy_v1")
        if legacy is None:
            raise SnapshotNeedsUpgrade
        return HistorySnapshotResource(schema_version=1, **identity, **legacy)
    return HistorySnapshotResource(schema_version=snapshot.schema_version, **identity, **snapshot.payload)


def get_snapshot(db: Session, user_id: int, day: date, version: SnapshotVersion = 1) -> SnapshotResource | None:
    """读取已冻结内容，不查询习惯、打卡、计划或任务。"""
    snapshot = _find_snapshot(db, user_id, day)
    return _to_resource(snapshot, version) if snapshot is not None else None


def _completion(done: int, total: int) -> SnapshotCompletion:
    # Frozen v1 DTO has an integer rate; the live endpoint distinguishes null.
    return SnapshotCompletion(done=done, total=total, rate=completion(done, total).rate or 0)


def _base_day(db: Session, user_id: int, day: date) -> tuple[list[SnapshotHabit], list[SnapshotPlan], SnapshotCompletion]:
    daily = daily_stats(db, user_id, day, day).days[0]
    habits = [
        SnapshotHabit(id=item.habit_id, name=item.rule.name, note=item.rule.note, createdAt=item.created_at_date,
                      completed=item.completed, streak=item.streak)
        for item in daily.items
    ]
    plans = [
        SnapshotPlan(id=plan.id, date=plan.plan_date, title=plan.title, time=plan.time, done=plan.done)
        for plan in db.scalars(select(Plan).where(Plan.user_id == user_id, Plan.plan_date == day, Plan.deleted_at.is_(None))
                               .order_by(Plan.time.is_(None), Plan.time, Plan.id))
    ]
    return habits, plans, _completion(daily.completion.done, daily.completion.total)


def _project_v1(
    db: Session, user_id: int, day: date, habits: list[SnapshotHabit], plans: list[SnapshotPlan],
    habit_summary: SnapshotCompletion,
) -> HistorySnapshotData:
    tasks = []
    for task in db.scalars(select(Task).where(Task.user_id == user_id, Task.due == day, Task.deleted_at.is_(None))
                           .order_by(Task.created_at, Task.id)):
        status = task.status
        if status is None:
            raise SnapshotNeedsUpgrade
        tasks.append(SnapshotTask(id=task.id, title=task.title, due=day, note=task.note, priority=task.priority,
                                  status=status))
    plan_summary = _completion(sum(plan.done for plan in plans), len(plans))
    task_summary = _completion(sum(task.status == "done" for task in tasks), len(tasks))
    overall = _completion(
        habit_summary.done + plan_summary.done + task_summary.done, len(habits) + len(plans) + len(tasks),
    )
    return HistorySnapshotData(
        record=SnapshotDailyRecord(date=day, habits=habits, plans=plans, tasks=tasks),
        summary=SnapshotSummary(habits=habit_summary, plans=plan_summary, tasks=task_summary, overall=overall),
    )


def _plan_completion(tasks: list[SnapshotTaskV2], day: date, today: date) -> SnapshotPlanCompletionV2:
    if day < today:
        # This batch does not capture all Task/Arrangement changes needed for historical membership.
        return SnapshotPlanCompletionV2(done=None, total=None, rate=None, unknown_count=None,
                                       reason="historical_plan_membership_unknown")
    start = datetime.combine(day, time.min, SHANGHAI)
    planned = [task for task in tasks if (task.arrangement_date == day or task.scheduled_date == day)
               and task.life != "archived" and task.outcome != "skipped"]
    known = [task for task in planned if task.outcome != "completed"
             or (task.completed_at is not None and task.completed_at >= start)]
    unknown = sum(task.outcome == "completed" and task.completed_at is None for task in planned)
    done = sum(task.outcome == "completed" for task in known)
    return SnapshotPlanCompletionV2(done=done, total=len(known), rate=completion(done, len(known)).rate,
                                    unknown_count=unknown, reason="legacy_no_event" if unknown else None)


def _project_v2(
    db: Session, user_id: int, day: date, now: datetime, habits: list[SnapshotHabit], plans: list[SnapshotPlan],
    habit_summary: SnapshotCompletion,
) -> dict:
    arrangement = DailyPlanArrangement
    rows = db.execute(
        select(Task, arrangement)
        .outerjoin(arrangement, and_(arrangement.user_id == Task.user_id, arrangement.task_id == Task.id,
                                     arrangement.arrangement_date == day.isoformat(), arrangement.deleted_at.is_(None)))
        .where(Task.user_id == user_id, Task.deleted_at.is_(None),
               or_(Task.due == day, Task.scheduled_date == day.isoformat(), arrangement.id.is_not(None)))
        .order_by(Task.created_at, Task.id),
    )
    tasks = [
        SnapshotTaskV2(
            id=task.id, title=task.title, note=task.note, priority=task.priority, life=task.life, outcome=task.outcome,
            due=task.due, scheduled_date=task.scheduled_date, arrangement_date=day if item else None,
            arrangement_time=item.time if item else None,
            completed_at=EPOCH + timedelta(microseconds=task.completed_at) if task.completed_at is not None else None,
            completion_time_known=bool(task.completion_time_known),
        )
        for task, item in rows
    ]
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.user_id == user_id, AuditEvent.event_type == "task.complete",
                                 AuditEvent.business_date == day.isoformat(),
                                 AuditEvent.recorded_at <= epoch_microseconds(now))
        .order_by(AuditEvent.recorded_at, AuditEvent.id),
    )
    completions = [
        SnapshotTaskCompletionV2(
            event_id=event.id, task_id=event.subject_key, title=loads(event.after_json).get("title"),
            business_date=day, completed_at=EPOCH + timedelta(microseconds=event.recorded_at),
        )
        for event in events
    ]
    record = SnapshotDailyRecordV2(date=day, habits=habits, plans=plans, tasks=tasks, completions=completions,
                                   due_task_ids=[task.id for task in tasks if task.due == day])
    summary = SnapshotSummaryV2(
        habits=habit_summary, plans=_completion(sum(plan.done for plan in plans), len(plans)),
        task_plan=_plan_completion(tasks, day, business_day(now)), recorded_task_completions=len(completions),
    )
    return {"formula_version": 1, "record": record.model_dump(mode="json", by_alias=True),
            "summary": summary.model_dump(mode="json")}


def create_snapshot(
    db: Session, user_id: int, day: date, version: SnapshotVersion = 1,
) -> SnapshotResource:
    """在明确的 SQLite 写事务内冻结源数据并插入，成功提交后才返回。"""
    with immediate_transaction(db, reset_read=True):
        return build_snapshot(db, user_id, day, version)


def build_snapshot(db: Session, user_id: int, day: date, version: SnapshotVersion) -> SnapshotResource:
    now = datetime.now(UTC)
    if day > business_day(now):
        raise FutureSnapshotDate
    if _find_snapshot(db, user_id, day) is not None:
        raise SnapshotExists
    base = _base_day(db, user_id, day)
    if version >= 2:
        payload = _project_v2(db, user_id, day, now, *base)
        if version == 3:
            daily = read_daily(db,user_id,day,now)
            daily["source"] = "frozen"
            daily["coverage_started_at"] = daily["coverage_started_at"].isoformat()
            for event in daily["completions"]:
                event["completed_at"] = event["completed_at"].isoformat()
            payload = {**payload,"legacy_v2":payload,"task_paths":daily["task_paths"],
                       "path_knowledge":daily["knowledge"],"daily_history":daily}
    try:
        legacy = _project_v1(db, user_id, day, *base).model_dump(mode="json", by_alias=True, exclude_none=True)
    except SnapshotNeedsUpgrade:
        if version == 1:
            raise
    else:
        if version >= 2:
            payload["legacy_v1"] = legacy
        else:
            payload = legacy
    snapshot = db.scalar(
        insert(HistorySnapshot)
        .values(user_id=user_id, record_date=day, schema_version=version, created_at=now, payload=payload)
        .on_conflict_do_nothing(index_elements=[HistorySnapshot.user_id, HistorySnapshot.record_date])
        .returning(HistorySnapshot)
    )
    if snapshot is None:
        raise SnapshotExists
    return _to_resource(snapshot, version)
