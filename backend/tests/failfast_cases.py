"""Probe cases for isolated runner failfast behavior. Not auto-discovered."""

import unittest


class FailfastProbeTests(unittest.TestCase):
    def test_1_first_fails(self) -> None:
        self.fail("intentional first failure for failfast probe")

    def test_2_second_would_pass(self) -> None:
        self.assertTrue(True)

    def test_3_third_also_fails(self) -> None:
        self.fail("intentional third failure for no-failfast summary")
