import logging
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

from app.core.business_time import BUSINESS_TIME_ZONE, SHANGHAI, as_utc, business_local, utc_now
from app.models.daily_brief import DailyBrief, DailyBriefItem
from app.schemas.daily_brief import DailyBriefItemResource, DailyBriefResource, UnavailableReason
from app.services.daily_brief_sources import BriefProviders, KnowledgeMaterial, ProviderUnavailable, validated_ids

Trigger = Literal["scheduled", "manual"]
Clock = Callable[[], datetime]
SortingMode = Literal["none", "local", "qwen", "qwen_then_local"]
CollectionOutcome = Literal[
    "published", "already_published", "lease_busy", "before_window", "slot_used",
    "cooldown", "unavailable", "attempt_expired", "date_changed", "attempt_superseded",
]
_REASONS = frozenset({"generation_unavailable", "insufficient_content"})
_BUDGET_SECONDS = 10.0
_LOCAL_RESERVE_SECONDS = 0.25
_RECENT_DAYS = 7
_CANDIDATE_LIMIT = 12
_ITEM_LIMIT = 4
_LEASE_SECONDS = 30
_SAFE_PROVIDER_REASONS = frozenset({
    "pool", "duplicate_material", "missing_key", "invalid_candidates", "timeout", "transport",
    "invalid_response", "invalid_selection", "response_too_large", "unavailable",
}) | {f"http_{status}" for status in range(100, 600)}
_logger = logging.getLogger(__name__)


def _utc(value: datetime | None) -> datetime | None:
    return as_utc(value) if value is not None else None


def _find(db: Session, day: date) -> DailyBrief | None:
    return db.scalar(select(DailyBrief).where(DailyBrief.brief_date == day))


@dataclass(frozen=True)
class _Claim:
    day: date
    attempt_id: str


@dataclass(frozen=True)
class CollectionResult:
    """Result of this execution, independent of the public read model."""

    day: date
    outcome: CollectionOutcome
    sorting_mode: SortingMode = "none"
    published_item_count: int = 0
    failure_category: str | None = None


@dataclass(frozen=True)
class _Selection:
    items: list[KnowledgeMaterial]
    sorting_mode: SortingMode = "none"
    failure_category: str | None = None


def _safe_reason(error: ProviderUnavailable) -> str:
    return error.reason if error.reason in _SAFE_PROVIDER_REASONS else "unavailable"


def _candidate_order(db: Session, day: date, pool: dict[str, KnowledgeMaterial]) -> list[KnowledgeMaterial]:
    recent_start = day - timedelta(days=_RECENT_DAYS)
    with db.begin():
        uses = {key: (total, recent) for key, total, recent in db.execute(
            select(DailyBriefItem.material_id, func.count(),
                   func.sum(case((DailyBrief.brief_date >= recent_start, 1), else_=0)))
            .join(DailyBrief, DailyBrief.id == DailyBriefItem.brief_id)
            .where(DailyBrief.status == "published", DailyBrief.brief_date < day,
                   DailyBriefItem.material_id.is_not(None))
            .group_by(DailyBriefItem.material_id)
        )}
    recent_topics: Counter[str] = Counter()
    groups: dict[str, list[KnowledgeMaterial]] = defaultdict(list)
    for key, item in pool.items():
        _, recent = uses.get(key, (0, 0))
        if recent:
            recent_topics[item.category] += recent
        else:
            groups[item.category].append(item)

    def priority(item: KnowledgeMaterial) -> tuple[int, bytes, str]:
        total, _ = uses.get(item.id, (0, 0))
        return total, sha256(f"{day}:{item.id}".encode()).digest(), item.id

    ordered_groups = deque(deque(sorted(groups[topic], key=priority))
                           for topic in sorted(groups, key=lambda topic: (recent_topics[topic], topic)))
    candidates = []
    while ordered_groups and len(candidates) < _CANDIDATE_LIMIT:
        group = ordered_groups.popleft()
        candidates.append(group.popleft())
        if group:
            ordered_groups.append(group)
    return candidates


