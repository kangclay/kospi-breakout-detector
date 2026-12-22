import os
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

import pandas as pd

from daily_schedule import PRIMARY, RETRY, FINAL_RETRY, KST, session_day
from daily_screener import ScreenConfig, _send_telegram, build_message, main, run_screen
from krx_open_api import KRXOpenAPIError


class SessionTests(unittest.TestCase):
    def test_morning_and_retries_use_previous_session(self):
        for hour, minute, schedule in [(8, 7, PRIMARY), (8, 37, RETRY), (13, 17, FINAL_RETRY), (20, 5, PRIMARY)]:
            self.assertEqual(session_day(datetime(2026, 12, 22, hour, minute, tzinfo=KST), schedule),
                             date(2026, 12, 21))

    def test_monday_and_holiday_gap(self):
        self.assertEqual(session_day(datetime(2026, 12, 21, 8, 7, tzinfo=KST), PRIMARY), date(2026, 12, 18))
        self.assertEqual(session_day(datetime(2026, 12, 28, 8, 7, tzinfo=KST), PRIMARY), date(2026, 12, 24))
        self.assertEqual(session_day(datetime(2027, 1, 4, 8, 7, tzinfo=KST), PRIMARY), date(2026, 12, 30))

    def test_holiday_and_early_start_skip(self):
        for day in [date(2026, 12, 25), date(2026, 12, 26), date(2026, 12, 31), date(2027, 1, 1)]:
            self.assertIsNone(session_day(datetime(day.year, day.month, day.day, 8, 7, tzinfo=KST), PRIMARY))
        self.assertIsNone(session_day(datetime(2026, 12, 22, 7, 59, tzinfo=KST), PRIMARY))

    def test_manual_explicit_historical_date(self):
        self.assertEqual(session_day(datetime(2026, 12, 22, 8, 7, tzinfo=KST), "", "2026-12-18"), date(2026, 12, 18))
        self.assertIsNone(session_day(datetime(2026, 12, 28, 8, 7, tzinfo=KST), "", "2026-12-25"))

    def test_manual_rejects_same_day_even_after_close(self):
        with self.assertRaises(ValueError):
            session_day(datetime(2026, 12, 21, 20, 37, tzinfo=KST), "", "2026-12-21")

    def test_exact_date_rejects_missing_market_and_does_not_fallback(self):
        with patch("daily_screener._krx_open_client", return_value=Mock()), \
             patch("daily_screener._resolve_asof_date") as fallback, \
             patch("daily_screener._load_market_snapshot", return_value=pd.DataFrame()), \
             patch("daily_screener._load_screen_fundamentals") as filings:
            with self.assertRaisesRegex(KRXOpenAPIError, "20261221"):
                run_screen(ScreenConfig(), "20261221", exact_date=True)
            fallback.assert_not_called()
            filings.assert_not_called()

    def test_exact_date_rejects_stale_snapshot(self):
        stale = pd.DataFrame({"Date": pd.to_datetime(["2026-12-18"])})
        with patch("daily_screener._krx_open_client", return_value=Mock()), \
             patch("daily_screener._load_market_snapshot", return_value=stale):
            with self.assertRaisesRegex(KRXOpenAPIError, "KOSPI, KOSDAQ"):
                run_screen(ScreenConfig(), "20261221", exact_date=True)


class DeliveryTests(unittest.TestCase):
    def test_zero_candidates_is_a_valid_deliverable(self):
        self.assertIn("신규 매수 후보: 0개", build_message(pd.DataFrame(), {"asof_date": "20261221"}, 10))

    def test_transport_requires_telegram_confirmation(self):
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "test-token", "TELEGRAM_CHAT_ID": "123"}), \
             patch("requests.post") as post:
            post.return_value.json.return_value = {"ok": False}
            self.assertFalse(_send_telegram("test"))
            post.return_value.json.return_value = {"ok": True}
            self.assertTrue(_send_telegram("test"))

    def test_required_send_failure_is_not_a_success(self):
        with patch("sys.argv", ["daily_screener.py", "--notify", "--require-notify"]), \
             patch("daily_screener.run_screen", return_value=(pd.DataFrame(), {})), \
             patch("daily_screener._write_reports", return_value=("tmp.csv", "tmp.json")), \
             patch("daily_screener._send_telegram", return_value=False) as send:
            with self.assertRaisesRegex(SystemExit, "전송 미확인"):
                main()
            self.assertIn("신규 매수 후보: 0개", send.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
