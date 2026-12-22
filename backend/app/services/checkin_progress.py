"""Server-side progress rules for one habit day.

Habit kinds come from ``item_settings`` owned by the same user:
- daily multi: ``habit_type='one_step'``, ``frequency_type='daily'``, ``frequency_value`` 2..3.
  ``value`` is the recorded count for that day.
- continuous: ``habit_type='continuous'``. ``value`` is the recorded amount.
- otherwise one step: ``value`` keeps its stored meaning and does not decide completion.

Partial progress (recorded, below target, not completed) is stored as
``state='expected'`` with ``completed=false``. ``missed`` stays a recorded miss.
"""

from dataclasses import dataclass
from datetime import date
from json import loads
from math import isfinite

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, ItemSettings
from app.schemas.habit import CheckinState


@dataclass(frozen=True)
class HabitProgress:
    kind: str  # one_step | daily_multi | continuous
    target: float | None
    unit: str | None


def habit_progress(db: Session, user_id: int, habit_id: str) -> HabitProgress:
    settings = db.get(ItemSettings, habit_id)
    if settings is None or settings.user_id != user_id or settings.item_kind != "habit":
        return HabitProgress("one_step", 1, None)
    if settings.habit_type == "continuous":
        return HabitProgress("continuous", settings.daily_target, settings.unit)
    if settings.frequency_type == "daily" and settings.frequency_value > 1:
        return HabitProgress("daily_multi", float(settings.frequency_value), None)
    return HabitProgress("one_step", 1, None)


def reject(status: int, code: str, message: str, current: dict | None = None) -> None:
    detail: dict = {"code": code, "message": message}
    if current is not None:
        detail["current"] = current
    raise HTTPException(status, detail)


def validate_progress_value(profile: HabitProgress, value: float | None, current: dict) -> None:
    if value is None:
        return
    if not isfinite(value) or value < 0:
        reject(422, "invalid_value", "数值必须是大于等于 0 的有限数。", current)
    if profile.kind == "daily_multi":
        if float(value) != int(value):
            reject(422, "invalid_count", "每日多次的进度必须是整数次数。", current)
        if profile.target is not None and value > profile.target:
            reject(
                422, "count_exceeds_target",
                f"今日次数不能超过目标 {int(profile.target)} 次，进度未保存。", current,
            )


def previous_amount_before_completion(
    db: Session, user_id: int, habit_id: str, day: date,
) -> float | None:
    """Amount recorded just before the latest transition into completion."""
    events = db.scalars(select(AuditEvent).where(
        AuditEvent.user_id == user_id,
        AuditEvent.subject_kind == "habit",
        AuditEvent.subject_key == habit_id,
        AuditEvent.business_date == day.isoformat(),
        AuditEvent.event_type.in_(("habit.checkin", "habit.cancel")),
    ).order_by(AuditEvent.recorded_at, AuditEvent.id)).all()
    previous = None
    for event in events:
        before = loads(event.before_json) if event.before_json else {}
        after = loads(event.after_json) if event.after_json else {}
        if after.get("completed") is True and before.get("completed") is not True:
            previous = before.get("value")
    return None if previous is None else float(previous)


def resolve_progress(
    db: Session, user_id: int, habit_id: str, day: date, profile: HabitProgress, *,
    completed: bool, completed_sent: bool, state: CheckinState | None,
    value: float | None, value_set: bool,
    current_completed: bool, current_value: float | None, current: dict,
) -> tuple[CheckinState, float | None, bool]:
    """Return (target state, value, value_set) after applying progress rules."""
    if profile.kind == "one_step" or (state in ("skipped", "missed", "expected") and not value_set):
        target: CheckinState = state or ("actual" if completed else "missed")
        return target, value, value_set

    if value_set:
        validate_progress_value(profile, value, current)
        recorded = 0.0 if value is None else float(value)
        reached = profile.target is not None and recorded >= profile.target
        if profile.kind == "daily_multi":
            if completed_sent and completed and not reached:
                reject(422, "count_below_target", "每日多次只有达到目标次数才算完成。", current)
            if completed_sent and not completed and reached:
                reject(422, "count_reaches_target", "每日多次达到目标次数时不能标为未完成。", current)
            if state == "actual" and not reached:
                reject(422, "count_below_target", "每日多次只有达到目标次数才算完成。", current)
            return ("actual" if reached else "expected"), recorded, True
        # continuous exact edit: completion follows the amount and the daily target.
        if profile.target is None:
            if state is not None:
                return state, recorded, True
            return ("actual" if completed else "expected"), recorded, True
        if completed_sent and completed and not reached:
            reject(422, "amount_below_target", "持续量未达到每日目标，不能标为完成。", current)
        if completed_sent and not completed and reached:
            reject(422, "amount_reaches_target", "持续量已达到每日目标，不能标为未完成。", current)
        return ("actual" if reached else "expected"), recorded, True

    if profile.kind == "daily_multi":
        target_count = int(profile.target or 1)
        if completed:
            return "actual", float(target_count), True
        if current_completed:
            base = target_count if current_value is None else int(current_value)
            nxt = max(base - 1, 0)
        else:
            nxt = 0 if current_value is None else int(current_value)
        return "expected", float(nxt), True

    # continuous boolean toggle
    if completed:
        stored = 0.0 if current_value is None else float(current_value)
        recorded = stored if profile.target is None else max(stored, float(profile.target))
        return "actual", recorded, True
    previous = previous_amount_before_completion(db, user_id, habit_id, day)
    if previous is not None and previous > 0 and (profile.target is None or previous < profile.target):
        return "expected", previous, True
    return "expected", 0.0, True
