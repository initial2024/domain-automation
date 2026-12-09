import datetime as dt
import unittest
from scripts.wentian_monitor import extract_items, inspect, parse_date, summary

TODAY = dt.date(2026, 12, 9)


class TestParsing(unittest.TestCase):
    def test_wrappers(self):
        self.assertEqual(extract_items({"success": True, "data": {"domains": [{"name": "test"}]}}), [{"name": "test"}])
        self.assertEqual(extract_items({"result": []}), [])
        with self.assertRaises(ValueError):
            extract_items({"wrong": "schema"})
        with self.assertRaises(ValueError):
            extract_items({"success": False, "data": []})

    def test_dates(self):
        self.assertEqual(parse_date("2027-01-01T14:00:00Z"), dt.date(2027, 1, 1))
        self.assertIsNone(parse_date("n/a"))
        self.assertIsNone(parse_date(0))
        self.assertIsNone(parse_date(True))
        self.assertIsNotNone(parse_date(1796774400))
        self.assertIsNotNone(parse_date(1796774400000))

    def test_thresholds(self):
        rows = [
            {"domain": "one", "expires_at": "2027-01-12"},
            {"domain": "two", "expiresAt": "2027-01-08"},
            {"domain": "three", "expiration_date": "2026-12-16"},
            {"domain": "four", "expiry": "2026-12-08"},
            {"domain": "five"},
        ]
        counts = inspect({"data": {"domains": rows}}, TODAY)
        self.assertEqual([counts[k] for k in ("healthy", "warning", "critical", "expired", "unknown")], [1, 1, 1, 1, 1])
        self.assertEqual(counts["nearest_days"], -1)
        self.assertNotIn("one", summary(counts))
        self.assertNotIn("two", summary(counts))

    def test_unknown_entry(self):
        counts = inspect(["domain.example", {"name": "example"}], TODAY)
        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["unknown"], 2)


if __name__ == "__main__":
    unittest.main()
