"""User-initiated trash, restoration and audited, serialized final recovery."""

from collections import defaultdict
from datetime import datetime, timedelta
from json import loads
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import bindparam, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.history_v14 import ENTITY_TABLES
from app.db.portability_v16 import is_imported_event
from app.db.task_actions import apply_task_action, task_request_hash
from app.db.task_entities_v11 import EPOCH, SHANGHAI, epoch_microseconds
from app.models import (
    AuditEvent, DailyPlanArrangement, Goal, GoalHabit, GoalPlan, GoalTask, Habit, HabitCheckin, HabitCheckinSource,
    HabitPlanLink, HabitRuleVersion, Milestone, MilestonePlan, Plan, PlanHabit, PlanPhase, PlanTask, ProjectPlan,
    Task, TaskHabit, TaskOccurrence, TaskTemplate,
)
from app.services import habit_rules as rules
from app.services.audit import fingerprint, record_event, snapshot_entity
from app.db.transactions import begin_read_snapshot
from app.services.entities import MODELS, owned_entity
from app.services.recurring_tasks import record_template_revision
from app.services.transactions import api_write


_REFERENCES = {
    Goal: (Milestone.goal_id, GoalPlan.goal_id, GoalTask.goal_id, GoalHabit.goal_id),
    Milestone: (MilestonePlan.milestone_id,),
    ProjectPlan: (PlanPhase.plan_id, PlanTask.plan_id, PlanHabit.plan_id, GoalPlan.plan_id, MilestonePlan.plan_id),
    PlanPhase: (PlanTask.phase_id, PlanHabit.phase_id),
    Task: (PlanTask.task_id, GoalTask.task_id, TaskHabit.task_id, DailyPlanArrangement.task_id),
    Habit: (HabitRuleVersion.habit_id, HabitCheckin.habit_id, HabitPlanLink.habit_id, PlanHabit.habit_id,
            GoalHabit.habit_id, TaskHabit.habit_id),
    TaskTemplate: (TaskOccurrence.template_id,),
    Plan: (HabitPlanLink.plan_id,),
}
_RETENTION = timedelta(days=30) // timedelta(microseconds=1)
_NAME_FIELD = {Goal: "name", Milestone: "name", ProjectPlan: "name", PlanPhase: "name",
               Habit: "name", Task: "title", TaskTemplate: "title", Plan: "title"}


def _norm(name: str) -> str:
    return name.strip().casefold()


def _display_name(db: Session, row) -> str:
    """与各路由页一致的显示名：习惯预约改名优先于当前名。"""
    return _display_names(db, [row])[row.id]


def _display_names(db: Session, rows: list) -> dict[str, str]:
    """Batch display names so recycle-bin listing does not N+1 on habit rules."""
    if not rows:
        return {}
    model = type(rows[0])
    if model is Habit:
        today = rules.business_day(rules.utc_now())
        versions = db.scalars(select(HabitRuleVersion).where(
            HabitRuleVersion.habit_id.in_([row.id for row in rows]),
        ).order_by(HabitRuleVersion.effective_from))
        by_habit: dict[str, list] = defaultdict(list)
        for version in versions:
            by_habit[version.habit_id].append(version)
        names = {}
        for row in rows:
            future = [version for version in by_habit[row.id] if version.effective_from > today]
            names[row.id] = future[-1].name if future else row.name
        return names
    field = _NAME_FIELD.get(model)
    if field is not None:
        return {row.id: getattr(row, field) for row in rows}
    return {row.id: snapshot_entity(row).get("name") or row.id for row in rows}


def _name_conflict(db: Session, row, name: str | None = None) -> bool:
    """现存同类条目是否已用这个名字（恢复会静默重复时为真）。"""
    model = type(row)
    if model not in _NAME_FIELD:
        return False
    target = _norm(name if name is not None else _display_name(db, row))
    alive = list(db.scalars(select(model).where(
        model.user_id == row.user_id, model.deleted_at.is_(None), model.id != row.id)))
    if not alive:
        return False
    alive_names = _display_names(db, alive)
    return any(_norm(alive_names[other.id]) == target for other in alive)


def _name_conflicts(db: Session, model, owner: int, rows: list, *,
                    owned: list | None = None,
                    names: dict[str, str] | None = None) -> dict[str, bool]:
    """Name conflicts for a recycle-bin page without per-row alive scans."""
    if model not in _NAME_FIELD or not rows:
        return {row.id: False for row in rows}
    if owned is None:
        owned = list(db.scalars(select(model).where(model.user_id == owner)))
    alive = [row for row in owned if row.deleted_at is None]
    if names is None:
        names = _display_names(db, [*rows, *alive])
    alive_names = {_norm(names[row.id]) for row in alive}
    return {row.id: _norm(names[row.id]) in alive_names for row in rows}


