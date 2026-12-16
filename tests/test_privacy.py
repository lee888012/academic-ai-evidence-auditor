"""Ensure provider requests contain identifiers only by default."""
import unittest

from academic_ai_evidence_auditor.providers import RegistryClient


class RequestPrivacyTests(unittest.TestCase):
    def test_default_requests_send_doi_without_reference_fields_or_contact(self):
        captured = []

        def transport(url, headers, timeout):
            captured.append((url, dict(headers), timeout))
            return 404, {}, b"{}"

        result = RegistryClient(transport=transport, sleeper=lambda _: None, min_interval=0).lookup(
            "10.1234/private-reference"
        )
        self.assertEqual(len(captured), 2)
        for url, headers, _ in captured:
            self.assertIn("10.1234/private-reference", url)
            self.assertNotIn("title", url.casefold())
            self.assertNotIn("author", url.casefold())
            self.assertNotIn("mailto", url.casefold())
            self.assertNotIn("@", headers["User-Agent"])
        self.assertEqual(result["sources"][0]["path_parameters"], {"doi": "10.1234/private-reference"})
        self.assertEqual(result["sources"][0]["query_parameters"], {})


if __name__ == "__main__":
    unittest.main()
