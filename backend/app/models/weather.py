from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class WeatherSetting(Base):
    """Per-account weather city. Disabled rows keep no coordinates."""

    __tablename__ = "weather_settings"
    __table_args__ = (
        CheckConstraint("enabled IN (0, 1)", name="ck_weather_enabled"),
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_weather_lat"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_weather_lon"),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    city_name: Mapped[str | None] = mapped_column(String(60))
    admin1: Mapped[str | None] = mapped_column(String(60))
    admin2: Mapped[str | None] = mapped_column(String(60))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Shanghai")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
