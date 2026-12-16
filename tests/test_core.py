"""Offline unit tests. API payloads below are explicitly simulated fixtures."""
import csv
import json
import os
from pathlib import Path
import unittest

from academic_ai_evidence_auditor.audit import EvidenceAuditor
from academic_ai_evidence_auditor.doi import DOIFormatError, normalize_doi
from academic_ai_evidence_auditor.io import InputFormatError, load_references
from academic_ai_evidence_auditor.providers import RegistryClient
from academic_ai_evidence_auditor.reports import write_reports


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / ".test-artifacts"
DOI = "10.1234/example.1"


def crossref_record(**changes):
    value = {
        "doi": DOI,
        "title": "Café results: 数据",
        "title_variants": ["Café results: 数据"],
        "authors": ["Ana López", "Kai Chen"],
        "year": 2021,
        "journal": "Journal of Evidence",
        "volume": "12",
        "issue": "3",
        "pages": "10-19",
    }
    value.update(changes)
    return value


def source(name, status=200, **changes):
    value = {
        "source": name,
        "endpoint": "https://example.invalid/lookup",
        "path_parameters": {"doi": DOI},
        "query_parameters": {},
        "request_time_utc": "2026-12-16T12:00:00Z",
        "http_status": status,
        "attempts": 1,
        "metadata": None,
        "error_kind": None,
        "error_message": None,
    }
    value.update(changes)
    return value


class FakeClient:
    def __init__(self, records=None, sources=None):
        self.records = records if records is not None else [crossref_record()]
        self.sources = sources if sources is not None else [
            source("Crossref"), source("DataCite", 404)
        ]
        self.calls = []

    def lookup(self, doi):
        self.calls.append(doi)
        return {"sources": self.sources, "records": self.records}


class DOIParsingTests(unittest.TestCase):
    def test_normalizes_doi_url_prefix_case_and_terminal_punctuation(self):
        self.assertEqual(
            normalize_doi(" https://doi.org/10.1038/S41586-020-2649-2. "),
            "10.1038/s41586-020-2649-2",
        )

    def test_accepts_doi_label_and_percent_encoded_suffix(self):
        self.assertEqual(normalize_doi("doi: 10.1234/a%2Fb"), "10.1234/a/b")

    def test_rejects_malformed_doi(self):
        with self.assertRaises(DOIFormatError):
            normalize_doi("10.123/not-a-doi")


class RegistryClientTests(unittest.TestCase):
    def test_parses_simulated_crossref_and_datacite_responses(self):
        doi = "10.1234/example.1"
        crossref_body = {
            "message": {
                "DOI": doi,
                "title": ["Café results: 数据"],
                "author": [
                    {"given": "Ana", "family": "López"},
                    {"given": "Kai", "family": "Chen"},
                ],
                "published-print": {"date-parts": [[2021, 4]]},
                "container-title": ["Journal of Evidence"],
                "volume": "12", "issue": "3", "page": "10–19",
            }
        }
        datacite_body = {
            "data": {
                "attributes": {
                    "doi": doi,
                    "titles": [{"title": "Another simulated title", "lang": "en"}],
                    "creators": [{"name": "A Research Group"}],
                    "publicationYear": 2022,
                    "container": {"title": "Data Journal", "volume": "5", "issue": "2",
                                  "firstPage": "1", "lastPage": "8"},
                }
            }
        }

        def transport(url, headers, timeout):
            if "api.crossref.org" in url:
                return 200, {}, json.dumps(crossref_body).encode()
            return 200, {}, json.dumps(datacite_body).encode()

        client = RegistryClient(transport=transport, sleeper=lambda _: None, min_interval=0)
        result = client.lookup(doi)
        self.assertEqual([r["source"] for r in result["records"]], ["Crossref", "DataCite"])
        self.assertEqual(result["records"][0]["authors"], ["Ana López", "Kai Chen"])
        self.assertEqual(result["records"][0]["pages"], "10–19")
        self.assertEqual(result["records"][1]["title"], "Another simulated title")
        self.assertEqual(len(result["sources"]), 2)

    def test_retries_http_429_and_records_attempt_count(self):
        payload = {"message": {"DOI": DOI, "title": ["A title"]}}
        calls = {}

        def transport(url, headers, timeout):
            calls[url] = calls.get(url, 0) + 1
            if "api.crossref.org" in url and calls[url] == 1:
                return 429, {"Retry-After": "0"}, b"{}"
            if "api.crossref.org" in url:
                return 200, {}, json.dumps(payload).encode()
            return 404, {}, b"{}"

        result = RegistryClient(transport=transport, sleeper=lambda _: None,
                                min_interval=0, max_retries=1).lookup(DOI)
        self.assertEqual(result["sources"][0]["attempts"], 2)
        self.assertEqual(result["sources"][0]["http_status"], 200)
        self.assertEqual(calls[result["sources"][0]["endpoint"]], 2)

    def test_network_timeouts_become_service_errors_after_bounded_retries(self):
        calls = []

        def transport(url, headers, timeout):
            calls.append(url)
            raise TimeoutError("simulated timeout")

        result = RegistryClient(transport=transport, sleeper=lambda _: None,
                                min_interval=0, max_retries=1).lookup(DOI)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(item["error_kind"] == "TIMEOUT" for item in result["sources"]))
        self.assertTrue(all(item["attempts"] == 2 for item in result["sources"]))

    def test_404_is_distinct_from_network_or_service_error(self):
        result = RegistryClient(
            transport=lambda url, headers, timeout: (404, {}, b"{}"),
            sleeper=lambda _: None, min_interval=0,
        ).lookup(DOI)
        self.assertEqual([item["http_status"] for item in result["sources"]], [404, 404])
        self.assertEqual([item["error_kind"] for item in result["sources"]], [None, None])
        self.assertEqual(result["records"], [])


class AuditClassificationTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.auditor = EvidenceAuditor(self.client)

    def test_full_matching_reference_is_verified(self):
        result = self.auditor.audit({
            "title": "Café results — 数据", "authors": ["Ana López", "Kai Chen"],
            "year": "2021", "journal": "Journal of Evidence", "doi": DOI,
            "volume": "12", "issue": "3", "pages": "10–19",
        })
        self.assertEqual(result["classification"], "VERIFIED")
        self.assertTrue(all(check["status"] == "matched" for check in result["field_checks"]))
        self.assertEqual(result["raw_reference"]["title"], "Café results — 数据")
        self.assertEqual(len(result["sources"]), 2)

    def test_title_author_and_year_mismatches_are_reported(self):
        result = self.auditor.audit({
            "title": "A different title", "authors": ["Wrong Person"],
            "year": 1999, "doi": DOI,
        })
        self.assertEqual(result["classification"], "METADATA_MISMATCH")
        mismatches = {item["field"] for item in result["field_checks"]
                      if item["status"] == "mismatch"}
        self.assertTrue({"title", "authors", "year"}.issubset(mismatches))
        self.assertTrue(result["uncertainty"])

    def test_missing_doi_is_insufficient_and_never_queried(self):
        result = self.auditor.audit({"title": "A title", "year": 2021})
        self.assertEqual(result["classification"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(result["reason_code"], "MISSING_DOI")
        self.assertEqual(self.client.calls, [])

    def test_synthetic_invalid_doi_is_insufficient_not_not_found(self):
        result = self.auditor.audit({"doi": "not-a-real-doi", "title": "Synthetic"})
        self.assertEqual(result["classification"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(result["reason_code"], "DOI_FORMAT_ERROR")
        self.assertEqual(self.client.calls, [])

    def test_not_found_means_only_both_public_lookups_returned_404(self):
        client = FakeClient(records=[], sources=[source("Crossref", 404), source("DataCite", 404)])
        result = EvidenceAuditor(client).audit({"doi": DOI, "title": "Unknown"})
        self.assertEqual(result["classification"], "NOT_FOUND")
        self.assertIn("does not mean fabricated", result["uncertainty"][0].lower())

    def test_service_error_is_not_converted_to_not_found(self):
        client = FakeClient(records=[], sources=[
            source("Crossref", 429, error_kind="RATE_LIMITED"), source("DataCite", 404)
        ])
        result = EvidenceAuditor(client).audit({"doi": DOI, "title": "Unknown"})
        self.assertEqual(result["classification"], "SERVICE_ERROR")

    def test_missing_metadata_fields_produce_partial_match(self):
        result = self.auditor.audit({"doi": DOI, "title": "Café results: 数据", "year": 2021})
        self.assertEqual(result["classification"], "PARTIAL_MATCH")

    def test_missing_source_field_is_unavailable_not_mismatch(self):
        client = FakeClient(records=[crossref_record(pages=None)])
        result = EvidenceAuditor(client).audit({
            "doi": DOI, "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"],
            "year": 2021, "pages": "e17-e19",
        })
        self.assertEqual(result["classification"], "PARTIAL_MATCH")
        page_check = next(item for item in result["field_checks"] if item["field"] == "pages")
        self.assertEqual(page_check["status"], "unavailable")
        self.assertNotIn("pages", {item["field"] for item in result["field_checks"] if item["status"] == "mismatch"})

    def test_partial_registry_network_failure_is_retained_as_uncertainty(self):
        client = FakeClient(sources=[
            source("Crossref"), source("DataCite", None, error_kind="TIMEOUT"),
        ])
        result = EvidenceAuditor(client).audit({
            "doi": DOI, "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"], "year": 2021,
        })
        self.assertEqual(result["classification"], "VERIFIED")
        self.assertTrue(any("DataCite" in note for note in result["uncertainty"]))
        self.assertNotEqual(result["classification"], "NOT_FOUND")

    def test_doi_only_has_insufficient_bibliographic_evidence(self):
        result = self.auditor.audit({"doi": DOI})
        self.assertEqual(result["classification"], "INSUFFICIENT_EVIDENCE")

    def test_unicode_and_cross_language_alternate_title_can_match(self):
        record = crossref_record(title="Machine readable title", title_variants=["Machine readable title", "数据的研究：Évidence"])
        client = FakeClient(records=[record])
        ref = {"doi": DOI, "title": "数据的研究: Évidence", "authors": ["Ana López", "Kai Chen"], "year": 2021}
        result = EvidenceAuditor(client).audit(ref)
        self.assertEqual(result["classification"], "VERIFIED")
        title_check = next(item for item in result["field_checks"] if item["field"] == "title")
        self.assertEqual(title_check["status"], "matched")
        self.assertEqual(title_check["matched_source_value"], "数据的研究：Évidence")

    def test_duplicate_doi_is_looked_up_once_and_linked(self):
        results = self.auditor.audit_batch([
            {"doi": DOI, "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"], "year": 2021},
            {"doi": "https://doi.org/10.1234/EXAMPLE.1", "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"], "year": 2021},
        ])
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(results[1]["duplicate_of_record"], 1)

    def test_duplicate_doi_reuses_lookup_but_rechecks_each_reference(self):
        results = self.auditor.audit_batch([
            {"doi": DOI, "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"], "year": 2021},
            {"doi": "https://doi.org/10.1234/EXAMPLE.1", "title": "Different title", "authors": ["Ana López", "Kai Chen"], "year": 2021},
        ])
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(results[0]["classification"], "VERIFIED")
        self.assertEqual(results[1]["classification"], "METADATA_MISMATCH")
        self.assertEqual(results[1]["raw_reference"]["title"], "Different title")
        title_check = next(item for item in results[1]["field_checks"] if item["field"] == "title")
        self.assertEqual(title_check["status"], "mismatch")


