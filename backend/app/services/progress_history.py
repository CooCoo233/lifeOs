"""Independent frozen Goal and long-term Plan progress."""

from datetime import date,timedelta
from json import dumps, loads
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.task_entities_v11 import EPOCH, epoch_microseconds
from app.models import (
    Goal, GoalHabit, GoalPlan, GoalProgressSnapshot, GoalTask, Habit, Milestone, MilestonePlan, PlanHabit,
    PlanPhase, PlanProgressSnapshot, PlanTask, ProjectPlan, Task,
)
from app.core import business_time
from app.services.habit_stats import completion


ProgressKind = Literal["goal","plan"]
_FORMULA = 1


def task_paths(db: Session, user_id: int, task_ids: list[str]) -> dict[str,list[dict]]:
    if not task_ids:
        return {}
    paths: dict[str,list[dict]] = {}
    links = db.execute(select(PlanTask, ProjectPlan, PlanPhase)
                       .join(ProjectPlan,and_(PlanTask.plan_id==ProjectPlan.id,PlanTask.user_id==ProjectPlan.user_id))
                       .outerjoin(PlanPhase,and_(PlanTask.phase_id==PlanPhase.id,PlanTask.plan_id==PlanPhase.plan_id,
                                                 PlanTask.user_id==PlanPhase.user_id))
                       .where(PlanTask.user_id==user_id,PlanTask.task_id.in_(task_ids))
                       .order_by(PlanTask.task_id,PlanTask.plan_id))
    for edge,plan,phase in links:
        paths.setdefault(edge.task_id,[]).append({
            "plan_id":plan.id,"plan_name":plan.name,"plan_life":plan.life,"plan_deleted":plan.deleted_at is not None,
            "phase_id":edge.phase_id,"phase_name":phase.name if phase else None,
            "phase_deleted":phase.deleted_at is not None if phase else False,
        })
    return paths


def _task_contribution(task: Task, paths: list[dict]) -> dict:
    reason = ("soft_deleted" if task.deleted_at is not None else "archived" if task.life=="archived"
              else "skipped" if task.outcome=="skipped" and task.life!="on_hold" else None)
    return {"type":"task","id":task.id,"name":task.title,"life":task.life,"outcome":task.outcome,
            "scheduled_date":task.scheduled_date,"due":task.due.isoformat() if task.due else None,
            "completed_at":task.completed_at,"completion_time_known":bool(task.completion_time_known),
            "done":int(reason is None and task.life!="on_hold" and task.outcome=="completed"),
            "total":int(reason is None),"paths":paths,"reason":reason}


def _plan_tasks(db: Session,user_id: int,ids: list[str]) -> list[tuple[str,Task]]:
    if not ids:
        return []
    return list(db.execute(select(PlanTask.plan_id,Task)
                           .join(Task,and_(PlanTask.task_id==Task.id,PlanTask.user_id==Task.user_id))
                           .where(PlanTask.user_id==user_id,PlanTask.plan_id.in_(ids))
                           .order_by(PlanTask.plan_id,Task.id)))


def _habit_names(db: Session,user_id: int, ids: set[str]) -> list[dict]:
    if not ids:
        return []
    return [{"id":row.id,"name":row.name,"reason":"reference_only"} for row in db.scalars(
        select(Habit).where(Habit.user_id==user_id,Habit.id.in_(ids),Habit.deleted_at.is_(None)).order_by(Habit.id)
    )]


def _habits(db: Session,user_id: int,plans: list[str]) -> set[str]:
    return set(db.scalars(select(PlanHabit.habit_id).where(PlanHabit.user_id==user_id,PlanHabit.plan_id.in_(plans)))) if plans else set()


