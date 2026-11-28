from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

Category = Literal["joke", "knowledge", "inspiration", "tech_news"]
BriefStatus = Literal["ready", "pending", "unavailable"]
UnavailableReason = Literal[
    "not_collected", "generation_unavailable", "insufficient_content",
    "attempt_expired", "cooldown",
]


class DailyBriefRetry(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DailyBriefItemResource(BaseModel):
    id: str
    category: Category
    title: str
    summary: str
    content: str
    source_name: str
    source_url: str | None
    published_at: AwareDatetime | None
    display_order: int


class DailyBriefResource(BaseModel):
    brief_date: date
    timezone: Literal["Asia/Shanghai"] = "Asia/Shanghai"
    status: BriefStatus
    server_time: AwareDatetime
    fetched_at: AwareDatetime | None = None
    published_at: AwareDatetime | None = None
    manual_retry_available: bool
    unavailable_reason: UnavailableReason | None = None
    items: list[DailyBriefItemResource]
