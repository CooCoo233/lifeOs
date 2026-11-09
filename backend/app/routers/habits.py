from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.dependencies import get_current_user
from app.models import Habit, HabitCheckin, User
from app.schemas.habit import (
    HabitCheckinResponse,
    HabitCheckinUpdate,
    HabitCreate,
    HabitDate,
    HabitFields,
    HabitResponse,
)

router = APIRouter(prefix="/api/habits", tags=["habits"])
CurrentUser = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


def _owned_habit(habit_id: str, user_id: int, db: Session) -> Habit:
    habit = db.scalar(select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id))
    if habit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="习惯不存在")
    return habit


@router.get("", response_model_exclude_none=True)
def list_habits(user: CurrentUser, db: Database, response: Response) -> list[HabitResponse]:
    """列出当前用户的习惯定义。"""
    rows = db.scalars(select(Habit).where(Habit.user_id == user.id).order_by(Habit.created_on, Habit.id))
    response.headers["Cache-Control"] = "no-store"
    return [HabitResponse.model_validate(habit) for habit in rows]


@router.post("", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True)
def create_habit(data: HabitCreate, user: CurrentUser, db: Database) -> HabitResponse:
    """保存新的习惯，归属由当前登录用户决定。"""
    habit = Habit(user_id=user.id, name=data.name, note=data.note or None, created_on=data.created_on)
    db.add(habit)
    db.flush()
    result = HabitResponse.model_validate(habit)
    db.commit()
    return result


@router.get("/checkins")
def list_checkins(
    start_date: HabitDate,
    end_date: HabitDate,
    user: CurrentUser,
    db: Database,
    response: Response,
) -> list[HabitCheckinResponse]:
    """按日期范围读取当前用户已完成的打卡，包含起止日期。"""
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="开始日期不能晚于结束日期",
        )
    rows = db.scalars(
        select(HabitCheckin)
        .join(Habit)
        .where(
            Habit.user_id == user.id,
            HabitCheckin.checkin_date.between(start_date, end_date),
        )
        .order_by(HabitCheckin.checkin_date, HabitCheckin.habit_id)
    )
    response.headers["Cache-Control"] = "no-store"
    return [HabitCheckinResponse.model_validate(checkin) for checkin in rows]


@router.put("/{habit_id}", response_model_exclude_none=True)
def update_habit(habit_id: str, data: HabitFields, user: CurrentUser, db: Database) -> HabitResponse:
    """修改自己习惯的名称和备注。"""
    habit = _owned_habit(habit_id, user.id, db)
    habit.name = data.name
    habit.note = data.note or None
    result = HabitResponse.model_validate(habit)
    db.commit()
    return result


@router.delete("/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit(habit_id: str, user: CurrentUser, db: Database) -> Response:
    """删除自己的习惯，数据库会一并清除它的打卡。"""
    db.delete(_owned_habit(habit_id, user.id, db))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{habit_id}/checkins/{checkin_date}")
def set_checkin(
    habit_id: str,
    checkin_date: HabitDate,
    data: HabitCheckinUpdate,
    user: CurrentUser,
    db: Database,
) -> HabitCheckinResponse:
    """设置某天的完成状态，重复提交相同状态不会改变结果。"""
    _owned_habit(habit_id, user.id, db)
    if data.completed:
        statement = insert(HabitCheckin).values(habit_id=habit_id, checkin_date=checkin_date)
        db.execute(statement.on_conflict_do_nothing(
            index_elements=[HabitCheckin.habit_id, HabitCheckin.checkin_date],
        ))
    else:
        db.execute(delete(HabitCheckin).where(
            HabitCheckin.habit_id == habit_id,
            HabitCheckin.checkin_date == checkin_date,
        ))
    db.commit()
    return HabitCheckinResponse(habit_id=habit_id, checkin_date=checkin_date, completed=data.completed)
