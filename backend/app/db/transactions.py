"""SQLite transaction boundaries shared by request and maintenance callers."""

from collections.abc import Iterator
from contextlib import contextmanager
from sqlite3 import SQLITE_BUSY, SQLITE_LOCKED

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


@contextmanager
def immediate_transaction(db: Session, *, reset_read: bool = False) -> Iterator[None]:
    """Acquire the write lock before reading mutable state, then commit or roll back."""
    if reset_read:
        # Callers may discard the authentication read, before doing business writes.
        db.rollback()
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        yield


def begin_read_snapshot(db: Session) -> None:
    """Make multi-query reads consistent under SQLite legacy transaction control."""
    connection = db.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")


def is_sqlite_busy(error: OperationalError) -> bool:
    code = getattr(error.orig, "sqlite_errorcode", 0) or 0
    return (code & 0xFF) in (SQLITE_BUSY, SQLITE_LOCKED)