class DailyBriefService:
    """协调全局简报的只读、申领、采集与发布；上游等待不持有数据库事务。"""

    def __init__(self, providers: BriefProviders, clock: Clock = utc_now) -> None:
        self.providers = providers
        self.clock = clock

    def _now(self) -> datetime:
        return as_utc(self.clock()).replace(tzinfo=None)

    def read(self, db: Session) -> DailyBriefResource:
        now = self._now()
        local = business_local(now)
        day = local.date()
        brief = _find(db, day)
        common = {"brief_date": day, "server_time": now.replace(tzinfo=UTC)}
        if brief and brief.status == "published":
            items = db.scalars(select(DailyBriefItem).where(DailyBriefItem.brief_id == brief.id)
                               .order_by(DailyBriefItem.display_order)).all()
            return DailyBriefResource(
                **common, status="ready", fetched_at=_utc(brief.fetched_at), published_at=_utc(brief.published_at),
                manual_retry_available=False,
                items=[DailyBriefItemResource(
                    id=item.id, category=item.category, title=item.title, summary=item.summary, content=item.content,
                    source_name=item.source_name, source_url=item.source_url, published_at=_utc(item.published_at),
                    display_order=item.display_order,
                ) for item in items],
            )
        if local.hour < 6 or (brief and brief.lease_expires_at and now < brief.lease_expires_at):
            return DailyBriefResource(**common, status="pending", manual_retry_available=False, items=[])
        reason: UnavailableReason = "not_collected"
        cooling = bool(brief and brief.retry_not_before and now < brief.retry_not_before)
        if cooling:
            reason = "cooldown"
        elif brief and brief.status == "collecting":
            reason = "attempt_expired"
        elif brief and brief.last_error_code in _REASONS:
            reason = brief.last_error_code
        return DailyBriefResource(
            **common, status="unavailable", unavailable_reason=reason, items=[],
            manual_retry_available=not cooling and (brief is None or brief.manual_attempted_at is None),
        )

    def _claim(self, db: Session, trigger: Trigger) -> _Claim | CollectionResult:
        # 认证依赖可能已经读取过用户；结束读取后再明确开始写事务。
        db.rollback()
        with db.begin():
            db.execute(text("BEGIN IMMEDIATE"))
            now = self._now()
            local = business_local(now)
            day = local.date()
            if local.hour < 6:
                return CollectionResult(day, "before_window")
            brief = _find(db, day)
            slot = "scheduled_attempted_at" if trigger == "scheduled" else "manual_attempted_at"
            if brief is not None:
                if brief.status == "published":
                    return CollectionResult(day, "already_published")
                if brief.lease_expires_at and now < brief.lease_expires_at:
                    return CollectionResult(day, "lease_busy")
                if getattr(brief, slot) is not None:
                    return CollectionResult(day, "slot_used")
                if brief.retry_not_before and now < brief.retry_not_before:
                    return CollectionResult(day, "cooldown")
            if brief is None:
                brief = DailyBrief(id=str(uuid4()), brief_date=day, timezone=BUSINESS_TIME_ZONE, created_at=now)
                db.add(brief)
            setattr(brief, slot, now)
            brief.status = "collecting"
            brief.attempt_id = str(uuid4())
            brief.lease_expires_at = now + timedelta(seconds=_LEASE_SECONDS)
            brief.updated_at = now
            brief.retry_not_before = brief.last_error_code = None
            return _Claim(day, brief.attempt_id)

    def _collect(self, db: Session, day: date) -> _Selection:
        deadline = monotonic() + _BUDGET_SECONDS
        if self.providers.knowledge is None:
            return _Selection([], failure_category="no_material")
        try:
            raw = self.providers.knowledge.read_approved(day)
        except ProviderUnavailable as exc:
            reason = _safe_reason(exc)
            _logger.warning("每日简报素材池不可用 reason=%s", reason)
            return _Selection([], failure_category=f"knowledge_{reason}")
        pool: dict[str, KnowledgeMaterial] = {}
        for entry in raw:
            try:
                item = KnowledgeMaterial.model_validate(entry.model_dump())
            except ValidationError:
                continue
            if item.verified_at > day or (item.published_at and item.published_at > self._now().replace(tzinfo=UTC)):
                continue
            if item.id in pool:
                return _Selection([], failure_category="knowledge_duplicate_material")
            pool[item.id] = item
        if not pool:
            return _Selection([], failure_category="no_material")
        candidates = _candidate_order(db, day, pool)
        shareable = [item for item in candidates if item.allow_provider_processing]
        remaining = deadline - monotonic() - _LOCAL_RESERVE_SECONDS
        selected: list[str] = []
        failure = None
        if (self.providers.ranker is not None and len(shareable) >= 2 and remaining > 0
                and business_local(self._now()).date() == day):
            try:
                result = self.providers.ranker.rank(shareable, timeout_seconds=remaining)
                if monotonic() <= deadline - _LOCAL_RESERVE_SECONDS:
                    selected = validated_ids(result, shareable)
                else:
                    failure = "provider_timeout"
            except ProviderUnavailable as exc:
                reason = _safe_reason(exc)
                _logger.warning("每日简报排序不可用 reason=%s", reason)
                failure = f"provider_{reason}"
            except Exception:
                # 上游异常不能阻止本地发布，也不能将原始异常链写入日志。
                _logger.warning("每日简报排序调用失败")
                failure = "provider_unexpected"
        items = [pool[key] for key in selected]
        seen = set(selected)
        remaining_items = [item for item in candidates if item.id not in seen]
        while remaining_items and len(items) < _ITEM_LIMIT:
            topics = {item.category for item in items}
            index = next((i for i, item in enumerate(remaining_items) if item.category not in topics), 0)
            items.append(remaining_items.pop(index))
        mode: SortingMode = "none"
        if items:
            mode = ("qwen_then_local" if len(selected) < len(items) else "qwen") if selected else "local"
        return _Selection(items, mode, failure or (None if items else "no_material"))

    def _finish(self, db: Session, claim: _Claim, selection: _Selection) -> CollectionResult:
        items = selection.items
        fetched = self._now()
        with db.begin():
            db.execute(text("BEGIN IMMEDIATE"))
            now = self._now()
            brief = _find(db, claim.day)
            reason: Literal["date_changed", "attempt_superseded", "attempt_expired"] | None = None
            if business_local(now).date() != claim.day:
                reason = "date_changed"
            elif (brief is None or brief.attempt_id != claim.attempt_id or brief.status != "collecting"
                  or brief.lease_expires_at is None):
                reason = "attempt_superseded"
            elif now >= brief.lease_expires_at:
                reason = "attempt_expired"
            if reason is not None:
                return CollectionResult(claim.day, reason, selection.sorting_mode, failure_category=reason)
            assert brief is not None
            if items:
                for rank, item in enumerate(items, start=1):
                    db.add(DailyBriefItem(
                        id=str(uuid4()), brief_id=brief.id, category="knowledge", material_id=item.id,
                        title=item.title, summary=item.summary,
                        content=item.content, source_name=item.source_name, source_url=item.source_url,
                        published_at=item.published_at.astimezone(UTC).replace(tzinfo=None) if item.published_at else None,
                        display_order=rank, created_at=now,
                    ))
                db.flush()
                brief.status = "published"
                brief.fetched_at = fetched
                brief.published_at = now
            else:
                brief.status = "failed"
                brief.last_error_code = "insufficient_content"
            brief.attempt_id = brief.lease_expires_at = None
            brief.updated_at = now
        return CollectionResult(
            claim.day, "published" if items else "unavailable", selection.sorting_mode, len(items),
            selection.failure_category,
        )

    def execute(self, db: Session, trigger: Trigger) -> CollectionResult:
        """Report the outcome determined by the claim and publish transactions."""
        claim = self._claim(db, trigger)
        if isinstance(claim, CollectionResult):
            return claim
        return self._finish(db, claim, self._collect(db, claim.day))

    def collect(self, db: Session, trigger: Trigger) -> DailyBriefResource:
        """使用两种来源各自的日名额；未获申领不会调用任何来源。"""
        self.execute(db, trigger)
        return self.read(db)
