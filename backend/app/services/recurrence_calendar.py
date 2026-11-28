"""Calculate nominal recurrence slots on Shanghai calendar dates."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Literal


Frequency = Literal["daily", "weekly", "monthly", "yearly"]


@dataclass(frozen=True)
class Slot:
    key: str
    day: date | None
    start: date
    end: date


def recurrence_slot(frequency: Frequency, anchor: date, day: date) -> Slot:
    """Find the slot for a date's nominal period, always using the original anchor."""
    year, month = day.year, day.month
    if frequency == "daily":
        return Slot(f"daily:{day.isoformat()}", day, day, day)
    if frequency == "weekly":
        iso_year, week, _ = day.isocalendar()
        monday = day.toordinal() - day.weekday()
        start = date.fromordinal(monday)
        end = date.fromordinal(min(monday + 6, date.max.toordinal()))
        nominal = monday + anchor.weekday()
        actual = date.fromordinal(nominal) if nominal <= date.max.toordinal() else None
        return Slot(f"weekly:{iso_year:04d}-W{week:02d}", actual, start, end)
    if frequency == "yearly":
        actual = date(year, anchor.month, min(anchor.day, monthrange(year, anchor.month)[1]))
        return Slot(f"yearly:{year:04d}", actual, date(year, 1, 1), date(year, 12, 31))
    last = monthrange(year, month)[1]
    return Slot(f"monthly:{year:04d}-{month:02d}", date(year, month, min(anchor.day, last)),
                date(year, month, 1), date(year, month, last))
