"""Habit rule timelines and writes scoped to a single account."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from json import loads

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core import business_time
from app.db.task_entities_v11 import epoch_microseconds
from app.models import AuditEvent, GoalHabit, Habit, HabitCheckin, HabitPlanLink, HabitRuleVersion, Plan, PlanHabit, TaskHabit
from app.schemas.habit import HabitCreate, HabitResponse, HabitStatus, RuleChange, RuleResponse
from app.services.audit import record_event
from app.services.entities import find_owned
from app.services.transactions import api_write as habit_write

_RULE_FIELDS = ("name", "note", "status", "frequency_kind", "weekly_target")
# Existing fixture callers can still replace the Habit clock.
utc_now = business_time.utc_now


def business_day(now: datetime | None = None) -> date:
    return business_time.business_day(now or utc_now())


def owned_habit(db: Session, user_id: int, habit_id: str) -> Habit:
    habit = find_owned(db, Habit, user_id, habit_id)
    if habit is None:
        raise HTTPException(404, "习惯不存在")
    return habit


def owned_plan(db: Session, user_id: int, plan_id: str) -> Plan:
    plan = find_owned(db, Plan, user_id, plan_id)
    if plan is None:
        raise HTTPException(404, "计划不存在")
    return plan


def rule_on(rules: list[HabitRuleVersion], day: date) -> HabitRuleVersion | None:
    """A rule ends at (but excludes) the next rule's effective date."""
    return next((rule for rule in reversed(rules) if rule.effective_from <= day), None)


def habit_rules(db: Session, habit_id: str) -> list[HabitRuleVersion]:
    return list(db.scalars(select(HabitRuleVersion).where(HabitRuleVersion.habit_id == habit_id)
                           .order_by(HabitRuleVersion.effective_from)))


def restored_on(db: Session, user_id: int, habit_id: str | None = None) -> dict[str, date]:
    """A restored draft never had an obligation before its latest recovery.

    An effective habit deleted to the recycle bin and restored keeps its
    earlier obligations and check-ins, so only draft restores count here.
    Legacy events without a draft flag are draft restores by construction.
    """
    query = select(AuditEvent).where(
        AuditEvent.user_id == user_id, AuditEvent.event_type == "habit.restore-from-trash",
    )
    if habit_id is not None:
        query = query.where(AuditEvent.subject_key == habit_id)
    result: dict[str, date] = {}
    for event in db.scalars(query):
        deletion_id = loads(event.before_json).get("deletion_event_id")
        deletion = db.get(AuditEvent, deletion_id) if deletion_id else None
        if deletion is not None and loads(deletion.before_json).get("draft") is False:
            continue
        day = date.fromisoformat(event.business_date)
        if day > result.get(event.subject_key, date.min):
            result[event.subject_key] = day
    return result


def owner_timelines(
    db: Session, user_id: int, through: date | None = None,
) -> list[tuple[Habit, list[HabitRuleVersion]]]:
    habits = list(db.scalars(select(Habit).where(Habit.user_id == user_id, Habit.deleted_at.is_(None))
                             .order_by(Habit.created_on, Habit.id)))
    statement = select(HabitRuleVersion).join(Habit).where(Habit.user_id == user_id, Habit.deleted_at.is_(None))
    if through is not None:
        statement = statement.where(HabitRuleVersion.effective_from <= through)
    grouped: dict[str, list[HabitRuleVersion]] = defaultdict(list)
    for rule in db.scalars(statement.order_by(HabitRuleVersion.habit_id, HabitRuleVersion.effective_from)):
        grouped[rule.habit_id].append(rule)
    return [(habit, grouped[habit.id]) for habit in habits]


def habit_resource(
    habit: Habit, rules: list[HabitRuleVersion], day: date, *, detailed: bool = False,
) -> HabitResponse:
    current = rule_on(rules, day)
    scheduled = next((rule for rule in rules if rule.effective_from > day), None)
    display = current or scheduled or habit
    return HabitResponse(
        id=habit.id, created_on=habit.created_on, name=display.name, note=display.note,
        status=(current.status if current else "draft") if detailed else None,
        current_rule=RuleResponse.model_validate(current) if detailed and current else None,
        scheduled_rule=RuleResponse.model_validate(scheduled) if detailed and scheduled else None,
    )


