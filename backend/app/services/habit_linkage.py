"""Long-term Habit relations and Task completion/reopen under one write lock."""

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.task_actions import TaskActionConflict, apply_task_action, replay_task_action, task_request_hash
from app.db.task_entities_v11 import EPOCH
from app.models import AuditEvent, Habit, HabitCheckin, HabitCheckinSource, PlanHabit, PlanPhase, ProjectPlan, Task, TaskHabit
from app.services import habit_rules as rules
from app.services.audit import record_event
from app.services.habit_checkins import active_sources, add_source, apply_revision, checkin_row, release_sources

Relation = Literal["plan", "task"]
_UNSET = object()
from app.services.transactions import api_write


def _parent(db: Session, user_id: int, relation: Relation, key: str, *, active: bool = True) -> ProjectPlan | Task:
    model = ProjectPlan if relation == "plan" else Task
    row = db.scalar(select(model).where(model.user_id == user_id, model.id == key))
    if row is None or (active and row.deleted_at is not None):
        raise HTTPException(404, "关联对象不存在")
    return row


def _linked_habits(db: Session, user_id: int, relation: Relation, parent_id: str) -> list:
    model, key = (PlanHabit, PlanHabit.plan_id) if relation == "plan" else (TaskHabit, TaskHabit.task_id)
    return list(db.execute(select(model, Habit)
                           .join(Habit, (Habit.id == model.habit_id) & (Habit.user_id == model.user_id))
                           .where(key == parent_id, model.user_id == user_id)
                           .order_by(Habit.id)))


def list_relations(db: Session, user_id: int, relation: Relation, parent_id: str) -> list[dict]:
    _parent(db, user_id, relation, parent_id, active=False)
    today = rules.business_day()
    result = []
    for edge, habit in _linked_habits(db, user_id, relation, parent_id):
        rule = rules.rule_on(rules.habit_rules(db, habit.id), today)
        item = {f"{relation}_id": parent_id, "habit_id": habit.id, "name": rule.name if rule else habit.name,
                "status": "deleted" if habit.deleted_at is not None else rule.status if rule else "draft"}
        if relation == "plan":
            item["phase_id"] = edge.phase_id
        result.append(item)
    return result


def _add_task_habit(db: Session, task: Task, habit: Habit, now: datetime) -> None:
    db.add(TaskHabit(task_id=task.id, habit_id=habit.id, user_id=task.user_id))
    day = rules.business_day(now)
    rule = rules.rule_on(rules.habit_rules(db, habit.id), day)
    identity = {"task_id": task.id, "habit_id": habit.id, "habit_name": rule.name if rule else habit.name,
                "parent_name": task.title, "phase_id": None}
    after = {**identity, "linked": True}
    record_event(db, task.user_id, "task_habit.link", "task_habit", task.id, day, now,
                 {**identity, "linked": False}, after, after)


def link_new_task_habits(db: Session, task: Task, ids: list[str], now: datetime) -> None:
    """Create the same relationships and audit records as PUT, inside the caller's write."""
    if not ids:
        return
    habits = {row.id: row for row in db.scalars(select(Habit).where(
        Habit.user_id == task.user_id, Habit.id.in_(ids), Habit.deleted_at.is_(None),
    ))}
    if len(habits) != len(ids):
        raise HTTPException(404, "习惯不存在")
    for key in sorted(ids):
        _add_task_habit(db, task, habits[key], now)
    db.flush()


