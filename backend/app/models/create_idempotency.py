from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class CreateIdempotency(Base):
    """提交结果及永久保留到账号删除的过期键标记。"""

    __tablename__ = "create_idempotency"
    __table_args__ = (
        CheckConstraint("operation IN ('habits.create', 'plans.create', 'tasks.create', 'v2.create')",
                        name="ck_create_idempotency_operation"),
        CheckConstraint("(request_sha256 IS NULL) = (response_json IS NULL)", name="ck_create_idempotency_payload"),
        Index("ix_create_idempotency_expiry", "expires_at", sqlite_where=text("response_json IS NOT NULL")),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    operation: Mapped[str] = mapped_column(Text, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    request_sha256: Mapped[str | None] = mapped_column(Text)
    response_json: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[int]  # UTC epoch microseconds
