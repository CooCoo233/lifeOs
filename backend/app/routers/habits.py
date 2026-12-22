from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select

from app.dependencies import CurrentUser, Database, no_store
from app.models import Habit, HabitCheckin, HabitPlanLink
from app.routers.common import VALIDATION_ERROR_STATUS, require_date_order, validation_error_doc
from app.schemas.habit import (
    AuditedCheckin,
    EffectiveDate,
    HabitCheckinResponse,
    HabitCheckinUpdate,
    HabitCreate,
    HabitDate,
    HabitFields,
    HabitResponse,
    HabitRangeStats,
    RuleChange,
    RuleResponse,
    WeeklyHabitProgress,
)
from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_resource
from app.services import habit_rules as rules
from app.services.transactions import api_write
from app.services.habit_checkins import manual_checkin
from app.services.habit_stats import MAX_STATS_DAYS, daily_stats, weekly_progress

router = APIRouter(
    prefix="/habits", tags=["habits"], responses={VALIDATION_ERROR_STATUS: validation_error_doc()},
    dependencies=[Depends(no_store)],
)


@router.get("", response_model_exclude_none=True)
def list_habits(user: CurrentUser, db: Database, include_rules: bool = False,
                plan_id: str | None = None) -> list[HabitResponse]:
    """列出当前用户的习惯定义。"""
    selected = None
    if plan_id is not None:
        rules.owned_plan(db, user.id, plan_id)
        selected = set(db.scalars(select(HabitPlanLink.habit_id)
                                  .where(HabitPlanLink.user_id == user.id, HabitPlanLink.plan_id == plan_id)))
    day = rules.business_day()
    return [rules.habit_resource(habit, versions, day, detailed=include_rules)
            for habit, versions in rules.owner_timelines(db, user.id)
            if selected is None or habit.id in selected]


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=HabitResponse,
    response_model_exclude_none=True, responses=CREATE_RESPONSES,
)
def create_habit(data: HabitCreate, user: CurrentUser, db: Database, keys: CreateKey = None) -> HabitResponse | Response:
    """保存新的习惯，归属由当前登录用户决定。"""
    user_id = user.id
    # Optional keyed creates hash this body, including a trimmed empty note stored as null.
    payload = data.model_dump(mode="json", exclude_unset=True)
    payload["note"] = data.note or None

    def build() -> HabitResponse:
        return rules.create_habit(db, user_id, data)

    if keys is not None:
        return create_resource(db, user_id, "habits.create", keys, payload, build, exclude_none=True)
    with api_write(db):
        return build()


@router.get("/checkins")
def list_checkins(
    start_date: HabitDate,
    end_date: HabitDate,
    user: CurrentUser,
    db: Database,
    include_incomplete: bool = False,
) -> list[AuditedCheckin | HabitCheckinResponse]:
    """默认只返回完成记录；include_incomplete 时包含取消记录和 UTC 时间。"""
    require_date_order(start_date, end_date)
    query = (select(HabitCheckin)
        .join(Habit)
        .where(
            Habit.user_id == user.id,
            HabitCheckin.checkin_date.between(start_date, end_date),
        )
        .order_by(HabitCheckin.checkin_date, HabitCheckin.habit_id)
    )
    if not include_incomplete:
        query = query.where(HabitCheckin.completed.is_(True))
    resource = AuditedCheckin if include_incomplete else HabitCheckinResponse
    return [resource.model_validate(checkin) for checkin in db.scalars(query)]


def _stats_range(start: HabitDate, end: HabitDate) -> None:
    require_date_order(start, end)
    if (end - start).days >= MAX_STATS_DAYS:
        raise HTTPException(422, f"每次最多查询 {MAX_STATS_DAYS} 天")


@router.get("/stats")
def habit_stats(start_date: HabitDate, end_date: HabitDate, user: CurrentUser, db: Database) -> HabitRangeStats:
    _stats_range(start_date, end_date)
    return daily_stats(db, user.id, start_date, end_date)


@router.get("/weekly-progress")
def habit_weekly_progress(start_date: HabitDate, end_date: HabitDate, user: CurrentUser,
                          db: Database) -> list[WeeklyHabitProgress]:
    _stats_range(start_date, end_date)
    return weekly_progress(db, user.id, start_date, end_date)


@router.get("/{habit_id}", response_model_exclude_none=True)
def get_habit(habit_id: str, user: CurrentUser, db: Database) -> HabitResponse:
    habit = rules.owned_habit(db, user.id, habit_id)
    return rules.habit_resource(habit, rules.habit_rules(db, habit_id), rules.business_day(), detailed=True)