def change_relation(
    db: Session, user_id: int, relation: Relation, parent_id: str, habit_id: str, *, linked: bool,
    phase_id: str | None = None, expected_phase_id: str | None | object = _UNSET,
) -> None:
    with api_write(db):
        parent = _parent(db, user_id, relation, parent_id, active=linked)
        habit = db.scalar(select(Habit).where(Habit.user_id == user_id, Habit.id == habit_id))
        if habit is None or (linked and habit.deleted_at is not None):
            raise HTTPException(404, "习惯不存在")
        model = PlanHabit if relation == "plan" else TaskHabit
        edge = db.get(model, (parent_id, habit_id))
        old_phase_id = edge.phase_id if relation == "plan" and edge is not None else None
        if linked and edge is not None and old_phase_id == phase_id:
            return
        if not linked and edge is None:
            return
        if linked and ((edge is not None and expected_phase_id != old_phase_id)
                       or (edge is None and expected_phase_id is not _UNSET)):
            raise HTTPException(409, "阶段关联已改变，请重新读取")
        if linked and phase_id is not None:
            phase = db.scalar(select(PlanPhase).where(
                PlanPhase.id == phase_id, PlanPhase.user_id == user_id, PlanPhase.deleted_at.is_(None),
            ))
            if phase is None:
                raise HTTPException(404, "阶段不存在")
            if phase.plan_id != parent_id:
                raise HTTPException(422, "阶段不属于当前计划")
        if not linked:
            db.delete(edge)
        elif edge is not None:
            edge.phase_id = phase_id
        elif relation == "plan":
            db.add(PlanHabit(plan_id=parent_id, habit_id=habit_id, user_id=user_id, phase_id=phase_id))
        else:
            _add_task_habit(db, parent, habit, rules.utc_now())
            return

        now = rules.utc_now()
        day = rules.business_day(now)
        current_rule = rules.rule_on(rules.habit_rules(db, habit_id), day)
        identity = {f"{relation}_id": parent_id, "habit_id": habit_id,
                    "habit_name": current_rule.name if current_rule else habit.name,
                    "parent_name": parent.name if relation == "plan" else parent.title}
        before = {**identity, "linked": edge is not None, "phase_id": old_phase_id}
        after = {**identity, "linked": linked, "phase_id": phase_id}
        kind = f"{relation}_habit"
        record_event(db, user_id, f"{kind}.{'link' if linked else 'unlink'}", kind, parent_id, day, now, before, after, after)


def _event_sources(db: Session, user_id: int, event_id: str | None) -> list[HabitCheckinSource]:
    return list(db.scalars(select(HabitCheckinSource).where(
        HabitCheckinSource.source_event_id == event_id,
        HabitCheckinSource.user_id == user_id,
        HabitCheckinSource.kind == "task",
    ).order_by(HabitCheckinSource.habit_id)))


def completion_candidates(db: Session,user_id: int,task_id: str,day: date) -> list[dict]:
    candidates = []
    for _, habit in _linked_habits(db, user_id, "task", task_id):
        rule = rules.rule_on(rules.habit_rules(db, habit.id), day)
        eligible = habit.deleted_at is None and rule is not None and rule.status == "active"
        candidates.append({"habit_id": habit.id, "name": rule.name if rule else habit.name,
                           "selected": eligible, "eligible": eligible,
                           "reason": None if eligible else "inactive_rule"})
    return candidates


def completion_options(db: Session, user_id: int, task_id: str) -> dict:
    # A single read view covers the source state, Task revision and candidate rules.
    connection = db.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    task = _parent(db, user_id, "task", task_id)
    day = rules.business_day()
    candidates = completion_candidates(db,user_id,task_id,day)
    event = db.get(AuditEvent, task.current_completion_id) if task.current_completion_id else None
    completed_at = (EPOCH + timedelta(microseconds=task.completed_at)) if task.completed_at is not None else None
    return {
        "task_id": task.id, "task_revision": task.revision, "business_date": day.isoformat(), "candidates": candidates,
        "target_completion_id": task.current_completion_id,
        "target_type": ("legacy_baseline" if event.event_type == "migration.baseline" else "task.complete") if event else None,
        "completed_at": completed_at,
        "undo_options": [{"habit_id": source.habit_id, "effect": source.effect, "released": source.released_by is not None}
                         for source in _event_sources(db, user_id, task.current_completion_id)],
    }


def _invalid_habits(reasons: list[dict]) -> None:
    if reasons:
        raise HTTPException(422, {"message": "所选习惯暂不可处理，未提交任务操作", "habit_results": reasons})


def _completion_results(db: Session, user_id: int, task_id: str, day: date, habit_ids: tuple[str, ...]) -> list[dict]:
    linked = {habit.id: habit for _, habit in _linked_habits(db, user_id, "task", task_id)} if habit_ids else {}
    results, rejected = [], []
    for habit_id in habit_ids:
        habit = linked.get(habit_id)
        rule = rules.rule_on(rules.habit_rules(db, habit_id), day) if habit is not None else None
        if habit is None or habit.deleted_at is not None or rule is None or rule.status != "active":
            rejected.append({"habit_id": habit_id, "status": "rejected",
                             "reason": "not_linked" if habit is None else "inactive_rule"})
            continue
        current = db.get(HabitCheckin, (habit_id, day))
        effect = "supported" if current is not None and current.completed else "generated"
        results.append({"habit_id": habit_id, "status": effect, "business_date": day.isoformat()})
    _invalid_habits(rejected)
    return results


