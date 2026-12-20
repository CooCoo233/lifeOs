"""Per-user daily health data synced from Intervals.icu (schema v19)."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class HealthDaily(Base):
    __tablename__ = "health_daily"
    __table_args__ = (Index("ix_health_daily_user_date", "user_id", "date"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True,
    )
    # Business date (Asia/Shanghai) as YYYY-MM-DD text, like other v10+ dates.
    date: Mapped[str] = mapped_column(Text, primary_key=True)
    steps: Mapped[int | None] = mapped_column(Integer)
    sleep_secs: Mapped[int | None] = mapped_column(Integer)
    sleep_score: Mapped[float | None] = mapped_column(Float)
    resting_hr: Mapped[float | None] = mapped_column(Float)
    avg_sleeping_hr: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(Text)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HealthSyncState(Base):
    __tablename__ = "health_sync_state"
    __table_args__ = (
        CheckConstraint(
            "last_error IS NULL OR last_error IN "
            "('not_configured', 'auth_failed', 'network_error', "
            "'upstream_error', 'invalid_response')"
        ),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True,
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sanitized error code only; never an upstream body or exception text.
    last_error: Mapped[str | None] = mapped_column(Text)
    data_through_date: Mapped[str | None] = mapped_column(Text)
    # Set once the initial 90-day backfill fully succeeds; prevents repeats.
    backfill_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
