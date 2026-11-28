from __future__ import annotations

from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, Select, String, Text,
    UniqueConstraint, and_, select, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.history_v14 import EVENT_CHECKS
from app.db.task_entities_v11 import ARRANGEMENT_CHECKS, TASK_CHECKS
from app.models.core_entities import _Owned, _Recoverable, _owner_fk


class Task(Base):
    """唯一的执行对象，独立保存生命周期、结果和日期。"""

    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("category_id", "categories"),
        _owner_fk("current_completion_id", "audit_events"),
        *(CheckConstraint(check) for check in TASK_CHECKS),
        Index("ix_tasks_user_due", "user_id", "due"),
        Index("ix_tasks_user_scheduled", "user_id", "scheduled_date"),
        Index("ix_tasks_category", "category_id", "user_id"),
        Index("ix_tasks_completion", "current_completion_id", "user_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(6), server_default="medium")
    due: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    description: Mapped[str | None] = mapped_column(Text)
    scheduled_date: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[str | None] = mapped_column(Text)
    life: Mapped[str] = mapped_column(Text, server_default="not_started")
    outcome: Mapped[str] = mapped_column(Text, server_default="open")
    completed_at: Mapped[int | None]
    remind_on: Mapped[str | None] = mapped_column(Text)
    completion_time_known: Mapped[int] = mapped_column(Integer, server_default="0")
    current_completion_id: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[int | None]
    revision: Mapped[int] = mapped_column(server_default="1")

    @property
    def status(self) -> str | None:
        """Return the old three-state projection when it can express the task."""
        if self.life in ("not_started", "in_progress"):
            if self.outcome == "completed":
                return "done"
            if self.outcome == "open":
                return "todo" if self.life == "not_started" else "doing"
        return None


class PlanTask(_Owned, Base):
    """One long-term plan membership, with an optional phase in that plan."""

    __tablename__ = "plan_tasks"
    __table_args__ = (
        _owner_fk("plan_id", "project_plans"),
        _owner_fk("task_id", "tasks"),
        ForeignKeyConstraint(
            ("phase_id", "plan_id", "user_id"), ("plan_phases.id", "plan_phases.plan_id", "plan_phases.user_id"),
            ondelete="RESTRICT",
        ),
        Index("ix_plan_tasks_plan", "plan_id", "user_id"),
        Index("ix_plan_tasks_task", "task_id", "user_id"),
        Index("ix_plan_tasks_phase", "phase_id", "plan_id", "user_id"),
        Index("ix_plan_tasks_user", "user_id"),
    )

    plan_id: Mapped[str] = mapped_column(Text, primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    phase_id: Mapped[str | None] = mapped_column(Text)


class DailyPlanArrangement(_Recoverable, Base):
    """A Task scheduled for one Shanghai day, with its own recovery state."""

    __tablename__ = "daily_plan_arrangements"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("task_id", "tasks"),
        *(CheckConstraint(check) for check in ARRANGEMENT_CHECKS),
        Index("ix_arrangements_user_day", "user_id", "arrangement_date"),
        Index("ix_arrangements_task", "task_id", "user_id"),
        Index("ux_arrangements_active", "user_id", "task_id", "arrangement_date", unique=True,
              sqlite_where=text("deleted_at IS NULL")),
    )

    task_id: Mapped[str] = mapped_column(String(36))
    arrangement_date: Mapped[str] = mapped_column(Text)
    time: Mapped[str | None] = mapped_column(Text)

    @classmethod
    def pending_on(cls, user_id: int, day: date) -> Select[tuple[DailyPlanArrangement]]:
        """Read current pending arrangements for a day, retaining completed rows in storage."""
        return (
            select(cls)
            .join(Task, and_(Task.id == cls.task_id, Task.user_id == cls.user_id))
            .where(cls.user_id == user_id, cls.arrangement_date == day.isoformat(), cls.deleted_at.is_(None),
                   Task.deleted_at.is_(None), Task.outcome.in_(("open", "pending")), Task.life != "archived")
        )


class AuditEvent(_Owned, Base):
    """Immutable command receipt and historical evidence."""

    __tablename__ = "audit_events"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        _owner_fk("related_event_id", "audit_events"),
        *(CheckConstraint(check) for check in EVENT_CHECKS),
        Index("ix_audit_subject", "user_id", "subject_kind", "subject_key", "recorded_at", "id"),
        Index("ix_audit_related", "related_event_id", "user_id"),
        Index("ux_audit_consumed_target", "related_event_id", "user_id", unique=True,
              sqlite_where=text("event_type IN ('task.reopen','task.restore-skip')")),
        Index("ux_audit_task_transition", "user_id", "subject_key", text("json_extract(after_json, '$.revision')"),
              unique=True, sqlite_where=text("subject_kind = 'task'")),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    event_type: Mapped[str] = mapped_column(Text)
    subject_kind: Mapped[str] = mapped_column(Text)
    subject_key: Mapped[str] = mapped_column(Text)
    business_date: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[int]
    actor_kind: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(Text)
    result_json: Mapped[str] = mapped_column(Text)
    before_json: Mapped[str | None] = mapped_column(Text)
    after_json: Mapped[str] = mapped_column(Text)
    related_event_id: Mapped[str | None] = mapped_column(Text)
