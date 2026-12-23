"""V22 check-in revision for optimistic concurrency.

``habit_checkins.revision`` is a positive integer. Existing rows start at 1.
A newly inserted row starts at 1. Only a real business change increments it.
"""

from sqlalchemy.engine import Connection

from app.db import simulator_sync_v18

TABLES = frozenset()

REVISION_COLUMN = (
    "revision INTEGER NOT NULL DEFAULT 1 "
    "CHECK (typeof(revision) = 'integer' AND revision >= 1)"
)

CHECKIN_SQL = simulator_sync_v18._spliced(
    simulator_sync_v18.CHECKIN_SQL, ",\n    PRIMARY KEY (habit_id, checkin_date)", (REVISION_COLUMN,),
)


def upgrade(connection: Connection) -> None:
    connection.exec_driver_sql(f"ALTER TABLE habit_checkins ADD COLUMN {REVISION_COLUMN}")


def validate(connection: Connection) -> bool:
    actual = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = 'habit_checkins'"
    ).scalar_one_or_none()
    return actual is not None and " ".join(actual.split()) == " ".join(CHECKIN_SQL.split())