def progress(db: Session,user_id: int,kind: ProgressKind,key: str) -> dict:
    model = Goal if kind=="goal" else ProjectPlan
    subject = db.scalar(select(model).where(model.id==key,model.user_id==user_id))
    if subject is None or subject.deleted_at is not None:
        raise HTTPException(404,"进度对象不存在")
    if kind=="plan":
        plans = [subject]
    else:
        plans = list(db.scalars(select(ProjectPlan)
                                .join(GoalPlan,and_(GoalPlan.plan_id==ProjectPlan.id,GoalPlan.user_id==ProjectPlan.user_id))
                                .where(GoalPlan.user_id==user_id,GoalPlan.goal_id==key).order_by(ProjectPlan.id)))
    plan_ids = [plan.id for plan in plans]
    edges = _plan_tasks(db,user_id,plan_ids)
    seen_edges = {plan_id for plan_id,_ in edges}
    direct = {}
    if kind=="goal":
        direct = {task.id:task for task in db.scalars(select(Task)
                  .join(GoalTask,and_(GoalTask.task_id==Task.id,GoalTask.user_id==Task.user_id))
                  .where(GoalTask.user_id==user_id,GoalTask.goal_id==key))}
    all_tasks = {task.id:task for _,task in edges} | direct
    paths = task_paths(db,user_id,list(all_tasks))
    included = {plan.id for plan in plans if kind=="plan" or (plan.life!="archived" and plan.deleted_at is None)}
    units = []
    for task_id,task in sorted(all_tasks.items()):
        relevant = [dict(path,eligible=path["plan_id"] in included) for path in paths.get(task_id,[])
                    if path["plan_id"] in plan_ids]
        if task_id in direct:
            relevant.insert(0,{"goal_id":key,"goal_name":subject.name,"eligible":True})
        item = _task_contribution(task,relevant)
        if not any(path["eligible"] for path in relevant):
            item.update(done=0,total=0,reason="no_active_path")
        units.append(item)
    habits = _habits(db,user_id,sorted(included))
    if kind=="goal":
        habits.update(db.scalars(select(GoalHabit.habit_id).where(GoalHabit.user_id==user_id,GoalHabit.goal_id==key)))
        milestones = list(db.scalars(select(Milestone).where(
            Milestone.user_id==user_id,Milestone.goal_id==key,Milestone.deleted_at.is_(None),
        ).order_by(Milestone.id)))
        links = db.execute(select(MilestonePlan.milestone_id,ProjectPlan.id,ProjectPlan.name).join(
            ProjectPlan,and_(MilestonePlan.plan_id==ProjectPlan.id,MilestonePlan.user_id==ProjectPlan.user_id),
        ).where(MilestonePlan.user_id==user_id,MilestonePlan.milestone_id.in_([m.id for m in milestones]))).all()
        for milestone in milestones:
            related = [{"plan_id":plan_id,"plan_name":name} for mid,plan_id,name in links if mid==milestone.id]
            units.append({"type":"milestone","id":milestone.id,"name":milestone.name,
                          "completed_at":milestone.completed_at,"done":int(not related and milestone.completed_at is not None),
                          "total":int(not related),"paths":related,"reason":"checkpoint" if related else None})
        for plan in plans:
            if plan.id in included and plan.id not in seen_edges and plan.confirmation=="completed":
                units.append({"type":"taskless_plan","id":plan.id,"name":plan.name,"done":1,"total":1,
                              "paths":[],"reason":None})
    done,total = sum(item["done"] for item in units),sum(item["total"] for item in units)
    return {"kind":kind,"id":subject.id,"name":subject.name,"life":subject.life,"confirmation":subject.confirmation,
            "formula_version":_FORMULA,"timezone":"Asia/Shanghai","completion":completion(done,total).model_dump(),
            "contributions":units,"plan_context":[{"id":p.id,"name":p.name,"life":p.life,"confirmation":p.confirmation,
                                                   "has_task_edges":p.id in seen_edges} for p in plans],
            "habits":_habit_names(db,user_id,habits)}


def _model(kind: ProgressKind):
    return (GoalProgressSnapshot,GoalProgressSnapshot.goal_key) if kind=="goal" else (
        PlanProgressSnapshot,PlanProgressSnapshot.plan_key)


def _resource(row) -> dict:
    if row.schema_version != 1:
        raise HTTPException(406,"不支持此进度快照版本")
    return {"snapshot_id":row.id,"as_of_date":row.as_of_date,
            "captured_at":EPOCH+timedelta(microseconds=row.captured_at),"schema_version":row.schema_version,
            **loads(row.payload)}


def build_capture(db: Session,user_id: int,kind: ProgressKind,key: str) -> dict:
    now = business_time.utc_now()
    day = business_time.business_day(now).isoformat()
    model,column = _model(kind)
    raw = progress(db,user_id,kind,key)
    row = db.scalar(insert(model).values(
        user_id=user_id,as_of_date=day,captured_at=epoch_microseconds(now),schema_version=1,
        formula_version=_FORMULA,payload=dumps(raw,ensure_ascii=False),**{column.key:key},
    ).on_conflict_do_nothing(index_elements=[model.user_id,column,model.as_of_date]).returning(model))
    if row is None:
        raise HTTPException(409,"今日已保存进度快照")
    return _resource(row)


def read_progress(
    db: Session,user_id: int,kind: ProgressKind,key: str,period: Literal["day","week","month"],
    start: date | None = None,end: date | None = None,
) -> list[dict]:
    model,column = _model(kind)
    filters = [model.user_id==user_id,column==key]
    if start and end and start>end:
        raise HTTPException(422,"开始日期不能晚于结束日期")
    if start:
        filters.append(model.as_of_date>=start.isoformat())
    if end:
        filters.append(model.as_of_date<=end.isoformat())
    groups = {}
    for row in db.scalars(select(model).where(*filters).order_by(model.as_of_date,model.captured_at)):
        day = date.fromisoformat(row.as_of_date)
        bucket = day.isocalendar()[:2] if period=="week" else (day.year,day.month) if period=="month" else day
        groups[bucket] = _resource(row)
    return list(groups.values())