def _rule_values(change: RuleChange, base: HabitRuleVersion | None = None) -> dict:
    values = {key: getattr(base, key) for key in _RULE_FIELDS} if base else {
        "name": None, "note": None, "status": "active", "frequency_kind": "daily", "weekly_target": None,
    }
    values.update(change.model_dump(include=set(_RULE_FIELDS), exclude_unset=True))
    values["note"] = values["note"] or None
    if values["frequency_kind"] == "daily" and "weekly_target" not in change.model_fields_set:
        values["weekly_target"] = None
    if (values["frequency_kind"] == "weekly") != (values["weekly_target"] is not None):
        raise HTTPException(422, "每周规则须指定 1–7 次目标，每日规则不设每周目标")
    return values


def create_habit(db: Session, user_id: int, data: HabitCreate) -> HabitResponse:
    now = utc_now()
    today = business_day(now)
    # createdAt may be present and is ignored. created_on is the server's
    # Shanghai business day and is never backdated from the client.
    effective = data.effective_from or today
    if effective < today:
        raise HTTPException(422, "首次规则生效日期不能早于今天")
    values = _rule_values(data)
    habit = Habit(user_id=user_id, name=data.name, note=values["note"], created_on=today)
    db.add(habit)
    db.flush()
    rule = HabitRuleVersion(habit_id=habit.id, effective_from=effective, created_at=now, **values)
    db.add(rule)
    db.flush()
    return habit_resource(habit, [rule], today)


def schedule_rule(
    db: Session, user_id: int, habit_id: str, change: RuleChange, effective: date | None,
    *, replace: bool = False, transition: HabitStatus | None = None,
) -> tuple[HabitResponse, RuleResponse]:
    with habit_write(db):
        habit = owned_habit(db, user_id, habit_id)
        now = utc_now()
        today = business_day(now)
        start = effective or (today + timedelta(days=1))
        if start <= today or start < habit.created_on:
            raise HTTPException(422, "规则只能从未来日期开始生效，且不能早于习惯创建日")
        rules = habit_rules(db, habit_id)
        base = rule_on(rules, start)
        exact = base if base is not None and base.effective_from == start else None
        if replace and exact is None:
            raise HTTPException(404, "预约规则不存在")
        if not replace and exact is not None:
            raise HTTPException(409, "该生效日期已存在规则")
        if base is None:
            raise HTTPException(422, "生效日期不能早于习惯的首条规则")
        if transition == "archived" and base.status == "archived":
            raise HTTPException(409, "该日期习惯已归档")
        if transition == "active" and base.status == "active":
            raise HTTPException(409, "该日期习惯已启用")
        values = _rule_values(change, base)
        if transition is not None:
            values["status"] = transition
        if exact is not None:
            for field, value in values.items():
                setattr(exact, field, value)
            result = exact
        else:
            result = HabitRuleVersion(habit_id=habit_id, effective_from=start, created_at=now, **values)
            db.add(result)
            rules.append(result)
            rules.sort(key=lambda rule: rule.effective_from)
        db.flush()
        return habit_resource(habit, rules, today, detailed=True), RuleResponse.model_validate(result)


def delete_draft(db: Session, user_id: int, habit_id: str) -> None:
    """Soft-delete a habit into the recycle bin.

    A never-effective draft without check-ins or links keeps the original
    path: its future rules are frozen into the deletion event and removed,
    so retention can pass the original effective date. An effective habit
    keeps rules, check-ins and links untouched; only the deletion marker
    is set, and restoring clears it with history intact.
    """
    with habit_write(db):
        habit = owned_habit(db, user_id, habit_id)
        now = utc_now()
        day = business_day(now)
        timeline = habit_rules(db, habit_id)
        referenced = any(
            db.scalar(select(model.habit_id).where(model.habit_id == habit_id).limit(1)) is not None
            for model in (HabitCheckin, HabitPlanLink, PlanHabit, TaskHabit, GoalHabit)
        )
        if rule_on(timeline, day) is None and referenced:
            raise HTTPException(409, "从未生效且仍有关联的习惯须先解除关联再删除")
        draft = rule_on(timeline, day) is None
        deleted_at = epoch_microseconds(now)
        record_event(db, user_id, "habit.soft-delete", "habit", habit_id, day, now,
                     {"name": habit.name, "draft": draft,
                      "rules": [RuleResponse.model_validate(item).model_dump(mode="json")
                                for item in timeline]},
                     {"deleted_at": deleted_at}, {"deleted_at": deleted_at, "revision": habit.revision + 1})
        if draft:
            for version in timeline:
                db.delete(version)
            db.flush()
        habit.deleted_at = deleted_at
        habit.revision += 1


