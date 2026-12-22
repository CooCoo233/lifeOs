from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint,
    select, text, true,
)
from sqlalchemy.engine import ExecutionContext
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.habit_links_v12 import SOURCE_CHECKS
from app.models.core_entities import _Owned, _owner_fk


class Habit(Base):
    """属于一个用户的习惯定义。"""

    __tablename__ = "habits"
    __table_args__ = (
        Index("ux_habits_id_user", "id", "user_id", unique=True),
        CheckConstraint("deleted_at IS NULL OR typeof(deleted_at) = 'integer'"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(String(60))
    created_on: Mapped[date] = mapped_column(Date)
    deleted_at: Mapped[int | None]
    revision: Mapped[int] = mapped_column(server_default="1")


def _checkin_owner(context: ExecutionContext) -> int | None:
    """Derive ownership for existing internal ORM callers that only provide Habit ID."""
    habit_id = context.get_current_parameters()["habit_id"]
    return context.connection.scalar(select(Habit.user_id).where(Habit.id == habit_id))


class HabitCheckin(Base):
    """每个习惯每天一条可更正的打卡记录。"""

    __tablename__ = "habit_checkins"
    __table_args__ = (
        CheckConstraint("completed IN (0, 1)"),
        CheckConstraint("state IN ('actual', 'expected', 'missed', 'skipped')"),
        CheckConstraint("value IS NULL OR value >= 0"),
        UniqueConstraint("habit_id", "checkin_date", "user_id"),
        _owner_fk("habit_id", "habits"),
        Index("ix_checkins_user_day", "user_id", "checkin_date"),
    )

    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    checkin_date: Mapped[date] = mapped_column(Date, primary_key=True)
    completed: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), default=_checkin_owner)
    # v18: completed is the projection (1 exactly when state == 'actual').
    state: Mapped[str] = mapped_column(String(8), server_default="actual")
    value: Mapped[float | None] = mapped_column(Float)
    # v22: positive concurrency token. New rows start at 1.
    revision: Mapped[int] = mapped_column(server_default="1")


class HabitRuleVersion(Base):
    """从 effective_from 起生效，到下个版本的起始日期止。"""

    __tablename__ = "habit_rule_versions"
    __table_args__ = (
        CheckConstraint("status IN ('active','paused','archived')"),
        CheckConstraint("(frequency_kind = 'daily' AND weekly_target IS NULL) OR "
                        "(frequency_kind = 'weekly' AND typeof(weekly_target) = 'integer' "
                        "AND weekly_target BETWEEN 1 AND 7)"),
    )

    habit_id: Mapped[str] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True)
    effective_from: Mapped[date] = mapped_column(Date, primary_key=True)
    status: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(String(60))
    frequency_kind: Mapped[str] = mapped_column(String(6))
    weekly_target: Mapped[int | None]
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HabitPlanLink(Base):
    """关联两端共用同一个 user_id；删除计划时只清理关联。"""

    __tablename__ = "habit_plan_links"
    __table_args__ = (
        ForeignKeyConstraint(["habit_id", "user_id"], ["habits.id", "habits.user_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["plan_id", "user_id"], ["plans.id", "plans.user_id"], ondelete="RESTRICT"),
        Index("ix_habit_plan_links_plan", "plan_id"),
    )

    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int]


class PlanHabit(_Owned, Base):
    """A current long-term plan association with its own optional phase."""

    __tablename__ = "plan_habits"
    __table_args__ = (
        _owner_fk("plan_id", "project_plans"), _owner_fk("habit_id", "habits"),
        ForeignKeyConstraint(("phase_id", "plan_id", "user_id"), ("plan_phases.id", "plan_phases.plan_id",
                             "plan_phases.user_id"), ondelete="RESTRICT"),
        Index("ix_plan_habits_plan", "plan_id", "user_id"),
        Index("ix_plan_habits_habit", "habit_id", "user_id"),
        Index("ix_plan_habits_phase", "phase_id", "plan_id", "user_id"),
    )

    plan_id: Mapped[str] = mapped_column(Text, primary_key=True)
    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    phase_id: Mapped[str | None] = mapped_column(Text)


class TaskHabit(_Owned, Base):
    """A current candidate association for Task completion."""

    __tablename__ = "task_habits"
    __table_args__ = (
        _owner_fk("task_id", "tasks"), _owner_fk("habit_id", "habits"),
        Index("ix_task_habits_task", "task_id", "user_id"), Index("ix_task_habits_habit", "habit_id", "user_id"),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class HabitCheckinSource(_Owned, Base):
    """An immutable contribution that may be released exactly once."""

    __tablename__ = "habit_checkin_sources"
    __table_args__ = (
        _owner_fk("source_event_id", "audit_events"), _owner_fk("released_by", "audit_events"),
        ForeignKeyConstraint(("habit_id", "checkin_date", "user_id"),
                             ("habit_checkins.habit_id", "habit_checkins.checkin_date", "habit_checkins.user_id"),
                             ondelete="RESTRICT"),
        *(CheckConstraint(check) for check in SOURCE_CHECKS),
        Index("ix_habit_sources_day", "user_id", "habit_id", "checkin_date"),
        Index("ix_habit_sources_event", "source_event_id", "user_id"),
        Index("ix_habit_sources_release", "released_by", "user_id"),
        Index("ux_habit_sources_manual", "user_id", "habit_id", "checkin_date", unique=True,
              sqlite_where=text("kind='manual' AND released_by IS NULL")),
        Index("ux_habit_sources_task", "user_id", "source_event_id", "habit_id", unique=True,
              sqlite_where=text("kind='task'")),
    )

    source_event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    habit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    checkin_date: Mapped[date] = mapped_column(Date, primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    effect: Mapped[str] = mapped_column(Text)
    released_by: Mapped[str | None] = mapped_column(Text)
