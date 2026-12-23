"""Verify official isolated runner failfast on/off behavior."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path


BACKEND = Path(__file__).resolve().parents[1]
RUNNER = BACKEND / "tests" / "run_isolated.py"
PROBE = "tests.failfast_cases"


def _summary(stdout: str) -> dict[str, str]:
    match = re.search(
        r"collected: (\d+); executed: (\d+); passed: (\d+); failed: (\d+); skipped: (\d+); "
        r"expectedFailures: (\d+); failfast: (True|False)",
        stdout,
    )
    if match is None:
        raise AssertionError(f"missing runner summary in output:\n{stdout}")
    keys = ("collected", "executed", "passed", "failed", "skipped", "expectedFailures", "failfast")
    return dict(zip(keys, match.groups(), strict=True))


class IsolatedRunnerFailfastTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "LIFEOS_ENV": "test",
            "PYTHON_DOTENV_DISABLED": "1",
        }
        return subprocess.run(
            [sys.executable, "-B", str(RUNNER), *args],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_default_failfast_stops_after_first_failure(self) -> None:
        proc = self._run(PROBE)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = _summary(proc.stdout)
        self.assertEqual(summary["failfast"], "True")
        self.assertEqual(summary["collected"], "3")
        self.assertEqual(summary["executed"], "1")
        self.assertEqual(summary["passed"], "0")
        self.assertEqual(summary["failed"], "1")
        self.assertIn("test_1_first_fails", proc.stderr + proc.stdout)
        self.assertNotIn("test_2_second_would_pass", proc.stderr + proc.stdout)
        self.assertNotIn("test_3_third_also_fails", proc.stderr + proc.stdout)

    def test_no_failfast_runs_remaining_failures(self) -> None:
        proc = self._run("--no-failfast", PROBE)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = _summary(proc.stdout)
        self.assertEqual(summary["failfast"], "False")
        self.assertEqual(summary["collected"], "3")
        self.assertEqual(summary["executed"], "3")
        self.assertEqual(summary["passed"], "1")
        self.assertEqual(summary["failed"], "2")
        combined = proc.stderr + proc.stdout
        self.assertIn("test_1_first_fails", combined)
        self.assertIn("test_2_second_would_pass", combined)
        self.assertIn("test_3_third_also_fails", combined)
