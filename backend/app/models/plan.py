from datetime import date
from uuid import uuid4

from sqlalchemy import Boolean, Date, ForeignKey, Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Plan(Base):
    """归属于用户和指定工作日的计划。"""

    __tablename__ = "plans"
    __table_args__ = (
        Index("ix_plans_user_date", "user_id", "plan_date"),
        Index("ux_plans_id_user", "id", "user_id", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    plan_date: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(40))
    time: Mapped[str | None] = mapped_column(String(5))
    done: Mapped[bool] = mapped_column(Boolean, server_default=false())
    deleted_at: Mapped[int | None]
    revision: Mapped[int] = mapped_column(server_default="1")
