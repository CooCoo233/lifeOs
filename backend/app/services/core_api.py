"""Goal, milestone, long-term plan and phase commands on SQLite v14."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from json import dumps, loads

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.history_v14 import ENTITY_TABLES
from app.db.portability_v16 import is_imported_event
from app.db.task_entities_v11 import EPOCH, epoch_microseconds
from app.models import AuditEvent, Category, Goal, GoalPlan, Milestone, PlanPhase, PlanTask, ProjectPlan, Task
from app.schemas.core_api import MAX_PHASE_POSITION, CoreAction, MilestoneAction
from app.schemas.task_v2 import TaskLifeAction
from app.core import business_time
from app.services.audit import fingerprint, record_event, snapshot_entity
from app.services.confirmation_evidence import (
    Basis, GoalBasis, MilestoneInput, PhaseBasis, PhaseInput, PlanInput, TaskBasis, TaskInput,
    decision_role, evidence_digest,
)
from app.services.entities import owned_entity
from app.services.transactions import api_write


MODELS = {"goals":Goal,"milestones":Milestone,"plans":ProjectPlan,"phases":PlanPhase}
_PARENTS = {"milestones":("goals","goal_id"),"phases":("plans","plan_id")}


def active(db: Session, owner: int, kind: str, key: str):
    return owned_entity(db, owner, kind, key, include_deleted=False)


def revision(row, expected: int) -> None:
    if row.revision != expected:
        raise HTTPException(409,"资源版本已改变")


def category(db: Session, owner: int, key: str | None, previous: str | None = None) -> None:
    if key is not None and key != previous and db.scalar(select(Category.id).where(
        Category.id==key,Category.user_id==owner,Category.deleted_at.is_(None),Category.archived_at.is_(None),
    )) is None:
        raise HTTPException(404,"分类不存在")


def _milestones(owner: int, goals: list[str]):
    return select(Milestone.goal_id, Milestone.id, Milestone.completed_at).where(
        Milestone.user_id == owner, Milestone.goal_id.in_(goals), Milestone.deleted_at.is_(None),
    ).order_by(Milestone.id)


def _plans(owner: int, goals: list[str]):
    return select(GoalPlan.goal_id, ProjectPlan).join(
        ProjectPlan, (GoalPlan.plan_id == ProjectPlan.id) & (GoalPlan.user_id == ProjectPlan.user_id),
    ).where(
        GoalPlan.user_id == owner, GoalPlan.goal_id.in_(goals), ProjectPlan.deleted_at.is_(None),
        ProjectPlan.life != "archived",
    ).order_by(ProjectPlan.id)


def _phases(owner: int, plans: list[str]):
    return select(PlanPhase).where(
        PlanPhase.user_id == owner, PlanPhase.plan_id.in_(plans), PlanPhase.deleted_at.is_(None),
        PlanPhase.life != "archived",
    ).order_by(PlanPhase.id)


def _tasks(owner: int, plans: list[str], phases: list[str]):
    return select(PlanTask.plan_id, PlanTask.phase_id, Task.id, Task.life, Task.outcome, Task.current_completion_id).join(
        Task, (PlanTask.task_id == Task.id) & (PlanTask.user_id == Task.user_id),
    ).where(
        PlanTask.user_id == owner, or_(PlanTask.plan_id.in_(plans), PlanTask.phase_id.in_(phases)),
        Task.deleted_at.is_(None), Task.life != "archived",
    ).order_by(Task.id)


@dataclass
class _EvidencePage:
    milestones: dict = field(default_factory=lambda: defaultdict(list))
    plans: dict = field(default_factory=lambda: defaultdict(list))
    phases: dict = field(default_factory=lambda: defaultdict(list))
    tasks: dict = field(default_factory=lambda: defaultdict(list))


def _load_evidence(db: Session, owner: int, rows: list) -> _EvidencePage:
    page = _EvidencePage()
    goals = [row.id for row in rows if isinstance(row, Goal)]
    plans = {row.id for row in rows if isinstance(row, ProjectPlan)}
    phases = {row.id for row in rows if isinstance(row, PlanPhase)}
    if goals:
        for goal, milestone, completed_at in db.execute(_milestones(owner, goals)):
            page.milestones[goal].append((milestone, completed_at))
        for goal, plan in db.execute(_plans(owner, goals)):
            page.plans[goal].append(plan)
            plans.add(plan.id)
    if plans:
        for phase in db.scalars(_phases(owner, sorted(plans))):
            page.phases[phase.plan_id].append(phase)
            phases.add(phase.id)
    fallback = plans - page.phases.keys()
    if fallback or phases:
        for plan, phase, *task in db.execute(_tasks(owner, sorted(fallback), sorted(phases))):
            if plan in fallback:
                page.tasks[ProjectPlan, plan].append(tuple(task))
            if phase in phases:
                page.tasks[PlanPhase, phase].append(tuple(task))
    return page


def _tasks_complete(tasks: list[tuple]) -> bool:
    return bool(tasks) and all(life!="on_hold" and outcome=="completed" for _,life,outcome,_ in tasks)


def _evidence(page: _EvidencePage, row, today: str, computed: dict) -> tuple[bool, Basis]:
    def child(child_row, model):
        eligible, basis = evidence(child_row)
        return model(subject_key=child_row.id, life=child_row.life, confirmation=child_row.confirmation,
                     completed_at=str(child_row.completed_at) if child_row.completed_at is not None else None,
                     eligible=eligible, basis=basis)

    def evidence(item):
        key = (type(item), item.id)
        if key not in computed:
            computed[key] = _evidence(page, item, today, computed)
        return computed[key]

    if isinstance(row, Goal):
        milestones = page.milestones[row.id]
        plans = [child(plan, PlanInput) for plan in page.plans[row.id]]
        complete = ((bool(milestones) and all(at is not None for _,at in milestones)) or
                    (bool(plans) and all(plan.life != "on_hold" and (plan.confirmation == "completed" or plan.eligible)
                                         for plan in plans)))
        return complete, GoalBasis(plans=plans, milestones=[
            MilestoneInput(milestone_id=key, completed_at=str(tick) if tick is not None else None)
            for key, tick in milestones
        ])
    if isinstance(row, ProjectPlan) and page.phases[row.id]:
        phases = [child(phase, PhaseInput) for phase in page.phases[row.id]]
        # A pending proposal does not survive the loss of its underlying evidence.
        return all(phase.life != "on_hold" and (phase.confirmation == "completed" or phase.eligible)
                   for phase in phases), PhaseBasis(phases=phases)
    tasks = page.tasks[type(row), row.id]
    reached = row.end_date is not None and row.end_date <= today
    return reached or _tasks_complete(tasks), TaskBasis(end_date=row.end_date, reached=reached, tasks=[
        TaskInput(task_id=key, life=life, outcome=outcome, event_ref=event)
        for key, life, outcome, event in tasks
    ])


def _decision_events(owner: int, kind: str, keys: list[str]):
    return (
        AuditEvent.user_id == owner, AuditEvent.subject_kind == kind, AuditEvent.subject_key.in_(keys),
        func.json_extract(AuditEvent.after_json, "$.action").in_(("evaluate", "decline")),
    )


_DECISION_ORDER = (AuditEvent.recorded_at.desc(), func.json_extract(AuditEvent.after_json, "$.revision").desc())


def _declined(latest: str | None, evidence: str) -> bool:
    payload = loads(latest) if latest else {}
    return payload.get("action") == "decline" and payload.get("evidence") == evidence


def _eligible(db: Session, row, today: str) -> tuple[bool, Basis]:
    condition, basis = _evidence(_load_evidence(db, row.user_id, [row]), row, today, {})
    if not condition or row.confirmation == "completed":
        return False, basis
    latest = db.scalar(select(AuditEvent.after_json).where(
        *_decision_events(row.user_id, ENTITY_TABLES[row.__tablename__], [row.id]),
    ).order_by(*_DECISION_ORDER).limit(1))
    return not _declined(latest, evidence_digest(basis)), basis


def _page_eligibility(db: Session, owner: int, rows: list, today: date) -> dict[str, bool]:
    page = _load_evidence(db, owner, rows)
    computed = {}
    qualifying = {}
    for row in rows:
        if row.confirmation != "completed":
            condition, basis = _evidence(page, row, today.isoformat(), computed)
            if condition:
                qualifying[row.id] = evidence_digest(basis)
    if not qualifying:
        return {}
    decisions = select(AuditEvent.subject_key, AuditEvent.after_json, func.row_number().over(
        partition_by=AuditEvent.subject_key, order_by=_DECISION_ORDER,
    ).label("rank")).where(*_decision_events(
        owner, ENTITY_TABLES[rows[0].__tablename__], list(qualifying),
    )).subquery()
    latest = dict(db.execute(select(decisions.c.subject_key, decisions.c.after_json).where(decisions.c.rank == 1)).all())
    return {key: not _declined(latest.get(key), digest) for key, digest in qualifying.items()}


def _actions(row, eligible: bool) -> list[str]:
    if isinstance(row,Milestone):
        return ["reopen" if row.completed_at is not None else "confirm"]
    if row.life in {"on_hold","archived"}:
        return ["resume","archive"] if row.life=="on_hold" else ["resume"]
    actions = ["pause","archive"]
    if row.life=="not_started":
        actions.append("start")
    if row.confirmation!="completed":
        actions.append("confirm")
    if row.confirmation=="pending":
        actions.extend(("decline","snooze"))
    elif eligible:
        actions.append("evaluate")
    return actions


def _threshold_values(row) -> dict:
    """v18 threshold pass-through; sources are stored as JSON array text."""
    sources = None
    if row.threshold_sources:
        try:
            parsed = loads(row.threshold_sources)
        except ValueError:
            parsed = None
        sources = parsed if isinstance(parsed, list) else None
    return {
        "threshold_kind": row.threshold_kind, "threshold_value": row.threshold_value,
        "threshold_unit": row.threshold_unit, "threshold_sources": sources,
        "threshold_since": row.threshold_since,
        "include_history": bool(row.include_history), "manual_done": bool(row.manual_done),
    }


def _prepare_threshold(values: dict, row=None) -> None:
    """Serialise sources and reject a kind without a positive target value."""
    if "threshold_sources" in values and values["threshold_sources"] is not None:
        values["threshold_sources"] = dumps(values["threshold_sources"], ensure_ascii=False)
    for field in ("include_history", "manual_done"):
        if field in values and values[field] is not None:
            values[field] = int(values[field])
    kind = values.get("threshold_kind", getattr(row, "threshold_kind", None))
    value = values.get("threshold_value", getattr(row, "threshold_value", None))
    if kind is not None and value is None:
        raise HTTPException(422, "累计阈值必须带目标数值")


def resource(db: Session, row, today: date | None = None, *, eligible: bool | None = None,
             parent_plan: ProjectPlan | None = None) -> dict:
    today = (today or business_time.business_day()).isoformat()
    values = snapshot_entity(row)
    del values["deleted_at"]
    values["completed_at"] = (EPOCH+timedelta(microseconds=row.completed_at)
                              if row.completed_at is not None else None)
    if isinstance(row,Milestone):
        return {**values,**_threshold_values(row),"completed":row.completed_at is not None,
                "available_actions":_actions(row,False)}
    if eligible is None:
        eligible, _ = _eligible(db, row, today)
    active_life = row.life not in {"on_hold","archived"}
    due = active_life and row.confirmation=="pending" and (row.remind_on is None or row.remind_on<=today) and eligible
    if isinstance(row,Goal):
        values["needs_review"] = (row.target_date is not None and row.target_date<=today and
                                  row.confirmation!="completed" and row.life!="archived")
    if isinstance(row,PlanPhase):
        parent = parent_plan if parent_plan is not None else db.get(ProjectPlan,row.plan_id)
        due = due and parent.deleted_at is None and parent.confirmation!="completed" and parent.life not in {"on_hold","archived"}
    if isinstance(row,PlanPhase):
        values.update(_threshold_values(row))
    return {**values,"confirmation_eligible":eligible and active_life,"reminder_due":due,
            "available_actions":_actions(row,eligible)}


def list_resources(db: Session, owner: int, kind: str, *, limit: int, offset: int,
                   life: str | None = None, confirmation: str | None = None, parent: str | None = None) -> list[dict]:
    model = MODELS[kind]
    conditions = [model.user_id==owner,model.deleted_at.is_(None)]
    parent_row = None
    if kind in _PARENTS:
        collection,column = _PARENTS[kind]
        parent_row = active(db,owner,collection,parent)
        conditions.append(getattr(model,column)==parent)
    if life is not None:
        conditions.append(model.life==life)
    elif kind!="milestones":
        conditions.append(model.life!="archived")
    if confirmation is not None:
        conditions.append(model.confirmation==confirmation)
    order = (model.position,model.id) if kind=="phases" else (model.id,)
    rows = db.scalars(select(model).where(*conditions).order_by(*order).limit(limit).offset(offset)).all()
    today = business_time.business_day()
    if not rows or kind == "milestones":
        return [resource(db, row, today) for row in rows]
    eligibility = _page_eligibility(db, owner, rows, today)
    return [resource(db, row, today, eligible=eligibility.get(row.id, False),
                     parent_plan=parent_row if kind == "phases" else None) for row in rows]


def _dates(row_kind: str, values: dict, row=None) -> None:
    end_field = {"goals":"target_date","plans":"end_date","phases":"end_date"}.get(row_kind)
    if end_field:
        start = values.get("start_date",getattr(row,"start_date",None))
        end = values.get(end_field,getattr(row,end_field,None))
        if end is not None and start is not None and end < start:
            raise HTTPException(422,"结束日期不能早于开始日期")


def build_create(db: Session, owner: int, kind: str, data, parent: str | None = None) -> dict:
    values = data.model_dump(mode="json")
    with_phase = values.pop("enable_phases",False)
    if kind=="goals" and values["start_date"] is None:
        values["start_date"] = business_time.business_day().isoformat()
    _dates(kind,values)
    category(db,owner,values.get("category_id"))
    if kind in _PARENTS:
        collection,column = _PARENTS[kind]
        parent_row = active(db, owner, collection, parent)
        if parent_row.life == "archived":
            raise HTTPException(409, "请先恢复已归档的父资源")
        values[column] = parent
    if kind == "phases" and "position" not in data.model_fields_set:
        last = db.scalar(select(func.max(PlanPhase.position)).where(
            PlanPhase.user_id == owner, PlanPhase.plan_id == parent, PlanPhase.deleted_at.is_(None),
        ))
        if last == MAX_PHASE_POSITION:
            raise HTTPException(409, "阶段排序位置已达上限")
        values["position"] = 0 if last is None else last + 1
    if kind in ("milestones", "phases"):
        _prepare_threshold(values)
    row = MODELS[kind](user_id=owner,**values)
    db.add(row)
    db.flush()
    phase = None
    if with_phase:
        phase = PlanPhase(user_id=owner,plan_id=row.id,name="默认阶段",start_date=row.start_date,
                          end_date=row.end_date,position=0)
        db.add(phase)
        db.flush()
    result = resource(db,row)
    if phase is not None:
        result["default_phase_id"] = phase.id
    return result


def edit(db: Session, owner: int, kind: str, key: str, data) -> dict:
    with api_write(db):
        row = active(db,owner,kind,key)
        revision(row,data.expected_revision)
        values = data.model_dump(mode="json",exclude_unset=True,exclude={"expected_revision"})
        if kind in ("milestones", "phases"):
            _prepare_threshold(values, row)
        _dates(kind,values,row)
        category(db,owner,values.get("category_id"),getattr(row,"category_id",None))
        if any(getattr(row,field)!=value for field,value in values.items()):
            for field,value in values.items():
                setattr(row,field,value)
            row.revision += 1
            db.flush()
        return resource(db,row)


def task_life_changes(row: Task) -> dict[str,str]:
    if row.life=="archived":
        return {"resume":"in_progress"}
    if row.life=="on_hold":
        return {"resume":"in_progress","archive":"archived"}
    changes = {"archive":"archived","hold":"on_hold"}
    if row.life=="not_started" and row.outcome in {"open","pending"}:
        changes["start"] = "in_progress"
    return changes


def _changes(db: Session, row, data: CoreAction | MilestoneAction | TaskLifeAction,
             today: date, tick: int) -> tuple[dict, Basis | None]:
    action = data.action
    if isinstance(row,Task):
        life = task_life_changes(row).get(action)
        if life is None:
            raise HTTPException(409,"任务状态不允许此操作")
        return {"life":life},None
    if isinstance(row,Milestone):
        if action not in _actions(row,False):
            raise HTTPException(409,"里程碑状态不允许此操作")
        return {"completed_at":tick if action=="confirm" else None},None
    eligible,basis = _eligible(db,row,today.isoformat())
    if action not in _actions(row,eligible):
        raise HTTPException(409,"当前状态不允许此操作")
    if action in {"start","pause","archive","resume"}:
        changes = {"life":{"start":"in_progress","pause":"on_hold","archive":"archived","resume":"in_progress"}[action]}
        if action=="resume" and eligible and row.confirmation=="active":
            changes["confirmation"] = "pending"
        return changes,basis if changes.get("confirmation") == "pending" else None
    if action=="confirm":
        return {"confirmation":"completed","completed_at":tick,"remind_on":None,
                **({"completed_on":today.isoformat()} if isinstance(row,Goal) else {})},None
    if action=="decline":
        return {"confirmation":"active","life":"in_progress","remind_on":None},None
    if action=="evaluate":
        return {"confirmation":"pending"},basis
    reminder = data.remind_on or (today+timedelta(days=7))
    if reminder<=today:
        raise HTTPException(422,"提醒日期须晚于今天")
    return {"remind_on":reminder.isoformat()},None


def _pending_proposal(db: Session, owner: int, subject: str, key: str) -> tuple[str | None, str | None]:
    action = func.json_extract(AuditEvent.after_json, "$.action")
    transition = (func.json_extract(AuditEvent.before_json, "$.confirmation") == "active") & (
        func.json_extract(AuditEvent.after_json, "$.confirmation") == "pending"
    )
    latest = db.execute(select(AuditEvent.id, AuditEvent.after_json).where(
        AuditEvent.user_id == owner, AuditEvent.subject_kind == subject, AuditEvent.subject_key == key,
        or_(action.in_(("evaluate", "decline", "confirm")), (action == "resume") & transition),
    ).order_by(func.json_extract(AuditEvent.after_json, "$.revision").desc()).limit(1)).first()
    if latest is None:
        return None, None
    after = loads(latest.after_json)
    if after.get("action") in ("evaluate", "resume"):
        return latest.id, after.get("evidence")
    return None, None


def command(db: Session, owner: int, kind: str, key: str, data: CoreAction | MilestoneAction | TaskLifeAction) -> dict:
    operation = str(data.operation_id)
    signature = fingerprint(kind,key,data.model_dump(mode="json"))
    with api_write(db):
        prior = db.get(AuditEvent,operation)
        if prior is not None:
            if prior.user_id!=owner or prior.request_hash!=signature or is_imported_event(db, operation):
                raise HTTPException(409,"操作 ID 已使用")
            return loads(prior.result_json)
        row = active(db,owner,kind,key)
        revision(row,data.expected_revision)
        now = business_time.utc_now()
        today = business_time.business_day(now)
        changes,basis = _changes(db,row,data,today,epoch_microseconds(now))
        before = snapshot_entity(row)
        subject = ENTITY_TABLES[row.__tablename__]
        after = {**before,**changes,"revision":row.revision+1,"action":data.action,"evidence":None}
        if basis is not None:
            after["decision_basis"] = basis.model_dump(mode="json")
            after["evidence"] = evidence_digest(basis)
        elif decision_role(subject, before, after) == "decision":
            proposal, evidence = _pending_proposal(db, owner, subject, key)
            if proposal is None or evidence is None:
                raise HTTPException(409, "原完成提议依据缺失")
            after["proposal_event_id"] = proposal
            after["evidence"] = evidence
        result = {"event_id":operation,"id":key,"revision":after["revision"],"action":data.action,
                  "business_date":today.isoformat()}
        if isinstance(row,Task):
            result = {"event_id":operation,"task_revision":after["revision"],"business_date":today.isoformat()}
        record_event(db,owner,"entity.update",subject,key,today,now,before,after,result,
                     operation_id=operation,request_hash=signature,
                     actor_kind="system" if data.action=="evaluate" else "user")
        for field,value in changes.items():
            setattr(row,field,value)
        row.revision += 1
        if isinstance(row,Task):
            row.updated_at = now
        return result
