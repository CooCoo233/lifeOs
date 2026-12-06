from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, update

from app.dependencies import CurrentUser, Database, no_store
from app.models import Plan
from app.routers.common import VALIDATION_ERROR_STATUS, require_date_order, validation_error_doc
from app.schemas.common import WorkDate
from app.schemas.plan import PlanCreate, PlanResponse, PlanUpdate
from app.services.create_idempotency import CREATE_RESPONSES, CreateKey, create_resource
from app.services.recycle_bin import soft_delete

router = APIRouter(
    prefix="/plans", tags=["plans"], responses={VALIDATION_ERROR_STATUS: validation_error_doc()},
)


@router.get("", response_model_exclude_none=True, dependencies=[Depends(no_store)])
def list_plans(
    user: CurrentUser,
    db: Database,
    day: Annotated[WorkDate | None, Query(alias="date")] = None,
    start_date: WorkDate | None = None,
    end_date: WorkDate | None = None,
) -> list[PlanResponse]:
    """查询自己的单日计划，或查询包含起止日期的计划范围。"""
    if day is not None and start_date is None and end_date is None:
        start_date = end_date = day
    elif day is not None or start_date is None or end_date is None:
        raise HTTPException(
            status_code=VALIDATION_ERROR_STATUS,
            detail="请提供 date，或同时提供 start_date 和 end_date",
        )
    require_date_order(start_date, end_date)

    plans = db.scalars(
        select(Plan)
        .where(Plan.user_id == user.id, Plan.deleted_at.is_(None), Plan.plan_date.between(start_date, end_date))
        .order_by(Plan.plan_date, Plan.time.is_(None), Plan.time, Plan.id)
    )
    return [PlanResponse.model_validate(plan) for plan in plans]


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=PlanResponse,
    response_model_exclude_none=True, responses=CREATE_RESPONSES,
)
def create_plan(data: PlanCreate, user: CurrentUser, db: Database, keys: CreateKey = None) -> PlanResponse | Response:
    """创建一条未完成的计划。"""
    user_id = user.id
    payload = data.model_dump(mode="json")


    def build() -> PlanResponse:
        plan = Plan(user_id=user_id, plan_date=data.plan_date, title=data.title, time=data.time)
        db.add(plan)
        db.flush()
        return PlanResponse.model_validate(plan)

    return create_resource(db, user_id, "plans.create", keys, payload, build, exclude_none=True)


@router.patch("/{plan_id}", response_model_exclude_none=True, responses={
    404: {"description": "计划不存在"},
    409: {"description": "expected_revision 与当前版本不符"},
})
def update_plan(plan_id: str, data: PlanUpdate, user: CurrentUser, db: Database) -> PlanResponse:
    """更新自己的计划。ADR 0004：省略 expected_revision 时最后一次成功写入生效。"""
    changes = data.model_dump(exclude_unset=True, exclude={"expected_revision"})
    conditions = [Plan.id == plan_id, Plan.user_id == user.id, Plan.deleted_at.is_(None)]
    if "expected_revision" in data.model_fields_set:
        conditions.append(Plan.revision == data.expected_revision)
    plan = db.scalar(
        update(Plan)
        .where(*conditions)
        .values(**changes, revision=Plan.revision + 1)
        .returning(Plan)
    )
    if plan is None:
        if "expected_revision" in data.model_fields_set and db.scalar(select(Plan.id).where(
            Plan.id == plan_id, Plan.user_id == user.id, Plan.deleted_at.is_(None),
        )) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="资源版本已改变")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="计划不存在")

    result = PlanResponse.model_validate(plan)
    db.commit()
    return result


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: str, user: CurrentUser, db: Database) -> Response:
    """删除自己的计划。"""
    try:
        soft_delete(db,user.id,"legacy-plans",plan_id)
    except HTTPException as error:
        if error.status_code == 404:
            raise HTTPException(status_code=404,detail="计划不存在") from None
        raise
    return Response(status_code=status.HTTP_204_NO_CONTENT)
