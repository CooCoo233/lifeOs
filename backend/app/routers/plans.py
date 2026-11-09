from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.dependencies import get_current_user
from app.models import Plan, User
from app.schemas.common import WorkDate
from app.schemas.plan import PlanCreate, PlanResponse, PlanUpdate

router = APIRouter(prefix="/api/plans", tags=["plans"])
CurrentUser = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


@router.get("", response_model_exclude_none=True)
def list_plans(
    user: CurrentUser,
    db: Database,
    response: Response,
    day: Annotated[WorkDate | None, Query(alias="date")] = None,
    start_date: WorkDate | None = None,
    end_date: WorkDate | None = None,
) -> list[PlanResponse]:
    """查询自己的单日计划，或查询包含起止日期的计划范围。"""
    if day is not None and start_date is None and end_date is None:
        start_date = end_date = day
    elif day is not None or start_date is None or end_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="请提供 date，或同时提供 start_date 和 end_date",
        )
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="开始日期不能晚于结束日期",
        )

    plans = db.scalars(
        select(Plan)
        .where(Plan.user_id == user.id, Plan.plan_date.between(start_date, end_date))
        .order_by(Plan.plan_date, Plan.time.is_(None), Plan.time, Plan.id)
    )
    response.headers["Cache-Control"] = "no-store"
    return [PlanResponse.model_validate(plan) for plan in plans]


@router.post("", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True)
def create_plan(data: PlanCreate, user: CurrentUser, db: Database) -> PlanResponse:
    """创建一条未完成的计划。"""
    plan = Plan(user_id=user.id, plan_date=data.plan_date, title=data.title, time=data.time)
    db.add(plan)
    db.flush()
    result = PlanResponse.model_validate(plan)
    db.commit()
    return result


@router.patch("/{plan_id}", response_model_exclude_none=True)
def update_plan(plan_id: str, data: PlanUpdate, user: CurrentUser, db: Database) -> PlanResponse:
    """更新自己的计划，只写入请求中提供的字段。"""
    plan = db.scalar(
        update(Plan)
        .where(Plan.id == plan_id, Plan.user_id == user.id)
        .values(**data.model_dump(exclude_unset=True))
        .returning(Plan)
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="计划不存在")

    result = PlanResponse.model_validate(plan)
    db.commit()
    return result


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: str, user: CurrentUser, db: Database) -> Response:
    """删除自己的计划。"""
    deleted_id = db.scalar(
        delete(Plan).where(Plan.id == plan_id, Plan.user_id == user.id).returning(Plan.id)
    )
    if deleted_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="计划不存在")

    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
