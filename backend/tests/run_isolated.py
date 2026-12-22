"""Run the existing unittest suite with SQLite connections confined to a temporary directory."""

import _sqlite3
import argparse
import os
import sqlite3
import sys
import tempfile
import unittest
from contextvars import ContextVar
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit
from urllib.request import url2pathname


_CONNECT = sqlite3.connect
_MANAGED_OPEN = ContextVar("managed_sqlite_open", default=False)
APPLICATION_ID = 0x4C4F4532


def verify_fixture(engine: Any, path: Path) -> None:
    """Verify the opened SQLite file rather than relying on the configured URL."""
    from app.db.migrations import CURRENT_VERSION

    if not engine.url.database or Path(engine.url.database).resolve() != path:
        raise RuntimeError("Unexpected isolated fixture engine URL.")
    with engine.connect() as connection:
        databases = {name: filename for _, name, filename in connection.exec_driver_sql("PRAGMA database_list")}
        if (set(databases) - {"main", "temp"} or databases.get("temp")
            or not databases.get("main") or Path(databases["main"]).resolve() != path):
            raise RuntimeError("Unexpected isolated SQLite database path.")
        marker = connection.exec_driver_sql("PRAGMA application_id").scalar_one()
        version = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
        if (marker, version) != (APPLICATION_ID, CURRENT_VERSION):
            raise RuntimeError(f"Expected a marked isolated SQLite v{CURRENT_VERSION} fixture.")


def prepare_fixture(engine: Any, path: Path) -> None:
    """Initialize a fresh marked file through the audited connection guard."""
    from app.db.migrations import migrate

    if not engine.url.database or Path(engine.url.database).resolve() != path:
        raise RuntimeError("Refusing to initialize an unexpected fixture path.")
    with engine.begin() as connection:
        # Connection attempts outside the runner root fail before SQLite opens a file.
        connection.exec_driver_sql(f"PRAGMA application_id = {APPLICATION_ID}")
    migrate(engine)
    verify_fixture(engine, path)


class CountingResult(unittest.TextTestResult):
    """Track successes directly, including when failures occur outside a test method."""

    passed = 0

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        self.passed += 1


def check_database(database: str, root: Path) -> None:
    if database == ":memory:":
        return
    if database.startswith("file:"):
        uri = urlsplit(database)
        options = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True)
        if uri.netloc or options not in ([], [("mode", "ro")], [("mode", "rw")], [("mode", "rwc")]):
            raise RuntimeError("SQLite URI authorities and nonstandard options are disabled in isolated tests.")
        database = url2pathname(uri.path)

    target = Path(database).resolve()
    if not target.is_relative_to(root) or (target.exists() and target.stat().st_nlink != 1):
        raise RuntimeError("SQLite connection refused: target is outside the isolated test directory or is hard-linked.")


def guard_sqlite(event: str, args: tuple[Any, ...], root: Path) -> None:
    """Refuse unmanaged constructors and validate paths before SQLite opens them."""
    if event != "sqlite3.connect":
        return
    if not _MANAGED_OPEN.get():
        raise RuntimeError("SQLite connections must use the isolated sqlite3.connect entry point.")
    _MANAGED_OPEN.set(False)
    check_database(os.fsdecode(args[0]), root)


def authorize_sqlite(action: int, name: str | None, *_: Any) -> int:
    """Deny SQL operations that can open or redirect to other files."""
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and (name or "").lower() in {"temp_store_directory", "data_store_directory"}:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def isolated_connect(database: str | bytes | os.PathLike[str], *args: Any, **kwargs: Any) -> sqlite3.Connection:
    """Install the authorizer before returning a connection to the caller."""
    factory = kwargs.get("factory", args[4] if len(args) > 4 else sqlite3.Connection)
    if factory is not sqlite3.Connection:
        raise RuntimeError("Custom SQLite connection factories are disabled in isolated tests.")
    uri = kwargs.get("uri", args[6] if len(args) > 6 else False)
    if os.fsdecode(database).startswith("file:") and not uri:
        raise RuntimeError("SQLite file URIs require uri=True in isolated tests.")
    token = _MANAGED_OPEN.set(True)
    try:
        connection = _CONNECT(database, *args, **kwargs)
    finally:
        _MANAGED_OPEN.reset(token)
    try:
        connection.set_authorizer(authorize_sqlite)
    except BaseException:
        connection.close()
        raise
    return connection


def main() -> int:
    """Select test modules or methods, or discover the entire backend suite."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tests", nargs="*", help="Module or module.TestCase.test_method; omit to run all.")
    parser.add_argument(
        "--failfast",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Stop after the first failure (default: true). Use --no-failfast for full acceptance.",
    )
    args = parser.parse_args()
    tests_dir = Path(__file__).resolve().parent
    backend = tests_dir.parent
    if Path.cwd().resolve() != backend:
        parser.error("Run from the backend directory.")

    sys.path.insert(0, str(backend))
    loader = unittest.TestLoader()
    with tempfile.TemporaryDirectory(prefix="lifeos-unittest-") as directory:
        root = Path(directory).resolve()
        sys.addaudithook(lambda event, values: guard_sqlite(event, values, root))
        with (
            patch.object(sqlite3, "connect", isolated_connect),
            patch.object(sqlite3.dbapi2, "connect", isolated_connect),
            patch.object(_sqlite3, "connect", isolated_connect),
            patch.object(tempfile, "tempdir", str(root)),
            patch.dict(os.environ, DATABASE_URL=f"sqlite:///{(root / 'default.sqlite').as_posix()}"),
            ExitStack() as cleanup,
        ):
            from app.db.database import engine
            from app.db.migrations import CURRENT_VERSION

            cleanup.callback(engine.dispose)
            fixture = root / "default.sqlite"
            prepare_fixture(engine, fixture)
            print(f"Isolated SQLite fixture: {fixture}; version: {CURRENT_VERSION}; marker: 0x{APPLICATION_ID:X}",
                  flush=True)
            suite = loader.loadTestsFromNames(args.tests) if args.tests else loader.discover(str(tests_dir))
            collected = suite.countTestCases()
            if collected == 0:
                parser.error("No tests selected.")
            result = unittest.TextTestRunner(
                verbosity=2, failfast=args.failfast, resultclass=CountingResult,
            ).run(suite)
            failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
            skipped = len(result.skipped)
            print(
                f"collected: {collected}; executed: {result.testsRun}; passed: {result.passed}; "
                f"failed: {failed}; skipped: {skipped}; "
                f"expectedFailures: {len(result.expectedFailures)}; failfast: {args.failfast}"
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