def _reference_counts(db: Session, model, owner: int, rows: list) -> dict[str, list[dict]]:
    result = defaultdict(list)
    identifiers = [row.id for row in rows]
    for column in dict.fromkeys(_REFERENCES.get(model, ())):
        reference = column.class_
        filters = [column.in_(identifiers)]
        if hasattr(reference, "user_id"):
            filters.append(reference.user_id == owner)
        for key, count in db.execute(select(column, func.count()).where(*filters).group_by(column)):
            result[key].append({"type": reference.__tablename__, "count": count, "field": column.key})
    if model is Task:
        completions = {row.current_completion_id: row.id for row in rows if row.current_completion_id is not None}
        if completions:
            source = HabitCheckinSource
            for key, count in db.execute(select(source.source_event_id, func.count()).where(
                source.user_id == owner, source.source_event_id.in_(completions), source.released_by.is_(None),
            ).group_by(source.source_event_id)):
                result[completions[key]].append({"type": "reversible_habit_sources", "count": count})
    return result


def _references(db: Session, row) -> list[dict]:
    return _reference_counts(db, type(row), row.user_id, [row]).get(row.id, [])


def _restore_warnings(db: Session, model, owner: int, rows: list) -> dict[str, list[dict]]:
    parent_spec = {
        Milestone: (Goal, "goal_id"), PlanPhase: (ProjectPlan, "plan_id"),
        DailyPlanArrangement: (Task, "task_id"),
    }.get(model)
    if parent_spec:
        parent, field = parent_spec
        keys = {getattr(row, field) for row in rows}
        deleted = set(db.scalars(select(parent.id).where(
            parent.id.in_(keys), parent.user_id == owner, parent.deleted_at.is_not(None),
        )))
        return {row.id: [{"type": parent.__tablename__, "id": key, "state": "in_recycle_bin"}]
                for row in rows if (key := getattr(row, field)) in deleted}
    if model is Task:
        return {task_id: [{"type": "task_templates", "id": template_id, "state": "in_recycle_bin"}]
                for task_id, template_id in db.execute(select(TaskOccurrence.task_id, TaskTemplate.id).join(
                    TaskTemplate, (TaskOccurrence.template_id == TaskTemplate.id)
                                  & (TaskOccurrence.user_id == TaskTemplate.user_id),
                ).where(TaskOccurrence.user_id == owner, TaskOccurrence.task_id.in_([row.id for row in rows]),
                        TaskTemplate.deleted_at.is_not(None)))}
    return {}


def _protection(db: Session, table: str, owner: int, keys: list[str]) -> dict:
    statement = text("""SELECT target_key, protected_revision, max(protected_until) FROM data_import_keys
                       WHERE user_id=:owner AND kind=:kind AND target_key IN :keys
                         AND protected_until IS NOT NULL GROUP BY target_key, protected_revision""")
    result = db.execute(statement.bindparams(bindparam("keys", expanding=True)),
                        {"owner": owner, "kind": ENTITY_TABLES[table], "keys": keys})
    return {(key, revision): until for key, revision, until in result}


def _info(db: Session, kind: str, row, now: datetime, *, references: list[dict] | None = None,
          warnings: list[dict] | None = None, protection: dict | None = None,
          name: str | None = None, name_conflict: bool | None = None) -> dict:
    if references is None:
        references = _references(db, row)
    if warnings is None:
        warnings = _restore_warnings(db, type(row), row.user_id, [row]).get(row.id, [])
    eligible_us = row.deleted_at + _RETENTION if row.deleted_at is not None else None
    if eligible_us is not None:
        if protection is None:
            protection = _protection(db, row.__tablename__, row.user_id, [row.id])
        eligible_us = max(eligible_us, protection.get((row.id, row.revision), eligible_us))
    eligible = (EPOCH + timedelta(microseconds=eligible_us)).astimezone(SHANGHAI) if eligible_us is not None else None
    reasons = (["not_in_recycle_bin"] if eligible_us is None else
               ["retention_period"] if epoch_microseconds(now) < eligible_us else [])
    if references:
        reasons.append("business_references")
    can_delete = eligible_us is None
    if isinstance(row,ProjectPlan) and row.life != "archived" and references:
        can_delete = False
    if name is None:
        name = _display_name(db, row)
    if name_conflict is None:
        name_conflict = eligible_us is not None and _name_conflict(db, row)
    else:
        name_conflict = bool(eligible_us is not None and name_conflict)
    return {"kind": kind, "id": row.id, "name": name,
            "revision": row.revision, "deleted_at": row.deleted_at, "eligible_at": eligible,
            "can_purge": not reasons, "can_soft_delete":can_delete,"can_restore":eligible_us is not None,
            "name_conflict": name_conflict,
            "references": references, "blockers": reasons,"restore_warnings":warnings}


