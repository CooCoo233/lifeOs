from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class DailyBrief(Base):
    __tablename__ = "daily_briefs"
    __table_args__ = (
        CheckConstraint("timezone = 'Asia/Shanghai'", name="ck_daily_briefs_timezone"),
        CheckConstraint("status IN ('collecting', 'failed', 'published')", name="ck_daily_briefs_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    brief_date: Mapped[date] = mapped_column(Date, unique=True)
    timezone: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(10))
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    scheduled_attempted_at: Mapped[datetime | None] = mapped_column(DateTime)
    manual_attempted_at: Mapped[datetime | None] = mapped_column(DateTime)
    attempt_id: Mapped[str | None] = mapped_column(String(36))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    retry_not_before: Mapped[datetime | None] = mapped_column(DateTime)
    last_error_code: Mapped[str | None] = mapped_column(String(32))


class DailyBriefItem(Base):
    __tablename__ = "daily_brief_items"
    __table_args__ = (
        UniqueConstraint("brief_id", "material_id", name="uq_daily_brief_items_material"),
        UniqueConstraint("brief_id", "display_order", name="uq_daily_brief_items_order"),
        CheckConstraint("category IN ('joke', 'knowledge', 'inspiration', 'tech_news')",
                        name="ck_daily_brief_items_category"),
        CheckConstraint("display_order BETWEEN 1 AND 4", name="ck_daily_brief_items_order"),
        CheckConstraint("material_id IS NULL OR (category = 'knowledge' AND length(trim(material_id)) BETWEEN 1 AND 128)",
                        name="ck_daily_brief_items_material"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    brief_id: Mapped[str] = mapped_column(String(36), ForeignKey("daily_briefs.id", ondelete="RESTRICT"))
    category: Mapped[str] = mapped_column(String(12))
    material_id: Mapped[str | None] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(400))
    content: Mapped[str] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(100))
    source_url: Mapped[str | None] = mapped_column(String(2048))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    display_order: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime)
