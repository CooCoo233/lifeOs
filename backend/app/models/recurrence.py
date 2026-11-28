"""Recurring rules and one-to-one extensions of the existing Task."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.recurrence_v13 import OCCURRENCE_CHECKS, REVISION_CHECKS, TEMPLATE_CHECKS
from app.models.core_entities import _Owned, _Recoverable, _owner_fk


class TaskTemplate(_Recoverable, Base):
    """A rule for future Task slots."""

    __tablename__ = "task_templates"
    __table_args__ = (
        UniqueConstraint("id", "user_id"), Index("ix_task_templates_user", "user_id", "state"),
        *(CheckConstraint(check) for check in TEMPLATE_CHECKS),
    )

    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(Text, server_default="medium")
    frequency: Mapped[str] = mapped_column(Text)
    anchor_date: Mapped[str] = mapped_column(Text)
    end_date: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, server_default="active")


class TaskTemplateRevision(_Owned, Base):
    """An immutable rule or lifecycle boundary."""

    __tablename__ = "task_template_revisions"
    __table_args__ = (
        UniqueConstraint("template_id", "revision", "user_id"),
        Index("ix_task_template_revisions_user", "user_id"),
        *(CheckConstraint(check) for check in REVISION_CHECKS),
    )

    template_id: Mapped[str] = mapped_column(Text, primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    effective_on: Mapped[str] = mapped_column(Text)
    event: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[int]
    snapshot: Mapped[str] = mapped_column(Text)


class TaskOccurrence(_Owned, Base):
    """A stable nominal slot whose execution identity is the Task primary key."""

    __tablename__ = "task_occurrences"
    __table_args__ = (
        UniqueConstraint("template_id", "slot_key"), _owner_fk("task_id", "tasks"),
        _owner_fk("template_id", "task_templates"),
        ForeignKeyConstraint(("template_id", "template_revision", "user_id"),
                             ("task_template_revisions.template_id", "task_template_revisions.revision",
                              "task_template_revisions.user_id"), ondelete="RESTRICT"),
        Index("ix_task_occurrences_user", "user_id", "template_id"),
        Index("ix_task_occurrences_revision", "template_id", "template_revision", "user_id"),
        *(CheckConstraint(check) for check in OCCURRENCE_CHECKS),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[str] = mapped_column(Text)
    slot_key: Mapped[str] = mapped_column(Text)
    template_revision: Mapped[int]
    rule_snapshot: Mapped[str] = mapped_column(Text)
    instance_overridden: Mapped[int] = mapped_column(server_default=text("0"))