def impact(db: Session, user_id: int, kind: str, key: str) -> dict:
    return _info(db, kind, owned_entity(db, user_id, kind, key), rules.utc_now())


def recycle_list(db: Session, user_id: int) -> list[dict]:
    begin_read_snapshot(db)
    now = rules.utc_now()
    result = []
    for kind, model in MODELS.items():
        # One owned-row scan feeds both the deleted page and in-memory name conflicts,
        # avoiding the previous per-row alive SELECT inside _name_conflict.
        owned = list(db.scalars(select(model).where(model.user_id == user_id)))
        rows = [row for row in owned if row.deleted_at is not None]
        if not rows:
            continue
        names = _display_names(db, owned)
        conflicts = _name_conflicts(db, model, user_id, rows, owned=owned, names=names)
        for start in range(0, len(rows), 100):
            chunk = rows[start:start + 100]
            references = _reference_counts(db, model, user_id, chunk)
            warnings = _restore_warnings(db, model, user_id, chunk)
            protection = _protection(db, model.__tablename__, user_id, [row.id for row in chunk])
            result.extend(
                _info(
                    db, kind, row, now,
                    references=references.get(row.id, []),
                    warnings=warnings.get(row.id, []),
                    protection=protection,
                    name=names[row.id],
                    name_conflict=conflicts[row.id],
                )
                for row in chunk
            )
    return sorted(result, key=lambda item: (-item["deleted_at"], item["kind"], item["id"]))


def soft_delete(db: Session, user_id: int, kind: str, key: str) -> None:
    if kind == "habits":
        rules.delete_draft(db, user_id, key)
        return
    with api_write(db):
        row = owned_entity(db, user_id, kind, key)
        if row.deleted_at is not None:
            raise HTTPException(404, "资源不存在")
        if isinstance(row, ProjectPlan) and row.life != "archived" and _references(db, row):
            raise HTTPException(409, "有业务引用的计划须先归档")
        now = rules.utc_now()
        if isinstance(row, Task):
            apply_task_action(db,row,"soft-delete",operation_id=str(uuid4()),expected_revision=row.revision,now=now)
            return
        before = snapshot_entity(row)
        edges = []
        if isinstance(row, Plan):
            edges = db.execute(select(HabitPlanLink, Habit.name)
                               .join(Habit, Habit.id == HabitPlanLink.habit_id)
                               .where(HabitPlanLink.plan_id == row.id, HabitPlanLink.user_id == user_id)).all()
            before["links"] = [{"habit_id": link.habit_id, "habit_name": name, "plan_title": row.title}
                               for link, name in edges]
        row.deleted_at = epoch_microseconds(now)
        row.revision += 1
        if isinstance(row, TaskTemplate):
            record_template_revision(db,row,"delete",rules.business_day(now),now)
        else:
            record_event(db,user_id,"entity.soft-delete",ENTITY_TABLES[row.__tablename__],key,rules.business_day(now),
                         now,before,snapshot_entity(row),{"id":key,"revision":row.revision})
        for link, _ in edges:
            db.delete(link)


def _restore_legacy_plan(db: Session, row: Plan, deleted_at: int) -> None:
    event = db.scalar(select(AuditEvent).where(
        AuditEvent.subject_kind == "legacy_plan", AuditEvent.subject_key == row.id, AuditEvent.user_id == row.user_id,
        AuditEvent.event_type == "entity.soft-delete", AuditEvent.recorded_at == deleted_at,
        func.json_extract(AuditEvent.result_json, "$.revision") == row.revision - 1,
    ).order_by(AuditEvent.id.desc()).limit(1))
    if event is None:
        raise HTTPException(409, "缺少日程删除时的关系证据")
    unlinked = set(db.scalars(select(func.json_extract(AuditEvent.after_json,"$.habit_id")).where(
        AuditEvent.event_type == "relation.unlink", AuditEvent.user_id == row.user_id,
        func.json_extract(AuditEvent.after_json,"$.deletion_event_id") == event.id,
    )))
    for edge in loads(event.before_json)["links"]:
        key = edge["habit_id"]
        habit = db.get(Habit, key)
        if key not in unlinked and habit is not None and habit.user_id == row.user_id and habit.deleted_at is None:
            db.add(HabitPlanLink(plan_id=row.id, habit_id=key, user_id=row.user_id))


