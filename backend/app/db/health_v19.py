"""V19 health daily data and Intervals sync state.

Health rows are owned by a LifeOS user. The upstream API key is global to the
backend process, but stored health data and sync state must never be shared
between accounts. No raw upstream JSON is retained.
"""

from sqlalchemy.engine import Connection

from app.db.core_entities_v10 import _day


TABLES = frozenset({"health_daily", "health_sync_state"})

HEALTH_DAILY_SQL = f"""CREATE TABLE health_daily (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    date TEXT NOT NULL CHECK ({_day("date")}),
    steps INTEGER CHECK (steps IS NULL OR
        (typeof(steps) = 'integer' AND steps BETWEEN 0 AND 1000000)),
    sleep_secs INTEGER CHECK (sleep_secs IS NULL OR
        (typeof(sleep_secs) = 'integer' AND sleep_secs BETWEEN 0 AND 172800)),
    sleep_score REAL CHECK (sleep_score IS NULL OR
        (typeof(sleep_score) IN ('integer', 'real') AND sleep_score BETWEEN 0 AND 100)),
    resting_hr REAL CHECK (resting_hr IS NULL OR
        (typeof(resting_hr) IN ('integer', 'real') AND resting_hr BETWEEN 20 AND 250)),
    avg_sleeping_hr REAL CHECK (avg_sleeping_hr IS NULL OR
        (typeof(avg_sleeping_hr) IN ('integer', 'real')
         AND avg_sleeping_hr BETWEEN 20 AND 250)),
    source TEXT NOT NULL CHECK (source = 'intervals'),
    synced_at DATETIME NOT NULL,
    PRIMARY KEY (user_id, date)
)"""

HEALTH_SYNC_STATE_SQL = f"""CREATE TABLE health_sync_state (
    user_id INTEGER NOT NULL PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
    last_attempt_at DATETIME,
    last_success_at DATETIME,
    last_error TEXT CHECK (last_error IS NULL OR last_error IN
        ('not_configured', 'auth_failed', 'network_error', 'upstream_error',
         'invalid_response')),
    data_through_date TEXT CHECK ({_day("data_through_date", optional=True)}),
    backfill_completed_at DATETIME
)"""

_INDEXES = (
    "CREATE INDEX ix_health_daily_user_date ON health_daily (user_id, date DESC)",
)

_EXPECTED = {
    "health_daily": HEALTH_DAILY_SQL,
    "health_sync_state": HEALTH_SYNC_STATE_SQL,
    **{sql.split(" INDEX ", 1)[1].split()[0]: sql for sql in _INDEXES},
}


def upgrade(connection: Connection) -> None:
    connection.exec_driver_sql(HEALTH_DAILY_SQL)
    connection.exec_driver_sql(HEALTH_SYNC_STATE_SQL)
    for sql in _INDEXES:
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    actual = dict(connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL"
    ).all())
    return all(
        " ".join(actual.get(name, "").split()) == " ".join(sql.split())
        for name, sql in _EXPECTED.items()
    )
