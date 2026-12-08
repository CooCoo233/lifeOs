"""Delete authentication sessions only after a week past absolute expiry."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.migrations import MigrationError
from app.db.transactions import immediate_transaction

RETENTION_SECONDS = 7 * 86400
MAX_PRUNE_BATCH = 500


def prune_expired_sessions(db: Session, now: int, limit: int = MAX_PRUNE_BATCH) -> tuple[int, int]:
    """Delete eligible auth_sessions and stale orphan refresh rows.

    A session is eligible only when ``expires_at < now - 7 days``. Revocation
    does not make a session eligible. Refresh rows of a deleted session go with
    it. Refresh rows whose session is already gone are removed only when their
    own ``expires_at`` is past the same cutoff. Returns ``(sessions, refresh rows)``.
    """
    if type(limit) is not int or not 1 <= limit <= MAX_PRUNE_BATCH:
        raise ValueError("清理批次必须在 1 至 500 条之间")
    cutoff = now - RETENTION_SECONDS
    with immediate_transaction(db):
        if db.execute(text("PRAGMA foreign_keys")).scalar_one() != 1:
            raise MigrationError("认证清理连接必须启用 SQLite 外键约束。")
        before_uses = db.execute(text("SELECT count(*) FROM auth_refresh_uses")).scalar_one()
        deleted = db.execute(
            text(
                """DELETE FROM auth_sessions
                   WHERE id IN (
                       SELECT id FROM auth_sessions
                       WHERE expires_at < :cutoff
                       ORDER BY expires_at, id
                       LIMIT :limit
                   )"""
            ),
            {"cutoff": cutoff, "limit": limit},
        )
        db.execute(
            text(
                """DELETE FROM auth_refresh_uses
                   WHERE digest IN (
                       SELECT digest FROM auth_refresh_uses
                       WHERE expires_at < :cutoff
                         AND session_id NOT IN (SELECT id FROM auth_sessions)
                       ORDER BY expires_at, digest
                       LIMIT :limit
                   )"""
            ),
            {"cutoff": cutoff, "limit": limit},
        )
        after_uses = db.execute(text("SELECT count(*) FROM auth_refresh_uses")).scalar_one()
    return int(deleted.rowcount), int(before_uses - after_uses)
