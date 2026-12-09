import unittest

from scripts.seus_monitor import require_verified_endpoint, count_domains, safe_fetch


class SEUSReadOnlyTests(unittest.TestCase):
    def test_valid_provider_endpoint(self):
        self.assertEqual(
            require_verified_endpoint("https://s.eus/api/verified-read-endpoint"),
            "https://s.eus/api/verified-read-endpoint",
        )

    def test_protected_oauth_and_untrusted_hosts(self):
        bad = [
            "", "https://evil.example/api/domains",
            "http://s.eus/api/domains",
            "https://s.eus.evil.example/api/domains",
            "https://s.eus@evil.example/api/domains",
            "https://s.eus/api/mcp/pfs",
            "https://s.eus/api/oauth/token",
            "https://s.eus/api/domains?token=abc",
            "https://s.eus:444/api/domains",
            "https://s.eus/",
        ]
        for url in bad:
            with self.subTest(url=url), self.assertRaises(ValueError):
                require_verified_endpoint(url)

    def test_readonly_schema(self):
        self.assertEqual(count_domains({"success": True, "data": {"domains": [{}, {}]}}), 2)
        self.assertEqual(count_domains({"result": {"items": []}}), 0)
        with self.assertRaises(ValueError):
            count_domains({"success": False, "data": []})
        with self.assertRaises(ValueError):
            count_domains({"unrecognized": True})

    def test_missing_secret_refuses_network(self):
        with self.assertRaises(ValueError):
            safe_fetch("", "https://s.eus/api/verified-read-endpoint")


if __name__ == "__main__":
    unittest.main()
