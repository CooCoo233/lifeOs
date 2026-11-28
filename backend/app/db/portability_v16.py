"""Add owner-scoped import identity and enforce protection for imported deletions."""

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.db.core_entities_v10 import _trigger
from app.db.history_v14 import ENTITY_TABLES

RETENTION_US = 30 * 24 * 60 * 60 * 1_000_000
_KINDS = {**ENTITY_TABLES, "categories": "category"}
_CLOCK_US = """(CAST(strftime('%s','now') AS INTEGER)*1000000+
                 CAST(substr(strftime('%f','now'),4,3) AS INTEGER)*1000)"""
AUDIT_COLUMN = "import_id TEXT REFERENCES data_import_batches(id) ON DELETE RESTRICT"

_TABLES = (
    """CREATE TABLE data_import_batches (
        id TEXT NOT NULL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        operation_id TEXT NOT NULL,
        preview_id TEXT NOT NULL,
        file_sha256 TEXT NOT NULL CHECK(length(file_sha256)=64 AND file_sha256 NOT GLOB '*[^0-9a-f]*'),
        data_sha256 TEXT NOT NULL CHECK(length(data_sha256)=64 AND data_sha256 NOT GLOB '*[^0-9a-f]*'),
        format_version INTEGER NOT NULL CHECK(format_version=1),
        committed_at INTEGER NOT NULL CHECK(typeof(committed_at)='integer'),
        coverage_started_at INTEGER NOT NULL CHECK(typeof(coverage_started_at)='integer'),
        result_json TEXT NOT NULL CHECK(json_valid(result_json) AND json_type(result_json)='object'),
        UNIQUE(id,user_id), UNIQUE(user_id,operation_id), UNIQUE(user_id,format_version,data_sha256)
    )""",
    """CREATE TABLE data_import_keys (
        import_id TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        namespace TEXT NOT NULL,
        kind TEXT NOT NULL,
        source_key TEXT NOT NULL,
        target_key TEXT NOT NULL,
        protected_revision INTEGER,
        protected_until INTEGER,
        PRIMARY KEY(import_id,namespace,kind,source_key),
        FOREIGN KEY(import_id,user_id) REFERENCES data_import_batches(id,user_id) ON DELETE RESTRICT,
        CHECK((protected_revision IS NULL AND protected_until IS NULL) OR
              (typeof(protected_revision)='integer' AND protected_revision>0 AND typeof(protected_until)='integer'))
    )""",
)
TABLES = frozenset(sql.split()[2] for sql in _TABLES)
_INDEXES = (
    "CREATE INDEX ix_import_keys_target ON data_import_keys(user_id,kind,target_key,protected_revision)",
    "CREATE INDEX ix_audit_import ON audit_events(import_id) WHERE import_id IS NOT NULL",
)
_TRIGGERS = (
    _trigger("v16_audit_import_owner", "audit_events", "INSERT",
             """NEW.import_id IS NOT NULL AND NOT EXISTS (
                 SELECT 1 FROM data_import_batches b WHERE b.id=NEW.import_id AND b.user_id=NEW.user_id
             )""", "import audit owner mismatch"),
    *(_trigger(f"v16_{table}_{op.lower()}", table, op, "1", "immutable import evidence")
      for table in sorted(TABLES) for op in ("UPDATE", "DELETE")),
    _trigger("v16_import_keys_minimum_retention", "data_import_keys", "INSERT",
             f"""NEW.protected_until IS NOT NULL AND NEW.protected_until < (
                 SELECT committed_at + {RETENTION_US} FROM data_import_batches b
                 WHERE b.id=NEW.import_id AND b.user_id=NEW.user_id
             )""", "invalid import protection interval"),
    *(_trigger(f"v16_{table}_import_retention", table, "DELETE",
               f"""EXISTS (SELECT 1 FROM data_import_keys k
                       WHERE k.user_id=OLD.user_id AND k.kind='{kind}' AND k.target_key=OLD.id
                         AND k.protected_revision=OLD.revision AND k.protected_until > {_CLOCK_US})""",
               "import retention period")
      for table, kind in _KINDS.items()),
)


def upgrade(connection: Connection) -> None:
    for sql in _TABLES:
        connection.exec_driver_sql(sql)
    connection.exec_driver_sql(f"ALTER TABLE audit_events ADD COLUMN {AUDIT_COLUMN}")
    for sql in (*_INDEXES, *_TRIGGERS):
        connection.exec_driver_sql(sql)


def validate(connection: Connection) -> bool:
    actual = dict(connection.exec_driver_sql("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL").all())
    items = (
        *((sql.split()[2], sql) for sql in _INDEXES),
        *((sql.split()[2], sql) for sql in (*_TABLES, *_TRIGGERS)),
    )
    return all(" ".join(actual.get(name, "").split()) == " ".join(sql.split()) for name, sql in items)


def is_imported_event(db: Session, event_id: str) -> bool:
    """Historical migration rehearsals can invoke the original commands on older schemas."""
    if db.scalar(text("PRAGMA user_version")) < 16:
        return False
    return db.scalar(text("SELECT import_id FROM audit_events WHERE id=:id"), {"id": event_id}) is not None
