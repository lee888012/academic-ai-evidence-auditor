"""Offline checks for provider restriction and rate-limit distinctions."""
import unittest

from academic_ai_evidence_auditor.providers import RegistryClient


class ProviderErrorMappingTests(unittest.TestCase):
    def test_http_403_is_recorded_as_service_restriction(self):
        client = RegistryClient(
            transport=lambda url, headers, timeout: (403, {}, b"restricted"),
            sleeper=lambda _: None, min_interval=0, max_retries=0,
        )
        result = client.lookup("10.1234/restricted")
        self.assertEqual(result["sources"][0]["error_kind"], "SERVICE_RESTRICTED")
        self.assertEqual(result["sources"][0]["http_status"], 403)

    def test_exhausted_http_429_is_recorded_as_rate_limit(self):
        client = RegistryClient(
            transport=lambda url, headers, timeout: (429, {"Retry-After": "0"}, b"limited"),
            sleeper=lambda _: None, min_interval=0, max_retries=0,
        )
        result = client.lookup("10.1234/rate-limited")
        self.assertEqual(result["sources"][0]["error_kind"], "RATE_LIMITED")
        self.assertEqual(result["sources"][0]["http_status"], 429)
        self.assertEqual(result["sources"][0]["attempts"], 1)

    def test_long_retry_after_stops_without_retrying_early(self):
        calls = []
        sleeps = []

        def transport(url, headers, timeout):
            calls.append(url)
            return 429, {"Retry-After": "30"}, b"limited"

        client = RegistryClient(
            transport=transport, sleeper=sleeps.append, min_interval=0,
            max_retries=2, max_delay=4,
        )
        result = client.lookup("10.1234/long-retry-after")
        crossref = result["sources"][0]
        self.assertEqual(crossref["attempts"], 1)
        self.assertEqual(crossref["error_kind"], "RATE_LIMITED")
        self.assertIn("no early retry", crossref["error_message"])
        self.assertEqual(len([url for url in calls if "api.crossref.org" in url]), 1)
        self.assertEqual(sleeps, [])


if __name__ == "__main__":
    unittest.main()
