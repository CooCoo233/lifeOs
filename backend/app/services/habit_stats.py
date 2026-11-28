"""Build live daily obligations and flexible weekly segments from one timeline."""

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.transactions import begin_read_snapshot
from app.models import Habit, HabitCheckin
from app.schemas.habit import (
    DailyHabitItem, DailyHabitStats, HabitCompletion, HabitRangeStats, RuleResponse, WeeklyHabitProgress,
)
from app.services.habit_rules import owner_timelines, restored_on, rule_on

MAX_STATS_DAYS = 395
_STREAK_LIMIT = 365


def completion(done: int, total: int) -> HabitCompletion:
    return HabitCompletion(done=done, total=total, rate=(200 * done + total) // (2 * total) if total else None)


def _checks(db: Session, user_id: int, start: date, end: date) -> dict[str, set[date]]:
    result: dict[str, set[date]] = defaultdict(set)
    for habit_id, day in db.execute(
        select(HabitCheckin.habit_id, HabitCheckin.checkin_date).join(Habit).where(
            Habit.user_id == user_id, HabitCheckin.completed.is_(True), HabitCheckin.checkin_date.between(start, end),
        )
    ):
        result[habit_id].add(day)
    return result


def daily_stats(db: Session, user_id: int, start: date, end: date) -> HabitRangeStats:
    begin_read_snapshot(db)
    first = start.toordinal()
    timelines = owner_timelines(db, user_id, through=end)
    restored = restored_on(db, user_id)
    completed = _checks(db, user_id, date.fromordinal(max(1, first - _STREAK_LIMIT + 1)), end)
    days = []
    for ordinal in range(first, end.toordinal() + 1):
        day = date.fromordinal(ordinal)
        items = []
        for habit, rules in timelines:
            if day < restored.get(habit.id, date.min):
                continue
            rule = rule_on(rules, day)
            if rule is None or rule.status != "active" or rule.frequency_kind != "daily":
                continue
            streak = 0
            done = completed.get(habit.id, set())
            for point in range(ordinal, max(0, ordinal - _STREAK_LIMIT), -1):
                check_day = date.fromordinal(point)
                if check_day not in done:
                    break
                prior = rule_on(rules, check_day)
                if prior is None or prior.status != "active" or prior.frequency_kind != "daily":
                    break
                streak += 1
            items.append(DailyHabitItem(
                habit_id=habit.id, created_at_date=habit.created_on, rule=RuleResponse.model_validate(rule),
                completed=streak > 0, streak=streak,
            ))
        days.append(DailyHabitStats(date=day, items=items,
                                    completion=completion(sum(item.completed for item in items), len(items))))
    return HabitRangeStats(days=days, completion=completion(
        sum(day.completion.done for day in days), sum(day.completion.total for day in days),
    ))


def weekly_progress(db: Session, user_id: int, start: date, end: date) -> list[WeeklyHabitProgress]:
    begin_read_snapshot(db)
    first = start.toordinal() - start.weekday()
    last = end.toordinal() - end.weekday()
    max_day = date.max.toordinal()
    timelines = owner_timelines(db, user_id, through=date.fromordinal(min(last + 6, max_day)))
    restored = restored_on(db, user_id)
    completed = _checks(db, user_id, date.fromordinal(first), date.fromordinal(min(last + 6, max_day)))
    result = []
    for monday in range(first, last + 1, 7):
        sunday = min(monday + 6, max_day)
        for habit, rules in timelines:
            for index, rule in enumerate(rules):
                if rule.status != "active" or rule.frequency_kind != "weekly":
                    continue
                effective = rule.effective_from.toordinal()
                next_rule = rules[index + 1].effective_from.toordinal() if index + 1 < len(rules) else max_day + 1
                lower = max(monday, effective, restored.get(habit.id, date.min).toordinal())
                upper = min(sunday, next_rule - 1)
                if lower > upper:
                    continue
                dates = sorted(day for day in completed.get(habit.id, ()) if lower <= day.toordinal() <= upper)
                target = rule.weekly_target
                assert target is not None  # guaranteed by v9 CHECK
                result.append(WeeklyHabitProgress(
                    habit_id=habit.id, week_start=date.fromordinal(monday), start_date=date.fromordinal(lower),
                    end_date=date.fromordinal(upper), partial=lower != monday or upper != sunday,
                    rule_changed=(index > 0 and monday < effective <= sunday) or monday < next_rule <= sunday,
                    rule=RuleResponse.model_validate(rule), target=target, done=min(len(dates), target),
                    completed_dates=dates,
                ))
    return result