def restore_draft(db: Session, habit: Habit, operation_id: str, signature: str,
                  new_name: str | None = None) -> None:
    """Restore frozen rules inside the caller's revision-checked transaction."""
    user_id, habit_id = habit.user_id, habit.id
    deletion = db.scalar(select(AuditEvent).where(
        AuditEvent.user_id == user_id, AuditEvent.subject_key == habit_id,
        AuditEvent.event_type == "habit.soft-delete", AuditEvent.recorded_at == habit.deleted_at,
        func.coalesce(func.json_extract(AuditEvent.result_json, "$.revision"), habit.revision) == habit.revision,
    ).order_by(text("audit_events.rowid DESC")).limit(1))
    if deletion is None:
        raise HTTPException(409, "无法安全恢复原习惯规则")
    draft = loads(deletion.before_json).get("draft") is not False
    if draft and habit_rules(db, habit_id):
        raise HTTPException(409, "无法安全恢复原习惯规则")
    timeline = [RuleResponse.model_validate(values) for values in loads(deletion.before_json)["rules"]]
    now = utc_now()
    day = business_day(now)
    record_event(db, user_id, "habit.restore-from-trash", "habit", habit_id, day, now,
                 {"deleted_at": habit.deleted_at, "deletion_event_id": deletion.id, "name": habit.name},
                 {"deleted_at": None, "name": new_name or habit.name},
                 {"habit_id": habit_id, "business_date": day.isoformat(), "revision": habit.revision + 1},
                 operation_id=operation_id, request_hash=signature)
    if draft:
        for rule in timeline:
            values = rule.model_dump()
            if new_name:
                values["name"] = new_name
            db.add(HabitRuleVersion(habit_id=habit_id, **values))
    elif new_name:
        # 改名恢复只改覆盖今天与未来规则，更早的历史规则名保持原样。
        versions = habit_rules(db, habit_id)
        current = rule_on(versions, day)
        for version in versions:
            if version is current or version.effective_from > day:
                version.name = new_name
    if new_name:
        habit.name = new_name
    habit.deleted_at = None
    habit.revision += 1


def change_plan_link(db: Session, user_id: int, habit_id: str, plan_id: str, *, linked: bool) -> None:
    with habit_write(db):
        owned_habit(db, user_id, habit_id)
        if not linked:
            plan = db.get(Plan,plan_id)
            if plan is not None and plan.user_id == user_id and plan.deleted_at is not None:
                _unlink_frozen_plan_edge(db,plan,habit_id)
                return
        owned_plan(db, user_id, plan_id)
        link = db.get(HabitPlanLink, (habit_id, plan_id))
        if linked and link is None:
            db.add(HabitPlanLink(habit_id=habit_id, plan_id=plan_id, user_id=user_id))
        elif not linked and link is not None:
            db.delete(link)


def _unlink_frozen_plan_edge(db: Session, plan: Plan, habit_id: str) -> None:
    deletion = db.scalar(select(AuditEvent).where(
        AuditEvent.event_type=="entity.soft-delete", AuditEvent.subject_kind=="legacy_plan",
        AuditEvent.subject_key==plan.id, AuditEvent.user_id==plan.user_id, AuditEvent.recorded_at==plan.deleted_at,
    ).order_by(AuditEvent.id.desc()).limit(1))
    if deletion is None:
        return
    edge = next((item for item in loads(deletion.before_json)["links"] if item["habit_id"]==habit_id),None)
    if edge is None:
        return
    existing = db.scalar(select(AuditEvent.id).where(
        AuditEvent.user_id==plan.user_id, AuditEvent.event_type=="relation.unlink",
        func.json_extract(AuditEvent.after_json,"$.deletion_event_id")==deletion.id,
        func.json_extract(AuditEvent.after_json,"$.habit_id")==habit_id,
    ).limit(1))
    if existing is None:
        now = utc_now()
        record_event(db,plan.user_id,"relation.unlink","relation",plan.id,business_day(now),now,
                     {**edge,"plan_id":plan.id,"relationship":"habit_plan_links"},
                     {"habit_id":habit_id,"deletion_event_id":deletion.id},{"unlinked":True})
