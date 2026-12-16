"""Regression test for a transient timeout followed by a successful response."""
import json
import unittest

from academic_ai_evidence_auditor.providers import RegistryClient


DOI = "10.1234/retry-success"


class RetryRecoveryTests(unittest.TestCase):
    def test_timeout_followed_by_success_clears_the_transient_error(self):
        crossref_payload = {
            "message": {
                "DOI": DOI,
                "title": ["Recovered record"],
                "author": [{"given": "A", "family": "Researcher"}],
                "issued": {"date-parts": [[2024]]},
            }
        }
        seen = {}

        def transport(url, headers, timeout):
            if "api.crossref.org" in url:
                seen[url] = seen.get(url, 0) + 1
                if seen[url] == 1:
                    raise TimeoutError("simulated transient timeout")
                return 200, {}, json.dumps(crossref_payload).encode("utf-8")
            return 404, {}, b"{}"

        result = RegistryClient(
            transport=transport,
            sleeper=lambda _: None,
            min_interval=0,
            max_retries=1,
        ).lookup(DOI)
        evidence = result["sources"][0]
        self.assertEqual(evidence["attempts"], 2)
        self.assertIsNone(evidence["error_kind"])
        self.assertEqual(result["records"][0]["title"], "Recovered record")


if __name__ == "__main__":
    unittest.main()
