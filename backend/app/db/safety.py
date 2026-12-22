"""Offline SQLite backup and validation, independent of the running application."""

import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from time import monotonic

from sqlalchemy import create_engine

from app.db.core_entities_v10 import CORE_TABLES
from app.db.habit_links_v12 import NEW_TABLES as HABIT_LINK_TABLES
from app.db.history_v14 import NEW_TABLES as HISTORY_TABLES
from app.db.recurrence_v13 import TABLES as RECURRENCE_TABLES
from app.db.migrations import _MIGRATIONS
from app.db.task_entities_v11 import TABLES as TASK_TABLES

ISOLATION_MARKER = 0x4C4F4532
# scripts/dev_isolated.py stamps its profiles with this marker ("LODE").
DEV_ISOLATION_MARKER = 0x4C4F4445


class SafetyError(RuntimeError):
    """A safe diagnostic without SQLite error text or business rows."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code


@contextmanager
def read_database(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        yield db


def _integrity(db: sqlite3.Connection) -> None:
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise SafetyError("integrity_failed", "SQLite 完整性检查失败。")


def backup_database(
    source: Path, destination: Path, *, verify: Callable[[Path], object] | None = None,
) -> None:
    """Copy committed data (including WAL) to a new file, then verify it."""
    if any(path.exists() or path.is_symlink() for path in (
        destination.with_name(destination.name + suffix) for suffix in ("-wal", "-shm", "-journal")
    )):
        raise SafetyError("destination_exists", "输出路径已有 SQLite 日志文件，未修改。")

    busy_since: float | None = None

    def progress(status: int, _remaining: int, _total: int) -> None:
        nonlocal busy_since
        if status not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            busy_since = None
        elif busy_since is None:
            busy_since = monotonic()
        elif monotonic() - busy_since >= 15:
            raise SafetyError("backup_busy", "SQLite 备份持续遇到锁；请确认写入已停止。")

    with read_database(source) as original:
        # Exclusive creation also rejects a source used as its own destination.
        with destination.open("xb"):
            pass
        try:
            with closing(sqlite3.connect(destination)) as backup:
                original.backup(backup, pages=256, progress=progress)
                _integrity(backup)
            if verify is not None:
                verify(destination)
        except BaseException:
            # Only the file reserved by this invocation may be removed.
            destination.unlink(missing_ok=True)
            raise


# Tokenize quoted text before punctuation so literals, SQL comments and nested
# expressions cannot change how CHECK boundaries are identified.
_SQL_TOKEN = re.compile(
    r"--[^\r\n]*|/\*.*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|"
    r"`(?:``|[^`])*`|\[[^\]]*\]|[\w]+|[^\s]", re.DOTALL,
)


def _sql_parts(sql: str) -> list[re.Match[str]]:
    return [part for part in _SQL_TOKEN.finditer(sql) if not part[0].startswith(("--", "/*"))]


def _tokens(parts: list[re.Match[str]]) -> tuple[str, ...]:
    return tuple(part[0] if part[0].startswith("'") else part[0].lower() for part in parts)


def _checks(sql: str) -> dict[tuple[str, ...], str]:
    parts = _sql_parts(sql)
    tokens = _tokens(parts)
    checks = {}
    for i, token in enumerate(tokens[:-1]):
        if token != "check" or tokens[i + 1] != "(":
            continue
        depth = 1
        for j in range(i + 2, len(tokens)):
            depth += (tokens[j] == "(") - (tokens[j] == ")")
            if depth == 0:
                checks[tokens[i + 2:j]] = sql[parts[i + 1].end():parts[j].start()]
                break
    return checks


def _table_sql(db: sqlite3.Connection) -> dict[str, str]:
    return dict(db.execute(
        "SELECT name, sql FROM sqlite_schema WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
    ))


def _objects(db: sqlite3.Connection, table: str, kind: str) -> dict[str, tuple[str, ...]]:
    return {name: _tokens(_sql_parts(sql)) for name, sql in db.execute(
        "SELECT name, sql FROM sqlite_schema WHERE type = ? AND tbl_name = ? AND sql IS NOT NULL",
        (kind, table),
    )}


def _unique_keys(db: sqlite3.Connection, table: str) -> set[tuple]:
    return {
        tuple(db.execute(
            'SELECT name, "desc", coll FROM pragma_index_xinfo(?) WHERE key = 1 ORDER BY seqno', (name,),
        ))
        for name, unique, partial in db.execute(
            'SELECT name, "unique", partial FROM pragma_index_list(?)', (table,),
        )
        if unique and not partial
    }


def _columns(db: sqlite3.Connection, table: str, *, compare_default: bool) -> dict[str, tuple]:
    return {
        name: (kind.upper(), bool(required or (kind.upper() == "INTEGER" and pk == 1)), pk, hidden,
               default if compare_default else None)
        for _, name, kind, required, default, pk, hidden in db.execute("SELECT * FROM pragma_table_xinfo(?)", (table,))
    }


def _foreign_keys(db: sqlite3.Connection, table: str) -> list[tuple]:
    return sorted(tuple(row[1:]) for row in db.execute("SELECT * FROM pragma_foreign_key_list(?)", (table,)))


def _verify_schema(db: sqlite3.Connection, expected: sqlite3.Connection, version: int) -> None:
    tables, reference = _table_sql(db), _table_sql(expected)
    if tables.keys() != reference.keys():
        raise SafetyError("schema_mismatch", "表集合与所选版本不一致。")
    for table, sql in reference.items():
        compare_default = (table in CORE_TABLES or (version >= 11 and table in TASK_TABLES)
                           or (version >= 12 and table in HABIT_LINK_TABLES | {"habit_checkins"})
                           or (version >= 13 and table in RECURRENCE_TABLES)
                           or (version >= 14 and table in HISTORY_TABLES | {"plans", "habits"}))
        actual = _columns(db, table, compare_default=compare_default)
        required = _columns(expected, table, compare_default=compare_default)
        if actual.keys() != required.keys() or any(actual[c][0] != required[c][0] for c in required):
            raise SafetyError("schema_mismatch", f"{table} 的列或类型不符合迁移定义。")
        checks = _checks(sql)
        if (actual != required or _foreign_keys(db, table) != _foreign_keys(expected, table)
                or _checks(tables[table]).keys() != checks.keys()
                or not _unique_keys(expected, table) <= _unique_keys(db, table)):
            raise SafetyError("constraint_mismatch", f"{table} 的主键、非空、外键、CHECK 或 UNIQUE 不符。")
        indexes = _objects(db, table, "index")
        for name, definition in _objects(expected, table, "index").items():
            # The early users schema may use an inline UNIQUE and omit its
            # redundant id index. Username uniqueness was verified above.
            if name in {"ix_users_id", "ix_users_username"} and name not in indexes:
                continue
            if indexes.get(name) != definition:
                raise SafetyError("index_mismatch", f"{table} 的关键索引不符合迁移定义。")
        if _objects(db, table, "trigger") != _objects(expected, table, "trigger"):
            raise SafetyError("constraint_mismatch", f"{table} 的触发器不符合迁移定义。")
        # Use only expressions from the frozen reference DDL, never executable
        # fragments supplied by the input file. A NULL result passes a CHECK.
        if checks:
            predicate = " OR ".join(f"NOT ({expression})" for expression in checks.values())
            if db.execute(f'SELECT 1 FROM "{table}" WHERE {predicate} LIMIT 1').fetchone() is not None:
                raise SafetyError("integrity_failed", f"{table} 含有不符合 CHECK 的记录。")


def _verify_integrity(db: sqlite3.Connection) -> None:
    _integrity(db)
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise SafetyError("foreign_key_violation", "数据库含有外键违规记录。")


def verify_snapshot(db: sqlite3.Connection, version: int, marker: int) -> None:
    """Verify the caller's existing read or write transaction."""
    if version not in _MIGRATIONS:
        raise SafetyError("version_mismatch", "不支持所选 SQLite 版本。")
    _verify_integrity(db)
    if db.execute("PRAGMA user_version").fetchone() != (version,):
        raise SafetyError("version_mismatch", "数据库版本与预期不一致。")
    if db.execute("PRAGMA application_id").fetchone() != (marker,):
        raise SafetyError("marker_mismatch", "数据库标记与预期不一致。")
    reference = create_engine("sqlite://")
    try:
        with reference.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            for target in range(1, version + 1):
                _MIGRATIONS[target](connection)
            _verify_schema(db, connection.connection.driver_connection, version)
    finally:
        reference.dispose()


def verify_database(path: Path, version: int, marker: int = ISOLATION_MARKER) -> None:
    """Check one read snapshot against the frozen DDL of a supported version."""
    with read_database(path) as db:
        db.execute("BEGIN")
        verify_snapshot(db, version, marker)


def verify_upgrade_backup(path: Path) -> None:
    """Validate the version actually captured by the online backup."""
    with read_database(path) as db:
        db.execute("BEGIN")
        version, = db.execute("PRAGMA user_version").fetchone()
        marker, = db.execute("PRAGMA application_id").fetchone()
        if marker not in {0, ISOLATION_MARKER, DEV_ISOLATION_MARKER}:
            raise SafetyError("marker_mismatch", "升级备份的数据库标记不受支持。")
        if version == 0:
            # Unversioned inputs have several supported layouts. Migration 1 checks the layout.
            _verify_integrity(db)
        else:
            verify_snapshot(db, version, marker)
