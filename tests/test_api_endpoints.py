"""Verify official endpoint paths and trace parameter placement."""
import unittest

from academic_ai_evidence_auditor.providers import RegistryClient


class PublicAPIEndpointTests(unittest.TestCase):
    def test_lookup_uses_documented_paths_and_separates_path_from_query_parameters(self):
        requests = []

        def transport(url, headers, timeout):
            requests.append(url)
            return 404, {}, b"{}"

        result = RegistryClient(
            transport=transport, sleeper=lambda _: None, min_interval=0,
        ).lookup("10.1234/Path/Part")

        self.assertEqual(requests, [
            "https://api.crossref.org/works/10.1234/path/part",
            "https://api.datacite.org/dois/10.1234/path/part",
        ])
        crossref, datacite = result["sources"]
        self.assertEqual(crossref["path_parameters"], {"doi": "10.1234/path/part"})
        self.assertEqual(datacite["path_parameters"], {"doi": "10.1234/path/part"})
        self.assertEqual(crossref["query_parameters"], {})
        self.assertEqual(datacite["query_parameters"], {})

    def test_opt_in_mailto_is_logged_as_crossref_query_not_doi_path(self):
        requests = []

        def transport(url, headers, timeout):
            requests.append((url, dict(headers)))
            return 404, {}, b"{}"

        result = RegistryClient(
            mailto="researcher@example.org", transport=transport,
            sleeper=lambda _: None, min_interval=0,
        ).lookup("10.1234/contact")

        crossref, datacite = result["sources"]
        self.assertEqual(crossref["path_parameters"], {"doi": "10.1234/contact"})
        self.assertEqual(crossref["query_parameters"], {"mailto": "researcher@example.org"})
        self.assertEqual(datacite["query_parameters"], {})
        self.assertIn("mailto=researcher%40example.org", requests[0][0])
        self.assertNotIn("mailto", requests[1][0])


if __name__ == "__main__":
    unittest.main()
