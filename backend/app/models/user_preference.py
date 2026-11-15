from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class UserPreference(Base):
    """一个账号显式保存的日历偏好。"""

    __tablename__ = "user_preferences"
    __table_args__ = (CheckConstraint("week_start IN (0, 1)", name="ck_user_preferences_week_start"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    week_start: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