@router.get("/{habit_id}/rule")
def get_habit_rule(habit_id: str, date: HabitDate, user: CurrentUser, db: Database) -> RuleResponse:
    rules.owned_habit(db, user.id, habit_id)
    recovered_on = rules.restored_on(db, user.id, habit_id).get(habit_id)
    if recovered_on is not None and date < recovered_on:
        raise HTTPException(404, "该日期尚无习惯规则")
    rule = rules.rule_on(rules.habit_rules(db, habit_id), date)
    if rule is None:
        raise HTTPException(404, "该日期尚无习惯规则")
    return RuleResponse.model_validate(rule)


@router.get("/{habit_id}/rules")
def get_habit_rules(habit_id: str, user: CurrentUser, db: Database) -> list[RuleResponse]:
    rules.owned_habit(db, user.id, habit_id)
    return [RuleResponse.model_validate(row) for row in rules.habit_rules(db, habit_id)]


@router.post("/{habit_id}/rules", status_code=201)
def add_habit_rule(habit_id: str, data: HabitFields, user: CurrentUser, db: Database) -> RuleResponse:
    return rules.schedule_rule(db, user.id, habit_id, data, data.effective_from)[1]


@router.patch("/{habit_id}/rules/{effective_from}")
def replace_habit_rule(habit_id: str, effective_from: HabitDate, data: RuleChange, user: CurrentUser,
                       db: Database) -> RuleResponse:
    return rules.schedule_rule(db, user.id, habit_id, data, effective_from, replace=True)[1]


@router.post("/{habit_id}/archive", status_code=201)
def archive_habit(habit_id: str, data: EffectiveDate, user: CurrentUser, db: Database) -> RuleResponse:
    return rules.schedule_rule(db, user.id, habit_id, RuleChange(), data.effective_from, transition="archived")[1]


@router.post("/{habit_id}/restore", status_code=201)
def restore_habit(habit_id: str, data: EffectiveDate, user: CurrentUser, db: Database) -> RuleResponse:
    return rules.schedule_rule(db, user.id, habit_id, RuleChange(), data.effective_from, transition="active")[1]


@router.get("/{habit_id}/plans")
def get_habit_plans(habit_id: str, user: CurrentUser, db: Database) -> list[str]:
    rules.owned_habit(db, user.id, habit_id)
    return list(db.scalars(select(HabitPlanLink.plan_id).where(HabitPlanLink.habit_id == habit_id,
                            HabitPlanLink.user_id == user.id).order_by(HabitPlanLink.plan_id)))


@router.put("/{habit_id}/plans/{plan_id}", status_code=204)
def link_habit_plan(habit_id: str, plan_id: str, user: CurrentUser, db: Database) -> Response:
    rules.change_plan_link(db, user.id, habit_id, plan_id, linked=True)
    return Response(status_code=204)


@router.delete("/{habit_id}/plans/{plan_id}", status_code=204)
def unlink_habit_plan(habit_id: str, plan_id: str, user: CurrentUser, db: Database) -> Response:
    rules.change_plan_link(db, user.id, habit_id, plan_id, linked=False)
    return Response(status_code=204)


@router.put("/{habit_id}", response_model_exclude_none=True)
def update_habit(habit_id: str, data: HabitFields, user: CurrentUser, db: Database) -> HabitResponse:
    """兼容原路径；编辑只生成未来版本，当前资料不被提前覆盖。"""
    return rules.schedule_rule(db, user.id, habit_id, data, data.effective_from)[0]


@router.delete("/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit(habit_id: str, user: CurrentUser, db: Database) -> Response:
    """删除习惯并移入回收站；生效习惯保留规则与打卡，恢复后历史不变。"""
    rules.delete_draft(db, user.id, habit_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{habit_id}/checkins/{checkin_date}")
def set_checkin(
    habit_id: str,
    checkin_date: HabitDate,
    data: HabitCheckinUpdate,
    user: CurrentUser,
    db: Database,
    include_audit: bool = False,
) -> AuditedCheckin | HabitCheckinResponse:
    """设置某天的完成状态，重复提交相同状态不会改变结果。"""
    row, result = manual_checkin(
        db, user.id, habit_id, checkin_date, data.resolved_completed,
        operation_id=str(data.operation_id) if data.operation_id is not None else None,
        state=data.state, value=data.value,
        value_set="value" in data.model_fields_set,
        completed_sent="completed" in data.model_fields_set,
        expected_revision=data.expected_revision,
    )
    if row is None:
        current = (result or {}).get("current") or {}
        row = db.get(HabitCheckin, (habit_id, checkin_date))
        if row is None:
            raise HTTPException(409, {
                "code": "revision_conflict",
                "message": "幂等回执对应的打卡当前不存在。",
                "current": current,
            })
    return (AuditedCheckin if include_audit else HabitCheckinResponse).model_validate(row)
