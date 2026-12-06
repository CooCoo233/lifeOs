"""Mint an Access JWT only together with the server session it names."""

from hashlib import sha256
from secrets import token_urlsafe
from time import time
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import AuthSession


def issue_access_token(db: Session, user_id: int) -> str:
    """Insert a live auth session and return the Access JWT bound to it."""
    now = int(time())
    session_id = uuid4().hex
    db.add(AuthSession(
        id=session_id,
        user_id=user_id,
        refresh_digest=sha256(token_urlsafe(32).encode()).hexdigest(),
        remember_me=False,
        created_at=now,
        issued_at=now,
        last_activity_at=now,
        expires_at=now + 12 * 3600,
    ))
    db.flush()
    return create_access_token(user_id, session_id=session_id)
