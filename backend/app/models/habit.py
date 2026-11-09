from datetime import date
from uuid import uuid4

from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Habit(Base):
    """属于一个用户的习惯定义。"""

    __tablename__ = "habits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(String(60))
    created_on: Mapped[date] = mapped_column(Date)


class HabitCheckin(Base):
    """一条记录表示该习惯在指定日期已完成。"""

    __tablename__ = "habit_checkins"

    habit_id: Mapped[str] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True)
    checkin_date: Mapped[date] = mapped_column(Date, primary_key=True)
