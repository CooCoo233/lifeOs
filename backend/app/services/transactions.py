"""Translate a busy SQLite write into an existing API retry response."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.transactions import immediate_transaction, is_sqlite_busy


@contextmanager
def api_write(db: Session, *, busy_detail: str = "习惯数据暂时繁忙，请稍后重试",
              retry_after: str | None = None) -> Iterator[None]:
    """Start the business write after the request's authentication read."""
    try:
        with immediate_transaction(db, reset_read=True):
            yield
    except OperationalError as error:
        if is_sqlite_busy(error):
            headers = {"Retry-After": retry_after} if retry_after else None
            raise HTTPException(503, busy_detail, headers=headers) from None
        raise
