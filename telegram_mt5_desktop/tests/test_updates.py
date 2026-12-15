import unittest
from datetime import datetime, timedelta

from app.services.mt5_service import choose_order_filling
from app.services.news_calendar import currencies_for_symbol, high_impact_events, _reset_cache_for_tests
from app.utils.channel_identifier import normalize_channel_identifier


class ChannelIdentifierTests(unittest.TestCase):
    def test_web_short_id_becomes_marked_channel_id(self):
        self.assertEqual(
            normalize_channel_identifier("https://web.telegram.org/k/#-3684560419"),
            "-1003684560419",
        )

    def test_marked_id_stays(self):
        self.assertEqual(normalize_channel_identifier("-1003684560419"), "-1003684560419")

    def test_private_link(self):
        self.assertEqual(
            normalize_channel_identifier("https://t.me/c/3684560419/12"),
            "-1003684560419",
        )

    def test_username(self):
        self.assertEqual(normalize_channel_identifier("goldsignals"), "@goldsignals")
        self.assertEqual(normalize_channel_identifier("https://t.me/goldsignals"), "@goldsignals")

    def test_small_group_is_not_rewritten(self):
        self.assertEqual(normalize_channel_identifier("-12345"), "-12345")


class FillingTests(unittest.TestCase):
    def test_prefers_ioc_then_fok_then_return(self):
        self.assertEqual(choose_order_filling(2), 1)
        self.assertEqual(choose_order_filling(1), 0)
        self.assertEqual(choose_order_filling(0), 2)
        self.assertEqual(choose_order_filling(3), 1)


class NewsTests(unittest.TestCase):
    def test_gold_includes_usd(self):
        self.assertIn("USD", currencies_for_symbol("XAUUSD"))

    def test_high_impact_window_uses_cached_feed(self):
        when = datetime.now().replace(microsecond=0) + timedelta(minutes=5)
        _reset_cache_for_tests([
            {"title": "Non-Farm Payrolls", "country": "USD", "date": when.isoformat(), "impact": "High"},
            {"title": "Speech", "country": "EUR", "date": when.isoformat(), "impact": "Low"},
        ])
        titles = [title for title, _moment in high_impact_events({"USD"})]
        self.assertEqual(titles, ["USD Non-Farm Payrolls"])
        _reset_cache_for_tests(None)


if __name__ == "__main__":
    unittest.main()
