"""Goal, long-term Plan and their V1.0 database relationships."""

from uuid import uuid4

from sqlalchemy import CheckConstraint, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.core_entities_v10 import CORE_CHECKS, CORE_INDEXES, DEFAULT_GOAL_START
from app.db.database import Base


def _constraints(table: str) -> tuple:
    return (
        *(CheckConstraint(check) for check in CORE_CHECKS.get(table, ())),
        *(Index(f"ix_{table}_{'_'.join(columns)}", *columns) for columns in CORE_INDEXES.get(table, ())),
    )


def _owner_fk(column: str, table: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint((column, "user_id"), (f"{table}.id", f"{table}.user_id"), ondelete="RESTRICT")


class _Owned:
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


class _Recoverable(_Owned):
    id: Mapped[str] = mapped_column(Text, primary_key=True, default=lambda: str(uuid4()))
    deleted_at: Mapped[int | None]
    revision: Mapped[int] = mapped_column(server_default="1")


class _Lifecycle:
    life: Mapped[str] = mapped_column(Text, server_default="not_started")
    confirmation: Mapped[str] = mapped_column(Text, server_default="active")
    completed_at: Mapped[int | None]
    remind_on: Mapped[str | None] = mapped_column(Text)


class Category(_Recoverable, Base):
    """Owner-scoped classification shared by the V1.0 entities."""

    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        UniqueConstraint("user_id", "name_key"),
        UniqueConstraint("user_id", "system_key"),
        *_constraints(__tablename__),
    )

    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)
    system_key: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[int | None]


class Goal(_Recoverable, _Lifecycle, Base):
    """An independently owned goal with an optional primary category."""

    __tablename__ = "goals"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("category_id", "categories"),
        *_constraints(__tablename__),
    )

    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    time_type: Mapped[str] = mapped_column(Text, server_default="long")
    start_date: Mapped[str] = mapped_column(Text, server_default=text(f"({DEFAULT_GOAL_START})"))
    target_date: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[str | None] = mapped_column(Text)
    completed_on: Mapped[str | None] = mapped_column(Text)


class _Threshold:
    """v18 cumulative threshold columns shared by milestones and phases."""

    threshold_kind: Mapped[str | None] = mapped_column(Text)
    threshold_value: Mapped[float | None] = mapped_column(Float)
    threshold_unit: Mapped[str | None] = mapped_column(Text)
    # JSON array text: [{"kind": "habit"|"plan"|"task", "id": ..., "amount_per": ...}]
    threshold_sources: Mapped[str | None] = mapped_column(Text)
    threshold_since: Mapped[str | None] = mapped_column(Text)
    include_history: Mapped[int] = mapped_column(Integer, server_default="0")
    manual_done: Mapped[int] = mapped_column(Integer, server_default="0")


class Milestone(_Threshold, _Recoverable, Base):
    """A milestone whose goal and owner are fixed at creation."""

    __tablename__ = "milestones"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("goal_id", "goals"),
        *_constraints(__tablename__),
    )

    goal_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    expected_on: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[int | None]


class ProjectPlan(_Recoverable, _Lifecycle, Base):
    """A long-term plan with its own identity and lifecycle."""

    __tablename__ = "project_plans"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("category_id", "categories"),
        *_constraints(__tablename__),
    )

    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[str] = mapped_column(Text)
    end_date: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    category_id: Mapped[str | None] = mapped_column(Text)


class PlanPhase(_Threshold, _Recoverable, _Lifecycle, Base):
    """A phase with immutable membership in one long-term plan."""

    __tablename__ = "plan_phases"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        UniqueConstraint("id", "plan_id", "user_id"),
        _owner_fk("plan_id", "project_plans"),
        *_constraints(__tablename__),
    )

    plan_id: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    start_date: Mapped[str] = mapped_column(Text)
    end_date: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int]


class GoalPlan(_Owned, Base):
    """One current association between a goal and a long-term plan."""

    __tablename__ = "goal_plans"
    __table_args__ = (
        _owner_fk("goal_id", "goals"),
        _owner_fk("plan_id", "project_plans"),
        *_constraints(__tablename__),
    )

    goal_id: Mapped[str] = mapped_column(Text, primary_key=True)
    plan_id: Mapped[str] = mapped_column(Text, primary_key=True)


class MilestonePlan(_Owned, Base):
    """One current association between a milestone and a long-term plan."""

    __tablename__ = "milestone_plans"
    __table_args__ = (
        _owner_fk("milestone_id", "milestones"),
        _owner_fk("plan_id", "project_plans"),
        *_constraints(__tablename__),
    )

    milestone_id: Mapped[str] = mapped_column(Text, primary_key=True)
    plan_id: Mapped[str] = mapped_column(Text, primary_key=True)