def _reopen_results(
    db: Session, user_id: int, target_id: str | None, habit_ids: tuple[str, ...],
) -> tuple[list[dict], list[HabitCheckinSource]]:
    by_id = {source.habit_id: source for source in _event_sources(db, user_id, target_id)}
    _invalid_habits([{"habit_id": habit_id, "status": "rejected", "reason": "no_source_for_completion"}
                     for habit_id in habit_ids if habit_id not in by_id])
    releases, results = [], []
    selected = set(habit_ids)
    for habit_id, source in by_id.items():
        if habit_id not in selected:
            status, reason = "retained", "keep"
        elif source.released_by is not None:
            status, reason = "retained", "source_already_released"
        else:
            releases.append(source)
            active = active_sources(db, user_id, habit_id, source.checkin_date)
            status, reason = ("retained", "other_sources") if len(active) > 1 else ("reverted", None)
        results.append({"habit_id": habit_id, "status": status, "reason": reason,
                        "business_date": source.checkin_date.isoformat()})
    return results, releases


def complete_task_in_transaction(db: Session, task: Task, operation_id: str, expected_revision: int,
                                 ids: tuple[str, ...], now: datetime) -> dict[str, Any]:
    """Apply completion and check-in sources on the caller's transaction and clock."""
    day = rules.business_day(now)
    results = _completion_results(db, task.user_id, task.id, day, ids)
    result = apply_task_action(db, task, "complete", operation_id=operation_id,
                               expected_revision=expected_revision, now=now, habit_ids=ids, habit_results=results)
    for item in results:
        before = db.get(HabitCheckin, (item["habit_id"], day))
        created = before is None
        snapshot = None if before is None else (before.revision, before.state, before.value, before.completed)
        row = checkin_row(db, task.user_id, item["habit_id"], day, now)
        add_source(db, row, operation_id, "task", item["status"], now)
        db.flush()
        db.refresh(row)
        apply_revision(
            row, created=created, before=1 if snapshot is None else snapshot[0],
            before_state=None if snapshot is None else snapshot[1],
            before_value=None if snapshot is None else snapshot[2],
            before_completed=None if snapshot is None else snapshot[3],
        )
    return result


def task_completion_action(
    db: Session, user_id: int, task_id: str, action: Literal["complete", "reopen"], operation_id: str,
    expected_revision: int, habit_ids: list[str], target_completion_id: str | None = None,
) -> dict[str, Any]:
    ids = tuple(sorted(habit_ids))
    with api_write(db):
        try:
            signature = task_request_hash(task_id, action, expected_revision, target_completion_id, habit_ids=ids)
            replay = replay_task_action(db, user_id, operation_id, signature)
            if replay is not None:
                return replay
            task = _parent(db, user_id, "task", task_id)
            if task.revision != expected_revision:
                raise TaskActionConflict("任务版本已改变。")
            if task.life == "archived":
                raise TaskActionConflict("请先恢复已归档的任务。")
            if action == "reopen" and (target_completion_id is None or task.current_completion_id != target_completion_id):
                raise TaskActionConflict("当前完成事件已改变。")
            now = rules.utc_now()
            if action == "complete":
                return complete_task_in_transaction(db, task, operation_id, expected_revision, ids, now)
            results, releases = _reopen_results(db, user_id, target_completion_id, ids)
            result = apply_task_action(
                db, task, action, operation_id=operation_id, expected_revision=expected_revision,
                target_event_id=target_completion_id, now=now, habit_ids=ids, habit_results=results,
            )
            for source in releases:
                row = db.get(HabitCheckin, (source.habit_id, source.checkin_date))
                snapshot = (row.revision, row.state, row.value, row.completed)
                release_sources(db, row, [source], operation_id, now)
                db.flush()
                db.refresh(row)
                apply_revision(
                    row, created=False, before=snapshot[0], before_state=snapshot[1],
                    before_value=snapshot[2], before_completed=snapshot[3],
                )
            return result
        except TaskActionConflict as exc:
            raise HTTPException(409, str(exc)) from None


def task_skip_action(
    db: Session, user_id: int, task_id: str, action: Literal["skip", "restore-skip"],
    operation_id: str, expected_revision: int, restored_life: Literal["not_started", "in_progress"] | None = None,
) -> dict[str, Any]:
    """Use the existing Task audit transition for an individual execution."""
    with api_write(db):
        try:
            signature = task_request_hash(task_id, action, expected_revision, restored_life=restored_life)
            replay = replay_task_action(db, user_id, operation_id, signature)
            if replay is not None:
                return replay
            task = _parent(db, user_id, "task", task_id)
            if task.life == "archived":
                raise TaskActionConflict("请先恢复已归档的任务。")
            return apply_task_action(db, task, action, operation_id=operation_id,
                                     expected_revision=expected_revision, restored_life=restored_life, now=rules.utc_now())
        except TaskActionConflict as exc:
            raise HTTPException(409, str(exc)) from None