def restore(db: Session, user_id: int, kind: str, key: str, operation_id: str, expected_revision: int,
            new_name: str | None = None) -> None:
    new_name = new_name.strip() if new_name else None
    is_task = kind in {"tasks", "occurrences"}
    signature = (task_request_hash(key, "restore-from-trash", expected_revision,
                                   occurrence_restore=kind == "occurrences", new_name=new_name)
                 if is_task
                 else fingerprint("restore", kind, key, expected_revision, *([new_name] if new_name else [])))
    try:
        with api_write(db):
            receipt = db.get(AuditEvent, operation_id)
            if receipt is not None:
                if receipt.user_id != user_id or receipt.request_hash != signature or is_imported_event(db, operation_id):
                    raise HTTPException(409, "操作 ID 已使用")
                return
            row = owned_entity(db, user_id, kind, key)
            if row.deleted_at is None or row.revision != expected_revision:
                raise HTTPException(409, "删除版本已改变")
            if new_name and type(row) not in _NAME_FIELD:
                raise HTTPException(409, "这类条目不能改名恢复")
            if new_name and isinstance(row, Habit) and len(new_name) > 30:
                raise HTTPException(422, "习惯名称最多 30 个字")
            if _name_conflict(db, row, new_name):
                raise HTTPException(409, {"code": "name_conflict",
                                          "message": "已有同名条目，请改名后再恢复"})
            if isinstance(row, Habit):
                rules.restore_draft(db, row, operation_id, signature, new_name)
                return
            now = rules.utc_now()
            if isinstance(row, Task):
                apply_task_action(db,row,"restore-from-trash",operation_id=operation_id,
                                  expected_revision=expected_revision,now=now,
                                  occurrence_restore=kind == "occurrences",new_name=new_name)
                return
            before = snapshot_entity(row)
            if new_name:
                setattr(row, _NAME_FIELD[type(row)], new_name)
            row.deleted_at = None
            row.revision += 1
            if isinstance(row, TaskTemplate):
                day = rules.business_day(now)
                record_template_revision(db,row,"restore",day + timedelta(days=1) if row.state == "active" else day,now)
            record_event(db,user_id,"entity.restore",ENTITY_TABLES[row.__tablename__],key,rules.business_day(now),
                         now,before,snapshot_entity(row),{"id":key,"revision":row.revision},
                         operation_id=operation_id, request_hash=signature)
            if isinstance(row, Plan):
                _restore_legacy_plan(db,row,before["deleted_at"])
    except IntegrityError:
        raise HTTPException(409, "恢复与现有引用或同日安排冲突") from None


def purge(
    db: Session, user_id: int, kind: str, key: str, operation_id: str, expected_revision: int,
) -> dict:
    signature = fingerprint("purge",kind,key,expected_revision)
    try:
        with api_write(db):
            receipt = db.get(AuditEvent,operation_id)
            if receipt is not None:
                if (receipt.user_id != user_id or receipt.request_hash != signature or receipt.event_type != "entity.purge"
                        or is_imported_event(db, operation_id)):
                    raise HTTPException(409, "操作 ID 已使用")
                return loads(receipt.result_json)
            row = owned_entity(db,user_id,kind,key)
            if row.revision != expected_revision:
                raise HTTPException(409, "资源版本已改变")
            now = rules.utc_now()
            info = _info(db,kind,row,now)
            if not info["can_purge"]:
                raise HTTPException(409, {"message":"资源当前不可回收","blockers":info["blockers"],
                                          "references":info["references"]})
            result = {"operation_id":operation_id, "kind":kind, "id":key, "purged":True}
            occurrence = db.get(TaskOccurrence,key) if isinstance(row,Task) else None
            if occurrence is not None:
                result["occurrence"] = {"template_id":occurrence.template_id,"task_id":key,
                                        "template_revision":occurrence.template_revision,
                                        **loads(occurrence.rule_snapshot)}
            record_event(db,user_id,"entity.purge",ENTITY_TABLES[row.__tablename__],key,rules.business_day(now),
                         now,snapshot_entity(row),{"purged":True},result,operation_id=operation_id,request_hash=signature)
            if occurrence is not None:
                db.delete(occurrence)
                db.flush()
            db.delete(row)
            db.flush()
            return result
    except IntegrityError:
        raise HTTPException(409, "数据库仍存在引用或保留期限制") from None
