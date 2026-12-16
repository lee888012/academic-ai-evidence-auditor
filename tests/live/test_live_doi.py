"""Opt-in live tests against the official public metadata APIs."""
import os
import unittest

from academic_ai_evidence_auditor.providers import RegistryClient


@unittest.skipUnless(os.environ.get("AEA_RUN_LIVE_TESTS") == "1", "set AEA_RUN_LIVE_TESTS=1 for real network checks")
class LiveDOITests(unittest.TestCase):
    def setUp(self):
        self.client = RegistryClient(timeout=12, max_retries=1)

    def test_real_crossref_doi_has_metadata(self):
        result = self.client.lookup("10.1128/mbio.01735-25")
        crossref = next(item for item in result["records"] if item["source"] == "Crossref")
        self.assertEqual(crossref["doi"], "10.1128/mbio.01735-25")
        self.assertIn("ACE-2-like enzymatic activity", crossref["title"])

    def test_real_datacite_doi_has_metadata(self):
        result = self.client.lookup("10.6084/m9.figshare.21545982")
        datacite = next(item for item in result["records"] if item["source"] == "DataCite")
        self.assertEqual(datacite["doi"], "10.6084/m9.figshare.21545982")
        self.assertTrue(datacite["title"])


if __name__ == "__main__":
    unittest.main()
