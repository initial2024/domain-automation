import datetime as dt
import unittest

from scripts.seus_daily import calculate, evaluate, items_from, make_report, parse_expiry


class DailyTests(unittest.TestCase):
    def setUp(self):
        self.today = dt.date(2026, 12, 9)
        self.zones = [{"recordCount": 3, "syncStatus": "synced", "lastSyncError": None}]

    def test_schema_guard(self):
        self.assertEqual(items_from({"items": [{"fqdn": "hidden"}], "total": 1})[0]["fqdn"], "hidden")
        for bad in ({"items": [{}], "total": 2}, {"items": [] , "total": "0"},
                    {"items": None}, {"data": []}, {"items": [False]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                items_from(bad)

    def test_expiry_date(self):
        self.assertEqual(parse_expiry("2027-01-01T20:15:11Z"), dt.date(2027, 1, 1))
        self.assertIsNone(parse_expiry("invalid"))
        self.assertIsNone(parse_expiry(None))

    def test_expiry_buckets_and_no_domain_leak(self):
        domains = [
            {"fqdn": "secret.example", "expiresAt": "2027-02-01"},
            {"fqdn": "secret2.example", "expiresAt": "2027-01-01"},
            {"fqdn": "secret3.example", "expiresAt": "2026-12-16"},
            {"fqdn": "secret4.example", "expiresAt": "2026-12-08"},
            {"fqdn": "secret5.example", "expiresAt": None},
        ]
        counts = calculate(domains, self.zones, self.today)
        self.assertEqual([counts[k] for k in ("healthy", "warning", "critical", "expired", "unknown")], [1, 1, 1, 1, 1])
        self.assertEqual(counts["nearest_days"], -1)
        level, message = evaluate(counts)
        self.assertEqual(level, "critical")
        report = make_report(counts, level, message)
        self.assertNotIn("secret.example", report)
        self.assertNotIn("secret2.example", report)

    def test_status_mismatch_and_sync_errors(self):
        domains = [{"expiresAt": "2027-12-09", "daysToExpiry": 10,
                    "status": "suspended", "syncStatus": "failed", "lastSyncError": "do not reveal"}]
        zones = [{"recordCount": 0, "syncStatus": "failed", "lastSyncError": None}]
        counts = calculate(domains, zones, self.today)
        for key in ("bad_status", "domain_sync_errors", "zone_sync_errors", "date_mismatch", "empty_zones"):
            self.assertEqual(counts[key], 1)
        self.assertNotIn("do not reveal", make_report(counts, *evaluate(counts)))

    def test_healthy(self):
        counts = calculate([{"expiresAt": "2027-12-09", "daysToExpiry": 365,
                             "status": "active", "syncStatus": "synced"}], self.zones, self.today)
        self.assertEqual(evaluate(counts)[0], "ok")


if __name__ == "__main__":
    unittest.main()
