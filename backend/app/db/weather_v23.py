"""V23 per-account weather city settings."""

from sqlalchemy.engine import Connection

TABLES = frozenset({"weather_settings"})

SQL = """CREATE TABLE weather_settings (
    user_id INTEGER NOT NULL PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL,
    city_name VARCHAR(60),
    admin1 VARCHAR(60),
    admin2 VARCHAR(60),
    latitude FLOAT,
    longitude FLOAT,
    timezone VARCHAR(40) NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT ck_weather_enabled CHECK (enabled IN (0, 1)),
    CONSTRAINT ck_weather_lat CHECK (latitude IS NULL OR (latitude >= -90 AND latitude <= 90)),
    CONSTRAINT ck_weather_lon CHECK (longitude IS NULL OR (longitude >= -180 AND longitude <= 180))
)"""


def upgrade(connection: Connection) -> None:
    connection.exec_driver_sql(SQL)


def validate(connection: Connection) -> bool:
    actual = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = 'weather_settings'"
    ).scalar_one_or_none()
    return actual is not None and " ".join(actual.split()) == " ".join(SQL.split())
