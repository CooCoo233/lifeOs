"""Frozen progress observations and direct Goal relationships."""

from uuid import uuid4

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.history_v14 import PROGRESS_CHECKS
from app.models.core_entities import _Owned, _owner_fk


class GoalTask(_Owned, Base):
    __tablename__ = "goal_tasks"
    __table_args__ = (_owner_fk("goal_id","goals"), _owner_fk("task_id","tasks"),
                      Index("ix_goal_tasks_task_history","task_id","user_id"))
    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class GoalHabit(_Owned, Base):
    __tablename__ = "goal_habits"
    __table_args__ = (_owner_fk("goal_id","goals"), _owner_fk("habit_id","habits"),
                      Index("ix_goal_habits_habit_history","habit_id","user_id"))
    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class _Progress(_Owned):
    id: Mapped[str] = mapped_column(Text, primary_key=True, default=lambda: str(uuid4()))
    as_of_date: Mapped[str] = mapped_column(Text)
    captured_at: Mapped[int]
    schema_version: Mapped[int]
    formula_version: Mapped[int]
    payload: Mapped[str] = mapped_column(Text)


class GoalProgressSnapshot(_Progress, Base):
    __tablename__ = "goal_progress_snapshots"
    __table_args__ = (UniqueConstraint("user_id","goal_key","as_of_date"),
                      *(CheckConstraint(check) for check in PROGRESS_CHECKS))
    goal_key: Mapped[str] = mapped_column(Text)


class PlanProgressSnapshot(_Progress, Base):
    __tablename__ = "plan_progress_snapshots"
    __table_args__ = (UniqueConstraint("user_id","plan_key","as_of_date"),
                      *(CheckConstraint(check) for check in PROGRESS_CHECKS))
    plan_key: Mapped[str] = mapped_column(Text)