class InputAndReportTests(unittest.TestCase):
    def setUp(self):
        ARTIFACTS.mkdir(exist_ok=True)

    def tearDown(self):
        if ARTIFACTS.exists():
            for path in ARTIFACTS.iterdir():
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    for child in path.iterdir():
                        child.unlink()
                    path.rmdir()
            ARTIFACTS.rmdir()

    def test_reads_json_array_and_references_object(self):
        path = ARTIFACTS / "input.json"
        path.write_text(json.dumps({"references": [{"title": "T", "doi": DOI}]}), encoding="utf-8")
        self.assertEqual(load_references(path), [{"title": "T", "doi": DOI}])

    def test_reads_csv_and_preserves_input_strings(self):
        path = ARTIFACTS / "input.csv"
        path.write_text("title,authors,year,doi\nA title,Lee; Kim,2020," + DOI + "\n", encoding="utf-8")
        refs = load_references(path)
        self.assertEqual(refs[0]["year"], "2020")
        self.assertEqual(refs[0]["authors"], "Lee; Kim")

    def test_rejects_json_with_wrong_top_level_type(self):
        path = ARTIFACTS / "bad.json"
        path.write_text("{}", encoding="utf-8")
        with self.assertRaises(InputFormatError):
            load_references(path)

    def test_writes_traceable_json_csv_and_readable_markdown(self):
        result = EvidenceAuditor(FakeClient()).audit({
            "doi": DOI, "title": "Café results: 数据", "authors": ["Ana López", "Kai Chen"], "year": 2021,
        })
        paths = write_reports([result], ARTIFACTS, "audit")
        self.assertEqual(set(paths), {"json", "csv", "markdown"})
        data = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
        self.assertEqual(data["results"][0]["classification"], "VERIFIED")
        with Path(paths["csv"]).open(encoding="utf-8", newline="") as handle:
            row = next(csv.DictReader(handle))
        self.assertIn("source_evidence_json", row)
        markdown = Path(paths["markdown"]).read_text(encoding="utf-8")
        self.assertIn("VERIFIED", markdown)
        self.assertIn("NOT_FOUND does not mean fabricated", markdown)


if __name__ == "__main__":
    unittest.main()
