"""Current relationships and arrangements whose changes are observed by v14."""

from fastapi import HTTPException
from sqlalchemy import literal, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DailyPlanArrangement, GoalHabit, GoalPlan, GoalTask, HabitRuleVersion, MilestonePlan, PlanTask
from app.schemas.history_v14 import ArrangementCreate, ArrangementEdit
from app.core import business_time
from app.services.entities import MODELS, owned_entity
from app.services.task_v2 import VISIBLE_STATUS
from app.services.transactions import api_write


_RELATIONS = {
    ("plans","tasks"): (PlanTask,"plan_id","task_id"),
    ("goals","plans"): (GoalPlan,"goal_id","plan_id"),
    ("goals","tasks"): (GoalTask,"goal_id","task_id"),
    ("goals","habits"): (GoalHabit,"goal_id","habit_id"),
    ("milestones","plans"): (MilestonePlan,"milestone_id","plan_id"),
}
_UNSET = object()


def list_edges(db: Session,user_id: int,kind: str,left: str,target: str) -> list[dict]:
    spec = _RELATIONS.get((kind,target))
    if spec is None:
        raise HTTPException(404,"关联类型不存在")
    model,parent_id,child_id = spec
    owned_entity(db,user_id,kind,left)
    child_model = MODELS[target]
    child_key = getattr(model, child_id)
    phase_key = model.phase_id if model is PlanTask else literal(None)
    name = child_model.title if target == "tasks" else child_model.name
    status = VISIBLE_STATUS if target == "tasks" else child_model.life if target == "plans" else literal("draft")
    query = select(child_key, child_model.id, child_model.deleted_at, name, status, phase_key).outerjoin(
        child_model, (child_model.id == child_key) & (child_model.user_id == model.user_id),
    ).where(model.user_id == user_id, getattr(model, parent_id) == left).order_by(child_key)
    if target == "habits":
        rule_date = select(HabitRuleVersion.effective_from).where(
            HabitRuleVersion.habit_id == child_model.id, HabitRuleVersion.effective_from <= business_time.business_day(),
        ).order_by(HabitRuleVersion.effective_from.desc()).limit(1).correlate(child_model).scalar_subquery()
        query = query.add_columns(HabitRuleVersion.name, HabitRuleVersion.status).outerjoin(
            HabitRuleVersion, (HabitRuleVersion.habit_id == child_model.id)
            & (HabitRuleVersion.effective_from == rule_date),
        )
    result = []
    for key, found, deleted_at, label, state, phase, *rule in db.execute(query):
        if found is None:
            raise HTTPException(404, "资源不存在")
        if deleted_at is not None:
            state = "deleted"
        elif rule and rule[1] is not None:
            label, state = rule
        result.append({parent_id: left, child_id: key, "name": label, "status": state, "phase_id": phase})
    return result


def change_edge(db: Session,user_id: int,kind: str,left: str,target: str,right: str,*,linked: bool,
                phase_id: str | None = None,expected_phase_id: object = _UNSET) -> None:
    spec = _RELATIONS.get((kind,target))
    if spec is None:
        raise HTTPException(404,"关联类型不存在")
    model,parent_id,child_id = spec
    try:
        with api_write(db):
            first,second = owned_entity(db,user_id,kind,left),owned_entity(db,user_id,target,right)
            if linked and (first.deleted_at is not None or second.deleted_at is not None):
                raise HTTPException(404,"关联端点不存在")
            edge = db.get(model,(left,right))
            if not linked:
                if edge is not None:
                    db.delete(edge)
                return
            if model is PlanTask:
                if edge is not None and edge.phase_id==phase_id:
                    return
                if ((edge is not None and edge.phase_id!=expected_phase_id)
                        or (edge is None and expected_phase_id is not _UNSET)):
                    raise HTTPException(409,"阶段关联已改变")
                if phase_id is not None:
                    phase = owned_entity(db,user_id,"phases",phase_id)
                    if phase.deleted_at is not None:
                        raise HTTPException(404,"阶段不存在")
                    if phase.plan_id!=left:
                        raise HTTPException(422,"阶段不属于当前计划")
                if edge is not None:
                    edge.phase_id = phase_id
                    return
            if edge is None:
                values = {parent_id:left,child_id:right,"user_id":user_id}
                if model is PlanTask:
                    values["phase_id"] = phase_id
                db.add(model(**values))
    except IntegrityError:
        raise HTTPException(409,"关联与当前引用冲突") from None


def arrangement_resource(row: DailyPlanArrangement) -> dict:
    return {field:getattr(row,field) for field in ("id","task_id","arrangement_date","time","revision")}


def arrangements(db: Session,user_id: int,day: str) -> list[dict]:
    return [arrangement_resource(row) for row in db.scalars(select(DailyPlanArrangement).where(
        DailyPlanArrangement.user_id==user_id, DailyPlanArrangement.arrangement_date==day,
        DailyPlanArrangement.deleted_at.is_(None),
    ).order_by(DailyPlanArrangement.time.is_(None),DailyPlanArrangement.time,DailyPlanArrangement.id))]


def build_create_arrangement(db: Session,user_id: int,data: ArrangementCreate) -> dict:
    try:
        task = owned_entity(db,user_id,"tasks",data.task_id)
        if task.deleted_at is not None:
            raise HTTPException(404,"任务不存在")
        row = DailyPlanArrangement(user_id=user_id,**data.model_dump(mode="json"))
        db.add(row)
        db.flush()
        return arrangement_resource(row)
    except IntegrityError:
        raise HTTPException(409,"同日安排已存在或当前引用不可用") from None


def edit_arrangement(db: Session,user_id: int,key: str,data: ArrangementEdit) -> dict:
    try:
        with api_write(db):
            row = owned_entity(db,user_id,"arrangements",key)
            if row.deleted_at is not None:
                raise HTTPException(404,"安排不存在")
            if row.revision != data.expected_revision:
                raise HTTPException(409,"安排版本已改变")
            changes = data.model_dump(mode="json",exclude_unset=True,exclude={"expected_revision"})
            if any(getattr(row,field)!=value for field,value in changes.items()):
                for field,value in changes.items():
                    setattr(row,field,value)
                row.revision += 1
                db.flush()
            return arrangement_resource(row)
    except IntegrityError:
        raise HTTPException(409,"同日安排已存在或当前引用不可用") from None
