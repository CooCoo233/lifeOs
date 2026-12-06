from dataclasses import dataclass
from hashlib import sha256
from secrets import token_urlsafe
from threading import Lock
from time import time
from uuid import uuid4

from sqlalchemy import case, select, text, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import AuthRefreshUse, AuthSession, User
from app.schemas.auth import LoginResponse, UserResponse

_HOUR = 3600
_DAY = 24 * _HOUR
_IDLE = {False: 2 * _HOUR, True: 7 * _DAY}
_ABSOLUTE = {False: 12 * _HOUR, True: 30 * _DAY}
_ROTATION_GRACE_SECONDS = 5
_ACTIVITY_INTERVAL_SECONDS = 60


class _StashedRefresh:
    """Recoverable copy of one just-issued refresh cookie. Repr never includes the token."""

    __slots__ = ("session_id", "_token", "expires_at")

    def __init__(self, session_id: str, token: str, expires_at: int) -> None:
        self.session_id = session_id
        self._token = token
        self.expires_at = expires_at

    def __repr__(self) -> str:
        return f"StashedRefresh(session_id={self.session_id!r}, expires_at={self.expires_at})"


class _CurrentRefreshStash:
    """In-memory grace-window copy of the current refresh cookie. Only digests outlive it."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._by_predecessor: dict[str, _StashedRefresh] = {}

    def __repr__(self) -> str:
        return f"_CurrentRefreshStash(entries={len(self._by_predecessor)})"

    def remember(
        self, predecessor_digest: str, session_id: str, token: str, expires_at: int,
    ) -> dict[str, _StashedRefresh]:
        entry = _StashedRefresh(session_id, token, expires_at)
        with self._lock:
            self._purge(now_seconds())
            previous = self._take(session_id)
            self._by_predecessor[predecessor_digest] = entry
            return previous

    def restore(self, session_id: str, previous: dict[str, _StashedRefresh]) -> None:
        with self._lock:
            self._take(session_id)
            self._by_predecessor.update(previous)

    def current_token(self, predecessor_digest: str, session_id: str, now: int) -> str | None:
        with self._lock:
            self._purge(now)
            entry = self._by_predecessor.get(predecessor_digest)
            if entry is None or entry.session_id != session_id or now >= entry.expires_at:
                return None
            return entry._token

    def drop_session(self, session_id: str) -> None:
        with self._lock:
            self._take(session_id)

    def suspend(self, session_id: str) -> dict[str, _StashedRefresh]:
        with self._lock:
            return self._take(session_id)

    def clear(self) -> None:
        with self._lock:
            self._by_predecessor.clear()

    def _take(self, session_id: str) -> dict[str, _StashedRefresh]:
        previous = {digest: item for digest, item in self._by_predecessor.items() if item.session_id == session_id}
        for digest in previous:
            del self._by_predecessor[digest]
        return previous

    def _purge(self, now: int) -> None:
        expired = [digest for digest, item in self._by_predecessor.items() if now >= item.expires_at]
        for digest in expired:
            del self._by_predecessor[digest]


_refresh_stash = _CurrentRefreshStash()


class InvalidSessionError(Exception):
    """会话不可用。"""


class SessionConflictError(Exception):
    """会话已切换，或该摘要不能按宽限期重发当前 Cookie。"""


@dataclass(frozen=True, repr=False)
class SessionGrant:
    response: LoginResponse
    refresh_token: str
    max_age: int | None


def now_seconds() -> int:
    return int(time())


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _current_session(db: Session, digest: str) -> AuthSession | None:
    return db.scalar(select(AuthSession).where(AuthSession.refresh_digest == digest))


def _cookie_session(db: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    digest = _digest(token)
    current = _current_session(db, digest)
    if current is not None:
        return current
    previous = db.get(AuthRefreshUse, digest)
    return db.get(AuthSession, previous.session_id) if previous is not None else None


def _valid(session: AuthSession, now: int) -> bool:
    return (session.revoked_at is None and session.issued_at <= now
            and now < session.expires_at and now < session.last_activity_at + _IDLE[session.remember_me])


def _grant(user: User, session: AuthSession, token: str, now: int) -> SessionGrant:
    return SessionGrant(
        LoginResponse(
            access_token=create_access_token(user.id, session_id=session.id, expires_by=session.expires_at),
            user=UserResponse.from_user(user),
        ),
        token,
        session.expires_at - now if session.remember_me else None,
    )


def open_session(db: Session, user: User, remember_me: bool, previous_token: str | None) -> SessionGrant:
    # SQLite serializes all changes to refresh credentials before reading their state.
    db.execute(text("BEGIN IMMEDIATE"))
    now = now_seconds()
    previous = _cookie_session(db, previous_token)
    revoked_previous_id = None
    if previous is not None and previous.revoked_at is None:
        previous.revoked_at = now
        revoked_previous_id = previous.id
    token = token_urlsafe(32)
    session = AuthSession(
        id=uuid4().hex, user_id=user.id, refresh_digest=_digest(token), remember_me=remember_me,
        created_at=now, issued_at=now, last_activity_at=now, expires_at=now + _ABSOLUTE[remember_me],
    )
    db.add(session)
    result = _grant(user, session, token, now)
    db.commit()
    if revoked_previous_id is not None:
        _refresh_stash.drop_session(revoked_previous_id)
    return result


def _within_grace(used_at: int, now: int) -> bool:
    return now - used_at < _ROTATION_GRACE_SECONDS


def _grace_window_open(db: Session, session: AuthSession, now: int) -> bool:
    if _within_grace(session.issued_at, now):
        return True
    recent = db.scalar(select(AuthRefreshUse.digest).where(
        AuthRefreshUse.session_id == session.id,
        AuthRefreshUse.used_at > now - _ROTATION_GRACE_SECONDS,
    ).limit(1))
    return recent is not None


def _replay_consumed_refresh(db: Session, digest: str, expected_id: str | None, now: int) -> SessionGrant:
    previous = db.get(AuthRefreshUse, digest)
    family = db.get(AuthSession, previous.session_id) if previous is not None else None
    if family is None or previous is None:
        raise InvalidSessionError
    if expected_id is not None and family.id != expected_id:
        raise SessionConflictError
    if not _valid(family, now):
        _refresh_stash.drop_session(family.id)
        raise InvalidSessionError
    direct_predecessor = previous.replaced_by_digest == family.refresh_digest
    if direct_predecessor and _within_grace(previous.used_at, now):
        current = _refresh_stash.current_token(previous.digest, family.id, now)
        if current is not None and _digest(current) == family.refresh_digest:
            user = db.get(User, family.user_id)
            if user is None:
                raise InvalidSessionError
            grant = _grant(user, family, current, now)
            db.rollback()
            return grant
        raise SessionConflictError
    if _grace_window_open(db, family, now):
        raise SessionConflictError
    family.revoked_at = now
    suspended = _refresh_stash.suspend(family.id)
    try:
        db.commit()
    except Exception:
        _refresh_stash.restore(family.id, suspended)
        raise
    raise InvalidSessionError


def refresh_session(db: Session, token: str | None, expected_id: str | None) -> SessionGrant:
    if not token:
        raise InvalidSessionError
    db.execute(text("BEGIN IMMEDIATE"))
    now = now_seconds()
    digest = _digest(token)
    session = _current_session(db, digest)
    if session is None:
        return _replay_consumed_refresh(db, digest, expected_id, now)
    if expected_id is not None and session.id != expected_id:
        raise SessionConflictError
    if not _valid(session, now):
        _refresh_stash.drop_session(session.id)
        raise InvalidSessionError
    user = db.get(User, session.user_id)
    if user is None:
        raise InvalidSessionError

    replacement = token_urlsafe(32)
    replacement_digest = _digest(replacement)
    db.add(AuthRefreshUse(
        digest=digest, session_id=session.id, issued_at=session.issued_at, used_at=now,
        expires_at=session.expires_at, replaced_by_digest=replacement_digest,
    ))
    session.refresh_digest = replacement_digest
    session.issued_at = now
    result = _grant(user, session, replacement, now)
    # The waiter blocked on this write lock must observe the current cookie before COMMIT returns.
    # Set-Cookie is still emitted by the router only after this commit succeeds.
    replaced = _refresh_stash.remember(digest, session.id, replacement, now + _ROTATION_GRACE_SECONDS)
    try:
        db.commit()
    except Exception:
        _refresh_stash.restore(session.id, replaced)
        raise
    return result


def recognizable_bearer_session(db: Session, bearer: tuple[int, str]) -> AuthSession | None:
    """Return the session a verified access token can still log out, without revoking it.

    The row must exist, belong to the token user, and that user must still exist.
    A revoked or expired row stays recognizable so logout can confirm it again.
    """
    user_id, session_id = bearer
    candidate = db.get(AuthSession, session_id)
    if candidate is not None and candidate.user_id == user_id and db.get(User, user_id) is not None:
        return candidate
    return None


@dataclass(frozen=True)
class SessionRevocation:
    already_revoked: bool
    preserve_cookie: bool


def revoke_session(
    db: Session, token: str | None, expected_id: str | None, bearer: tuple[int, str] | None = None,
) -> SessionRevocation:
    """Revoke the verified target without clearing a Cookie for another session."""
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        now = now_seconds()
        current_cookie = _current_session(db, _digest(token)) if token else None
        session = recognizable_bearer_session(db, bearer) if bearer is not None else None
        if session is None and current_cookie is not None:
            if (current_cookie.revoked_at is not None or _valid(current_cookie, now)) and db.get(User, current_cookie.user_id):
                session = current_cookie
        if session is None:
            raise InvalidSessionError

        if expected_id is not None and session.id != expected_id:
            raise SessionConflictError
        cookie_owner = current_cookie or _cookie_session(db, token)
        already_revoked = session.revoked_at is not None
        if not already_revoked:
            session.revoked_at = now
        result = SessionRevocation(already_revoked, cookie_owner is not None and cookie_owner.id != session.id)
        cleared_session_id = session.id
    _refresh_stash.drop_session(cleared_session_id)
    return result


def check_session(db: Session, session_id: str, user_id: int) -> AuthSession:
    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != user_id or not _valid(session, now_seconds()):
        raise InvalidSessionError
    return session


def activity_due(session: AuthSession) -> bool:
    return session.last_activity_at <= now_seconds() - _ACTIVITY_INTERVAL_SECONDS


def record_activity(bind: Engine | Connection, session_id: str, user_id: int) -> None:
    now = now_seconds()
    idle_limit = case((AuthSession.remember_me.is_(True), _IDLE[True]), else_=_IDLE[False])
    with Session(bind) as db, db.begin():
        db.execute(update(AuthSession).where(
            AuthSession.id == session_id, AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now, AuthSession.issued_at <= now,
            AuthSession.last_activity_at + idle_limit > now,
            AuthSession.last_activity_at <= now - _ACTIVITY_INTERVAL_SECONDS,
        ).values(last_activity_at=now))
