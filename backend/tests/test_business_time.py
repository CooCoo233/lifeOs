import unittest
from datetime import UTC, date, datetime, timedelta, timezone

from app.core.business_time import BUSINESS_TIME_ZONE, as_utc, business_day, business_local


class BusinessTimeTests(unittest.TestCase):
    def test_beijing_date_boundaries(self):
        self.assertEqual(BUSINESS_TIME_ZONE, 'Asia/Shanghai')
        for utc_instant, expected in (
            (datetime(2024, 2, 29, 15, 59, 59, tzinfo=UTC), date(2024, 2, 29)),
            (datetime(2024, 2, 29, 16, tzinfo=UTC), date(2024, 3, 1)),
            (datetime(2024, 12, 31, 15, 59, 59, tzinfo=UTC), date(2024, 12, 31)),
            (datetime(2024, 12, 31, 16, tzinfo=UTC), date(2025, 1, 1)),
        ):
            with self.subTest(utc_instant=utc_instant):
                self.assertEqual(business_day(utc_instant), expected)
                self.assertEqual(business_local(utc_instant).utcoffset(), timedelta(hours=8))

    def test_naive_utc_storage_and_aware_local_input_map_to_same_instant(self):
        stored = datetime(2024, 12, 31, 16)
        elsewhere = datetime(2024, 12, 31, 8, tzinfo=timezone(timedelta(hours=-8)))
        self.assertEqual(as_utc(stored), as_utc(elsewhere))
        self.assertEqual(business_day(stored), business_day(elsewhere))
        self.assertEqual(business_local(stored).isoformat(), '2025-01-01T00:00:00+08:00')
