"""V18 simulator sync: item settings, check-in states and cumulative thresholds.

Design notes (honest limits):
- ``item_settings.goal_id`` / ``longterm_id`` are *logical* foreign keys only.
  An item may be a habit, a legacy daily plan or a task, and settings must
  survive a settings-level kind conversion, so no single parent table can be
  referenced. The service layer validates ownership of both ids on write.
- ``threshold_since`` is one column beyond the original column list: the
  simulator's ``includeHistory=false`` means "count from the day the
  threshold was first saved" (``SyncThreshold.since``), which is meaningless
  without a stored start date.
- Check-in ``completed`` stays the projection of the source rows and of
  ``state``: ``completed = 1`` exactly when ``state = 'actual'``. Existing
  cancelled rows (``completed = 0``) therefore backfill to ``'missed'``, not
  ``'actual'``; only completed rows backfill to ``'actual'`` (the column
  default), otherwise cancelled check-ins would be counted as actual.
"""

from sqlalchemy.engine import Connection

from app.db import core_entities_v10, habit_links_v12, portability_v17
from app.db.core_entities_v10 import _day


TABLES = frozenset({"item_settings"})

# Frozen DDL for the new table; later ORM changes must not alter v18.
ITEM_SETTINGS_SQL = f"""CREATE TABLE item_settings (
    item_id TEXT NOT NULL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    item_kind TEXT NOT NULL CHECK (item_kind IN ('habit', 'plan', 'task')),
    expectation_kind TEXT NOT NULL DEFAULT 'manual'
        CHECK (expectation_kind IN ('manual', 'long', 'staged')),
    expectation_from TEXT CHECK ({_day("expectation_from", optional=True)}),
    expectation_until TEXT CHECK ({_day("expectation_until", optional=True)}),
    daily_target REAL CHECK (daily_target IS NULL OR
        (typeof(daily_target) IN ('integer', 'real') AND daily_target > 0)),
    unit TEXT CHECK (unit IS NULL OR (length(trim(unit)) BETWEEN 1 AND 20 AND instr(unit, char(0)) = 0)),
    multi INTEGER NOT NULL DEFAULT 0 CHECK (multi IN (0, 1)),
    goal_id TEXT,
    longterm_id TEXT,
    updated_at DATETIME,
    UNIQUE (item_id, user_id),
    CHECK (expectation_until IS NULL OR expectation_from IS NULL
        OR expectation_until >= expectation_from),
    CHECK ((expectation_kind = 'manual' AND expectation_from IS NULL AND expectation_until IS NULL)
        OR (expectation_kind = 'long' AND expectation_until IS NULL)
        OR (expectation_kind = 'staged' AND expectation_until IS NOT NULL))
)"""
_INDEXES = (
    "CREATE INDEX ix_item_settings_user_kind ON item_settings (user_id, item_kind)",
)

# Columns appended with ALTER TABLE ... ADD COLUMN. SQLite inserts each new
# column immediately before the first table constraint, in ADD order, so the
# expected table SQL below is the frozen base SQL with these definitions
# spliced in at that point (whitespace-normalised comparison, as elsewhere).
CHECKIN_COLUMNS = (
    "state TEXT NOT NULL DEFAULT 'actual' "
    "CHECK (state IN ('actual', 'expected', 'missed', 'skipped'))",
    "value REAL CHECK (value IS NULL OR (typeof(value) IN ('integer', 'real') AND value >= 0))",
)
THRESHOLD_COLUMNS = (
    "threshold_kind TEXT CHECK (threshold_kind IS NULL OR threshold_kind IN ('count', 'sum'))",
    "threshold_value REAL CHECK (threshold_value IS NULL OR "
    "(typeof(threshold_value) IN ('integer', 'real') AND threshold_value > 0))",
    "threshold_unit TEXT CHECK (threshold_unit IS NULL OR "
    "(length(trim(threshold_unit)) BETWEEN 1 AND 20 AND instr(threshold_unit, char(0)) = 0))",
    "threshold_sources TEXT CHECK (threshold_sources IS NULL OR "
    "(json_valid(threshold_sources) AND json_type(threshold_sources) = 'array'))",
    "threshold_since TEXT CHECK (" + _day("threshold_since", optional=True) + ")",
    "include_history INTEGER NOT NULL DEFAULT 0 CHECK (include_history IN (0, 1))",
    "manual_done INTEGER NOT NULL DEFAULT 0 CHECK (manual_done IN (0, 1))",
)


def _spliced(base_sql: str, marker: str, columns: tuple[str, ...]) -> str:
    """Expected SQL after ADD COLUMN splices definitions before ``marker``."""
    head, separator, tail = base_sql.partition(marker)
    if not separator:
        raise RuntimeError(f"frozen DDL marker missing: {marker!r}")
    return head + ", " + ", ".join(columns) + separator + tail


CHECKIN_SQL = _spliced(
    habit_links_v12.CHECKIN_SQL, ",\n    PRIMARY KEY (habit_id, checkin_date)", CHECKIN_COLUMNS,
)
MILESTONES_SQL = _spliced(
    core_entities_v10._TABLES["milestones"], ",\n    UNIQUE (id, user_id)", THRESHOLD_COLUMNS,
)
PLAN_PHASES_SQL = _spliced(
    core_entities_v10._TABLES["plan_phases"], ",\n    UNIQUE (id, user_id)", THRESHOLD_COLUMNS,
)

# Merged overrides for the older strict validators: v17 trigger overrides plus
# the three tables whose SQL legitimately changed in v18. Core validation
# accepts table overrides through the same mapping; history validation takes
# them through its ``table_overrides`` parameter.
OVERRIDES = {
    **portability_v17.OVERRIDES,
    "milestones": MILESTONES_SQL,
    "plan_phases": PLAN_PHASES_SQL,
}
TABLE_OVERRIDES = {"habit_checkins": CHECKIN_SQL}

_EXPECTED = {
    "item_settings": ITEM_SETTINGS_SQL,
    "habit_checkins": CHECKIN_SQL,
    "milestones": MILESTONES_SQL,
    "plan_phases": PLAN_PHASES_SQL,
    **{sql.split(" INDEX ", 1)[1].split()[0]: sql for sql in _INDEXES},
}


def upgrade(connection: Connection) -> None:
    connection.exec_driver_sql(ITEM_SETTINGS_SQL)
    for sql in _INDEXES:
        connection.exec_driver_sql(sql)
    for column in CHECKIN_COLUMNS:
        connection.exec_driver_sql(f"ALTER TABLE habit_checkins ADD COLUMN {column}")
    # Cancelled rows are misses, not actual completions (see module docstring).
    connection.exec_driver_sql(
        "UPDATE habit_checkins SET state = 'missed' WHERE completed = 0"
    )
    for table in ("milestones", "plan_phases"):
        for column in THRESHOLD_COLUMNS:
            connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column}")


def validate(
    connection: Connection, *, item_settings_sql: str | None = None, checkin_sql: str | None = None,
) -> bool:
    expected = dict(_EXPECTED)
    if item_settings_sql is not None:  # v20+ appended frequency/type columns
        expected["item_settings"] = item_settings_sql
    if checkin_sql is not None:  # v22 appended the check-in revision
        expected["habit_checkins"] = checkin_sql
    actual = dict(connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL"
    ).all())
    return all(
        " ".join(actual.get(name, "").split()) == " ".join(sql.split())
        for name, sql in expected.items()
    )
