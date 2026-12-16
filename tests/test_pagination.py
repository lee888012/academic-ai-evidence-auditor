"""E-locator formatting may differ only by punctuation in registry deposits."""
import unittest

from academic_ai_evidence_auditor.audit import EvidenceAuditor


DOI = "10.1234/locator"


class SingleRecordClient:
    def lookup(self, doi):
        return {
            "sources": [
                {"source": "Crossref", "http_status": 200, "request_time_utc": "2026-12-16T12:00:00Z"},
                {"source": "DataCite", "http_status": 404, "request_time_utc": "2026-12-16T12:00:01Z"},
            ],
            "records": [{
                "source": "Crossref",
                "doi": DOI,
                "title": "Article",
                "title_variants": ["Article"],
                "authors": ["A Researcher"],
                "year": 2025,
                "journal": "Journal",
                "volume": "16",
                "issue": "8",
                "pages": "e0173525",
            }],
        }


class PaginationNormalizationTests(unittest.TestCase):
    def test_e_locator_dash_difference_is_not_a_metadata_mismatch(self):
        result = EvidenceAuditor(SingleRecordClient()).audit({
            "title": "Article",
            "authors": ["A Researcher"],
            "year": 2025,
            "journal": "Journal",
            "doi": DOI,
            "volume": "16",
            "issue": "8",
            "pages": "e01735-25",
        })
        self.assertEqual(result["classification"], "VERIFIED")


if __name__ == "__main__":
    unittest.main()
