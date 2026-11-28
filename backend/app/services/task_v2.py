"""Versioned Task CRUD and day projection over the same execution objects."""

from datetime import date, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, case, or_, select
from sqlalchemy.orm import Session

from app.db.task_entities_v11 import EPOCH
from app.models import DailyPlanArrangement, Plan, Task
from app.schemas.plan import PlanResponse
from app.schemas.task_v2 import TaskCreateV2, TaskEditV2, TaskResourceV2
from app.core import business_time
from app.services import core_api as core
from app.services import habit_rules
from app.services.habit_linkage import complete_task_in_transaction, link_new_task_habits
from app.services.recurring_tasks import mark_instance_override
from app.services.transactions import api_write


VISIBLE_STATUS = case(
    (Task.life.in_(("archived","on_hold")),Task.life),
    (Task.outcome.in_(("completed","skipped")),Task.outcome),
    else_=Task.life,
)


def visible_status(task: Task) -> str:
    return (task.outcome if task.life not in {"archived","on_hold"} and task.outcome in {"completed","skipped"}
            else task.life)


def resource(task: Task) -> TaskResourceV2:
    actions = list(core.task_life_changes(task))
    if task.life!="archived":
        actions.extend({"open":["complete","skip"],"pending":["complete","skip"],"completed":["reopen"],
                        "skipped":["restore-skip"]}[task.outcome])
    return TaskResourceV2(id=task.id,title=task.title,status=visible_status(task),priority=task.priority,note=task.note,
                          description=task.description,due=task.due,scheduled_date=task.scheduled_date,
                          category_id=task.category_id,life=task.life,outcome=task.outcome,revision=task.revision,
                          created_at=task.created_at,updated_at=task.updated_at,
                          completed_at=EPOCH+timedelta(microseconds=task.completed_at) if task.completed_at is not None else None,
                          completion_time_known=bool(task.completion_time_known),pending_confirmation=task.outcome=="pending",
                          available_actions=actions)


def list_tasks(db: Session,owner: int,*,status: str | None,due: date | None,scheduled_date: date | None,
               limit: int,offset: int) -> list[TaskResourceV2]:
    filters = [Task.user_id==owner,Task.deleted_at.is_(None)]
    if status is not None:
        filters.append(VISIBLE_STATUS==status)
    else:
        filters.append(Task.life!="archived")
    if due is not None:
        filters.append(Task.due==due)
    if scheduled_date is not None:
        filters.append(Task.scheduled_date==scheduled_date.isoformat())
    return [resource(row) for row in db.scalars(select(Task).where(*filters).order_by(Task.created_at,Task.id)
                                                .limit(limit).offset(offset))]


def build_create(db: Session,owner: int,data: TaskCreateV2) -> TaskResourceV2:
    core.category(db,owner,data.category_id)
    values = data.model_dump(exclude={"habit_ids", "completion"})
    values["scheduled_date"] = data.scheduled_date.isoformat() if data.scheduled_date else None
    now = business_time.utc_now()
    completion = data.completion
    if completion is not None and completion.business_date != business_time.business_day(now):
        raise HTTPException(409, "工作日期已变化，请重新确认完成和习惯打卡")
    row = Task(user_id=owner,created_at=now,updated_at=now,**values)
    db.add(row)
    db.flush()
    link_new_task_habits(db, row, data.habit_ids, now)
    if completion is not None:
        complete_task_in_transaction(db, row, str(uuid4()), row.revision,
                                     tuple(sorted(completion.selected_habit_ids)), now)
    return resource(row)


def creation_options(db: Session, owner: int) -> dict:
    day = business_time.business_day()
    habits = []
    for habit, versions in habit_rules.owner_timelines(db, owner, through=day):
        rule = habit_rules.rule_on(versions, day)
        habits.append({"habit_id": habit.id, "name": rule.name if rule else habit.name,
                       "eligible": rule is not None and rule.status == "active"})
    return {"business_date": day.isoformat(), "habits": habits}


def edit(db: Session,owner: int,key: str,data: TaskEditV2) -> TaskResourceV2:
    with api_write(db):
        row = core.active(db,owner,"tasks",key)
        core.revision(row,data.expected_revision)
        values = data.model_dump(exclude_unset=True,exclude={"expected_revision"})
        core.category(db,owner,values.get("category_id"),row.category_id)
        if values.get("scheduled_date") is not None:
            values["scheduled_date"] = data.scheduled_date.isoformat()
        if any(getattr(row,field)!=value for field,value in values.items()):
            for field,value in values.items():
                setattr(row,field,value)
            row.revision += 1
            row.updated_at = business_time.utc_now()
            mark_instance_override(db,row)
            db.flush()
        return resource(row)


def daily_plan(db: Session,owner: int,day: date,*,view: str) -> dict:
    day_key = day.isoformat()
    arrangement = DailyPlanArrangement
    query = (select(Task,arrangement).outerjoin(arrangement,and_(
        arrangement.task_id==Task.id,arrangement.user_id==Task.user_id,
        arrangement.deleted_at.is_(None),arrangement.arrangement_date==day_key,
    )).where(Task.user_id==owner,Task.deleted_at.is_(None),
             or_(Task.scheduled_date==day_key,arrangement.id.is_not(None)))
             .order_by(arrangement.time.is_(None),arrangement.time,Task.created_at,Task.id))
    if view=="pending":
        query = query.where(Task.outcome.in_(("open","pending")),Task.life!="archived")
    tasks = []
    for task,edge in db.execute(query):
        sources = (["scheduled"] if task.scheduled_date==day_key else []) + (["arrangement"] if edge else [])
        tasks.append({"task":resource(task),"sources":sources,"arrangement_id":edge.id if edge else None,
                      "time":edge.time if edge else None,
                      "pending":task.outcome in {"open","pending"} and task.life!="archived"})
    plans = db.scalars(select(Plan).where(Plan.user_id==owner,Plan.deleted_at.is_(None),Plan.plan_date==day)
                       .order_by(Plan.time.is_(None),Plan.time,Plan.id))
    return {"date":day,"tasks":tasks,"legacy_plans":[PlanResponse.model_validate(plan) for plan in plans]}
