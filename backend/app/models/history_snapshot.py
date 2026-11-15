from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class HistorySnapshot(Base):
    """某个账号在指定工作日期保存的完整展示数据。"""

    __tablename__ = "history_snapshots"
    __table_args__ = (UniqueConstraint("user_id", "record_date", name="uq_history_snapshots_user_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    record_date: Mapped[date] = mapped_column(Date)
    schema_version: Mapped[int]
    payload: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
