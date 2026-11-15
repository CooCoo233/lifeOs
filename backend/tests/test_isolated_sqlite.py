"""Regression tests for the protections installed by tests/run_isolated.py."""

import _sqlite3
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import chdir, closing
from hashlib import sha256
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.exc import DatabaseError


class IsolatedSQLiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(os.environ.get("DATABASE_URL"), f"sqlite:///{(self.root / 'default.sqlite').as_posix()}")
        inside = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(inside.cleanup)
        self.inside = Path(inside.name)
        outside = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(outside.cleanup)
        self.outside = Path(outside.name) / "sample.sqlite"
        sample = self.inside / "original.sqlite"
        with closing(sqlite3.connect(sample)) as connection, connection:
            connection.execute("CREATE TABLE marker (value TEXT NOT NULL)")
            connection.execute("INSERT INTO marker VALUES ('isolation-sample')")
        shutil.copyfile(sample, self.outside)
        self.digest = sha256(self.outside.read_bytes()).digest()

    def assert_sample_intact(self) -> None:
        self.assertEqual(sha256(self.outside.read_bytes()).digest(), self.digest)
        copy = self.inside / "copy.sqlite"
        shutil.copyfile(self.outside, copy)
        with closing(sqlite3.connect(copy)) as connection:
            self.assertEqual(connection.execute("SELECT value FROM marker").fetchall(), [("isolation-sample",)])

    def assert_attach_denied(self, connection: sqlite3.Connection) -> None:
        with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized|authorization denied"):
            connection.execute("ATTACH DATABASE ? AS external", (str(self.outside),))
            connection.execute("SELECT value FROM external.marker").fetchall()
        self.assert_sample_intact()

    def test_outside_absolute_path_is_denied(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "outside the isolated test directory"):
            sqlite3.connect(self.outside)

    def test_outside_relative_traversal_is_denied(self) -> None:
        with chdir(self.root), self.assertRaisesRegex(RuntimeError, "outside the isolated test directory"):
            sqlite3.connect(Path("..") / self.outside.parent.name / self.outside.name)

    def test_outside_read_only_file_uri_is_denied(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "outside the isolated test directory"):
            sqlite3.connect(self.outside.as_uri() + "?mode=ro", uri=True)

    def test_ambiguous_file_uris_are_denied(self) -> None:
        uri = (self.inside / "test.sqlite").as_uri()
        with self.assertRaisesRegex(RuntimeError, "require uri=True"):
            sqlite3.connect(uri)
        with self.assertRaisesRegex(RuntimeError, "nonstandard options"):
            sqlite3.connect(uri + "?vfs=invalid", uri=True)

    def test_hard_link_inside_is_denied(self) -> None:
        alias = self.inside / "linked.sqlite"
        alias.hardlink_to(self.outside)
        with self.assertRaisesRegex(RuntimeError, "hard-linked"):
            sqlite3.connect(alias)

    def test_link_resolving_outside_is_denied(self) -> None:
        alias = self.inside / "symlink.sqlite"
        try:
            alias.symlink_to(self.outside)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                raise
            from _winapi import CreateJunction

            # Windows can create a junction without the file symlink privilege.
            junction = self.inside / "outside-junction"
            CreateJunction(str(self.outside.parent), str(junction))
            self.addCleanup(junction.rmdir)
            alias = junction / self.outside.name
        with self.assertRaisesRegex(RuntimeError, "outside the isolated test directory"):
            sqlite3.connect(alias)

    def test_memory_connection_cannot_attach(self) -> None:
        with closing(sqlite3.connect(":memory:")) as connection:
            self.assert_attach_denied(connection)

    def test_file_connection_cannot_attach(self) -> None:
        with closing(sqlite3.connect(self.inside / "test.sqlite")) as connection:
            self.assert_attach_denied(connection)

    def test_dbapi_aliases_cannot_attach(self) -> None:
        for connect in (sqlite3.dbapi2.connect, _sqlite3.connect):
            with self.subTest(connect=connect), closing(connect(":memory:")) as connection:
                with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized|authorization denied"):
                    connection.execute("ATTACH DATABASE ':memory:' AS external")

    def test_detach_is_denied_by_authorizer(self) -> None:
        with closing(sqlite3.connect(":memory:")) as connection:
            with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized|authorization denied"):
                connection.execute("DETACH DATABASE external")

    def test_sqlalchemy_raw_sql_cannot_attach(self) -> None:
        for url in ("sqlite://", f"sqlite:///{(self.inside / 'engine.sqlite').as_posix()}"):
            with self.subTest(url=url):
                engine = create_engine(url)
                try:
                    with engine.connect() as connection:
                        with self.assertRaisesRegex(DatabaseError, "not authorized|authorization denied"):
                            connection.exec_driver_sql("ATTACH DATABASE ? AS external", (str(self.outside),))
                            connection.exec_driver_sql("SELECT value FROM external.marker").all()
                finally:
                    engine.dispose()
        self.assert_sample_intact()

    def test_vacuum_into_cannot_create_outside_file(self) -> None:
        target = self.outside.with_name("vacuum.sqlite")
        with closing(sqlite3.connect(":memory:")) as connection:
            with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized|authorization denied"):
                connection.execute("VACUUM INTO ?", (str(target),))
        self.assertFalse(target.exists())

    def test_directory_redirect_pragmas_are_denied(self) -> None:
        with closing(sqlite3.connect(":memory:")) as connection:
            for pragma in ("temp_store_directory", "data_store_directory"):
                with self.subTest(pragma=pragma), self.assertRaisesRegex(
                    sqlite3.DatabaseError, "not authorized|authorization denied"
                ):
                    connection.execute(f"PRAGMA {pragma}")

    def test_unmanaged_constructors_are_denied(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "must use the isolated"):
            sqlite3.Connection(":memory:")

        class OtherConnection(sqlite3.Connection):
            pass

        with self.assertRaisesRegex(RuntimeError, "Custom SQLite connection factories"):
            sqlite3.connect(":memory:", factory=OtherConnection)

    def test_inside_path_and_read_only_uri_are_allowed(self) -> None:
        database = self.inside / "test space.sqlite"
        with chdir(self.inside), closing(sqlite3.connect(database.name)) as connection, connection:
            connection.execute("CREATE TABLE probe (value INTEGER)")
            connection.execute("INSERT INTO probe VALUES (42)")
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
            self.assertEqual(connection.execute("SELECT value FROM probe").fetchall(), [(42,)])

    def test_memory_database_is_allowed(self) -> None:
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE probe (value INTEGER)")
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM probe").fetchone(), (0,))
