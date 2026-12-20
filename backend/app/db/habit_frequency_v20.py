"""V20 habit frequency and habit type on ``item_settings``.

Frequency semantics (2026-12-20 simulator design):
- ``daily``    value = times per day, 1..3
- ``weekly``   value = times per week, 1..20
- ``monthly``  value = times per month, 1..31
- ``interval`` value = every N days, 2..30 stored; N=1 is normalised to
  ``daily``/1 by the API layer, so a stored ``interval``/1 row is invalid.

``habit_type`` is ``one_step`` (一步到位, done/not-done) or ``continuous``
(持续量, amount accumulates toward ``daily_target``). Existing rows default
to ``one_step``; the one cautious inference is ``daily_target > 1`` without
the ``multi`` flag -> ``continuous`` (an amount target such as 20 pages).
``multi`` rows keep ``one_step`` because their target counts repetitions.
The inference is a heuristic only: clients can overwrite it through the
settings PUT, and no check-in history is rewritten.
"""

from sqlalchemy.engine import Connection

from app.db import simulator_sync_v18

TABLES = frozenset()

COLUMNS = (
    "frequency_type TEXT NOT NULL DEFAULT 'daily' "
    "CHECK (frequency_type IN ('daily', 'weekly', 'monthly', 'interval'))",
    "frequency_value INTEGER NOT NULL DEFAULT 1 CHECK (typeof(frequency_value) = 'integer' AND ("
    "(frequency_type = 'daily' AND frequency_value BETWEEN 1 AND 3) OR "
    "(frequency_type = 'weekly' AND frequency_value BETWEEN 1 AND 20) OR "
    "(frequency_type = 'monthly' AND frequency_value BETWEEN 1 AND 31) OR "
    "(frequency_type = 'interval' AND frequency_value BETWEEN 2 AND 30)))",
    "habit_type TEXT NOT NULL DEFAULT 'one_step' "
    "CHECK (habit_type IN ('one_step', 'continuous'))",
)

# Expected item_settings SQL after the ADD COLUMN splices (see v18 module).
ITEM_SETTINGS_SQL = simulator_sync_v18._spliced(
    simulator_sync_v18.ITEM_SETTINGS_SQL, ",\n    UNIQUE (item_id, user_id)", COLUMNS,
)


def upgrade(connection: Connection) -> None:
    for column in COLUMNS:
        connection.exec_driver_sql(f"ALTER TABLE item_settings ADD COLUMN {column}")
    connection.exec_driver_sql(
        "UPDATE item_settings SET habit_type = 'continuous' "
        "WHERE daily_target IS NOT NULL AND daily_target > 1 AND multi = 0"
    )


def validate(connection: Connection) -> bool:
    actual = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = 'item_settings'"
    ).scalar_one_or_none()
    return actual is not None and " ".join(actual.split()) == " ".join(ITEM_SETTINGS_SQL.split())
