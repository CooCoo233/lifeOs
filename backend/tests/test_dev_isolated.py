"""Verify the Windows development database boundary without opening any database."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if os.name == "nt":
    from scripts import dev_isolated


@unittest.skipUnless(os.name == "nt", "Windows development launcher")
class DevelopmentPathTests(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(dev_isolated, "ROOT", root))
        self.root = root
        self.daily = root / ".lifeos-dev" / "default" / dev_isolated.DATABASE_NAME
        self.backend = root / ".lifeos-dev" / "_backend" / "default" / dev_isolated.DATABASE_NAME

    def test_development_modes_have_distinct_valid_paths(self) -> None:
        dev_isolated.validate_database_path(self.daily)
        dev_isolated.validate_database_path(self.backend)
        self.assertNotEqual(self.daily, self.backend)

    def test_joint_launch_defaults_to_core_and_keeps_explicit_compatibility(self) -> None:
        with patch.dict(os.environ, clear=True):
            self.assertEqual(dev_isolated.workspace_modes(review=False), ("core", "v3"))
            os.environ["VITE_LIFEOS_F3_MODE"] = "legacy"
            self.assertEqual(dev_isolated.workspace_modes(review=False), ("legacy", "v1"))
            os.environ["VITE_LIFEOS_SNAPSHOT_API"] = "v2"
            self.assertEqual(dev_isolated.workspace_modes(review=False), ("legacy", "v2"))
            self.assertEqual(dev_isolated.workspace_modes(review=True), ("core", "v3"))

    def test_backend_only_defaults_to_port_8001_and_no_frontend(self) -> None:
        with (patch.object(dev_isolated.sys, "argv", ["dev_isolated", "--backend-only"]),
              patch.object(dev_isolated, "serve") as serve):
            self.assertEqual(dev_isolated.main(), 0)
            serve.assert_called_once_with(self.backend, None, 8001)

    def test_review_uses_fixed_ports_and_the_existing_review_database(self) -> None:
        database = self.root / ".lifeos-dev" / "f-ui-02-review" / dev_isolated.DATABASE_NAME
        database.parent.mkdir(parents=True)
        database.touch()
        with (patch.object(dev_isolated.sys, "argv", ["dev_isolated", "--review"]),
              patch.object(dev_isolated, "serve") as serve):
            self.assertEqual(dev_isolated.main(), 0)
            serve.assert_called_once_with(database, 15732, 18732, review=True)

    def test_review_refuses_to_create_a_replacement_for_missing_data(self) -> None:
        with (patch.object(dev_isolated.sys, "argv", ["dev_isolated", "--review"]),
              patch.object(dev_isolated, "serve") as serve, self.assertLogs(level="ERROR")):
            self.assertEqual(dev_isolated.main(), 1)
            serve.assert_not_called()

    def test_outside_or_unexpected_path_is_rejected_before_migration_or_open(self) -> None:
        invalid = (
            self.root / "backend" / "lifeos.db",
            self.root / "frontend" / ".e2e" / dev_isolated.DATABASE_NAME,
            self.daily.with_name("other.sqlite"),
            self.daily.parent / ".." / dev_isolated.DATABASE_NAME,
        )
        with (patch.object(dev_isolated.subprocess, "run") as migrate,
              patch.object(dev_isolated.sqlite3, "connect") as connect):
            for path in invalid:
                with self.subTest(path=path.name), self.assertRaises(ValueError):
                    dev_isolated.prepare_database(path, {})
            migrate.assert_not_called()
            connect.assert_not_called()

    def test_hardlinked_main_or_sidecar_is_rejected(self) -> None:
        self.backend.parent.mkdir(parents=True)
        source = self.root / "canary"
        source.touch()
        for name in (dev_isolated.DATABASE_NAME, dev_isolated.DATABASE_NAME + "-journal",
                     dev_isolated.DATABASE_NAME + "-wal", dev_isolated.DATABASE_NAME + "-shm"):
            with self.subTest(name=name):
                link = self.backend.with_name(name)
                os.link(source, link)
                try:
                    with self.assertRaisesRegex(ValueError, "链接"):
                        dev_isolated.validate_database_path(self.backend)
                finally:
                    link.unlink()
