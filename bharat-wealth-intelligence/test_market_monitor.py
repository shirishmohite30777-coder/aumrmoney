import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from market_monitor import in_regular_session, evaluate

IST = ZoneInfo("Asia/Kolkata")


class MonitorTests(unittest.TestCase):
    def test_regular_session_boundaries(self):
        self.assertFalse(in_regular_session(datetime(2026,12,14,9,14,tzinfo=IST)))
        self.assertTrue(in_regular_session(datetime(2026,12,14,9,15,tzinfo=IST)))
        self.assertTrue(in_regular_session(datetime(2026,12,14,15,30,tzinfo=IST)))
        self.assertFalse(in_regular_session(datetime(2026,12,14,15,31,tzinfo=IST)))

    def test_weekend_is_closed(self):
        self.assertFalse(in_regular_session(datetime(2026,12,12,11,0,tzinfo=IST)))

    def test_exchange_holiday_is_closed(self):
        self.assertFalse(in_regular_session(datetime(2026,12,25,11,0,tzinfo=IST)))

    def test_unknown_year_fails_closed(self):
        self.assertFalse(in_regular_session(datetime(2027,1,4,11,0,tzinfo=IST)))

    def test_empty_price_data_is_rejected(self):
        self.assertEqual(evaluate(pd.DataFrame())["status"], "NO_DATA")


if __name__ == "__main__":
    unittest.main()
