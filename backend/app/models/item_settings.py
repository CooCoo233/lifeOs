"""Simulator sync settings that follow an item across kind conversions."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class ItemSettings(Base):
    """Per-item expectation / daily-target settings (schema v18).

    ``goal_id`` and ``longterm_id`` are logical foreign keys only: the item
    itself may live in ``habits``, ``plans`` or ``tasks`` and the settings row
    must survive a settings-level kind conversion, so no database FK can
    point at one parent table. Ownership of both ids is validated in
    ``app.services.item_sync`` on every write.
    """

    __tablename__ = "item_settings"
    __table_args__ = (
        UniqueConstraint("item_id", "user_id"),
        Index("ix_item_settings_user_kind", "user_id", "item_kind"),
        CheckConstraint("item_kind IN ('habit', 'plan', 'task')"),
        CheckConstraint("expectation_kind IN ('manual', 'long', 'staged')"),
        CheckConstraint("multi IN (0, 1)"),
    )

    item_id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    item_kind: Mapped[str] = mapped_column(Text)
    expectation_kind: Mapped[str] = mapped_column(Text, server_default="manual")
    # Stored as YYYY-MM-DD text, like the other v10+ business dates.
    expectation_from: Mapped[str | None] = mapped_column(Text)
    expectation_until: Mapped[str | None] = mapped_column(Text)
    daily_target: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(Text)
    multi: Mapped[int] = mapped_column(Integer, server_default="0")
    goal_id: Mapped[str | None] = mapped_column(Text)
    longterm_id: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
