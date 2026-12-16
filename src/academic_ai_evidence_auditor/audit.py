"""Conservative evidence comparison and classification."""

from copy import deepcopy
from datetime import datetime, timezone
import re
import unicodedata

from .doi import DOIFormatError, normalize_doi
from .providers import utc_now


CLASSIFICATIONS = (
    "VERIFIED",
    "PARTIAL_MATCH",
    "METADATA_MISMATCH",
    "NOT_FOUND",
    "INSUFFICIENT_EVIDENCE",
    "SERVICE_ERROR",
)
CORE_FIELDS = ("title", "authors", "year")
BIBLIOGRAPHIC_FIELDS = ("title", "authors", "year", "journal", "volume", "issue", "pages")
FIELD_ALIASES = {
    "title": ("title", "article_title"),
    "authors": ("authors", "author"),
    "year": ("year", "publication_year", "publicationYear"),
    "journal": ("journal", "journal_name", "container_title"),
    "doi": ("doi", "DOI"),
    "volume": ("volume",),
    "issue": ("issue", "number"),
    "pages": ("pages", "page", "page_range", "pagination"),
}


def _get_value(reference, field):
    keys = {key.casefold(): key for key in reference}
    for alias in FIELD_ALIASES[field]:
        actual = keys.get(alias.casefold())
        if actual is not None:
            value = reference[actual]
            if value is not None and str(value).strip():
                return value
    return None


def _present(value):
    if value is None:
        return False
    if isinstance(value, (list, tuple)):
        return any(str(item).strip() for item in value if item is not None)
    return bool(str(value).strip())


def normalize_text(value):
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    output = []
    for char in text:
        category = unicodedata.category(char)
        if char.isspace() or category.startswith("P") or category.startswith("Z"):
            output.append(" ")
        else:
            output.append(char)
    return " ".join("".join(output).split())


def _author_tokens(value):
    return tuple(sorted(normalize_text(value).split()))


def normalize_pagination(value):
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return "".join(char for char in text if char.isalnum())


def _parse_authors(value):
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()], False
    text = str(value).strip()
    abbreviated = bool(re.search(r"(?:\bet\s+al\.?|\band\s+others\b)$", text, re.IGNORECASE))
    text = re.sub(r"(?:\bet\s+al\.?|\band\s+others\b)$", "", text, flags=re.IGNORECASE).strip(" ,;")
    if not text:
        return [], abbreviated
    return [part.strip() for part in re.split(r"[;|]", text) if part.strip()], abbreviated


def _parse_year(value):
    match = re.search(r"(?<!\d)(1[0-9]{3}|2[0-9]{3})(?!\d)", str(value))
    return int(match.group(1)) if match else None


def _check(field, submitted, record):
    base = {"field": field, "submitted_value": submitted, "source_values": [], "status": "unavailable"}
    if field == "doi":
        source_doi = record.get("doi")
        base["source_values"] = [source_doi] if source_doi else []
        try:
            matched = normalize_doi(submitted) == normalize_doi(source_doi)
        except DOIFormatError:
            matched = False
        base["status"] = "matched" if matched else "mismatch"
        base["rule"] = "DOI values are URL/label normalized and compared case-insensitively."
        return base

    if not _present(submitted):
        return None

    if field == "title":
        candidates = record.get("title_variants") or ([record.get("title")] if record.get("title") else [])
        candidates = [str(value) for value in candidates if _present(value)]
        base["source_values"] = candidates
        base["rule"] = "NFKC, case-folding, and punctuation/spacing normalization; exact normalized match against deposited title variants."
        if not candidates:
            return base
        wanted = normalize_text(submitted)
        matched_value = next((value for value in candidates if normalize_text(value) == wanted), None)
        base["status"] = "matched" if matched_value is not None else "mismatch"
        if matched_value is not None:
            base["matched_source_value"] = matched_value
        return base

    if field == "authors":
        submitted_authors, abbreviated = _parse_authors(submitted)
        returned_authors = [str(value) for value in (record.get("authors") or []) if _present(value)]
        base["source_values"] = returned_authors
        base["rule"] = (
            "Names compared by normalized tokens in author order; an explicit et al./and others suffix permits a matching leading subset."
            if abbreviated else
            "All listed authors compared by normalized name tokens in order."
        )
        if not returned_authors or not submitted_authors:
            return base
        left = [_author_tokens(item) for item in submitted_authors]
        right = [_author_tokens(item) for item in returned_authors]
        matched = right[:len(left)] == left if abbreviated else right == left
        base["status"] = "matched" if matched else "mismatch"
        if matched:
            base["matched_source_value"] = returned_authors[:len(submitted_authors)]
        return base

    if field == "year":
        returned = record.get("year")
        base["source_values"] = [returned] if returned is not None else []
        base["rule"] = "Publication year compared as a four-digit year."
        wanted = _parse_year(submitted)
        actual = _parse_year(returned) if returned is not None else None
        if wanted is None or actual is None:
            return base
        base["status"] = "matched" if wanted == actual else "mismatch"
        if wanted == actual:
            base["matched_source_value"] = actual
        return base

    returned = record.get(field)
    base["source_values"] = [returned] if _present(returned) else []
    base["rule"] = "NFKC, case-folding, and punctuation/spacing normalization; exact normalized match."
    if not _present(returned):
        return base
    normalizer = normalize_pagination if field == "pages" else normalize_text
    if field == "pages":
        base["rule"] = "NFKC, case-folding, and punctuation removal; alphanumeric pagination characters must match exactly."
    matched = normalizer(submitted) == normalizer(returned)
    base["status"] = "matched" if matched else "mismatch"
    if matched:
        base["matched_source_value"] = returned
    return base


class EvidenceAuditor:
    def __init__(self, client):
        self.client = client

    def audit(self, reference, lookup_result=None):
        if not isinstance(reference, dict):
            raise TypeError("each reference must be a JSON object or CSV row")
        raw = deepcopy(reference)
        original_doi = _get_value(reference, "doi")
        checked_at = utc_now()
        try:
            canonical_doi = normalize_doi(original_doi)
        except DOIFormatError as exc:
            code = "MISSING_DOI" if not _present(original_doi) else "DOI_FORMAT_ERROR"
            message = (
                "A DOI is required for v0.1.0 registry lookups."
                if code == "MISSING_DOI"
                else f"DOI format is invalid: {exc}"
            )
            return {
                "classification": "INSUFFICIENT_EVIDENCE",
                "reason_code": code,
                "summary": message,
                "raw_reference": raw,
                "normalized_doi": None,
                "checked_at_utc": checked_at,
                "sources": [],
                "field_checks": [],
                "missing_input_fields": [field for field in BIBLIOGRAPHIC_FIELDS if not _present(_get_value(reference, field))],
                "uncertainty": [message, "No registry request was made for this reference."],
                "duplicate_of_record": None,
            }

        lookup = lookup_result if lookup_result is not None else self.client.lookup(canonical_doi)
        sources = deepcopy(lookup.get("sources") or [])
        records = lookup.get("records") or []
        checked_at = min(
            (item.get("request_time_utc") for item in sources if item.get("request_time_utc")),
            default=checked_at,
        )

        if not records:
            all_not_found = (
                len(sources) == 2
                and all(item.get("http_status") == 404 and not item.get("error_kind") for item in sources)
            )
            if all_not_found:
                message = "Neither queried public registry returned a record for this DOI."
                uncertainty = [
                    "NOT_FOUND does not mean fabricated: it only records that Crossref and DataCite public endpoints returned HTTP 404 at the recorded request times.",
                    "Other DOI registration agencies, non-public states, indexing delays, or incomplete coverage are not ruled out.",
                ]
                return {
                    "classification": "NOT_FOUND",
                    "reason_code": "NO_RECORD_IN_QUERIED_PUBLIC_REGISTRIES",
                    "summary": message,
                    "raw_reference": raw,
                    "normalized_doi": canonical_doi,
                    "checked_at_utc": checked_at,
                    "sources": sources,
                    "field_checks": [],
                    "missing_input_fields": [field for field in BIBLIOGRAPHIC_FIELDS if not _present(_get_value(reference, field))],
                    "uncertainty": uncertainty,
                    "duplicate_of_record": None,
                }
            errors = [item for item in sources if item.get("error_kind")]
            details = ", ".join(f"{item.get('source')}: {item.get('error_kind')}" for item in errors)
            message = "No metadata record was available because at least one service request failed."
            return {
                "classification": "SERVICE_ERROR",
                "reason_code": "REGISTRY_REQUEST_FAILED",
                "summary": f"{message} {details}".strip(),
                "raw_reference": raw,
                "normalized_doi": canonical_doi,
                "checked_at_utc": checked_at,
                "sources": sources,
                "field_checks": [],
                "missing_input_fields": [field for field in BIBLIOGRAPHIC_FIELDS if not _present(_get_value(reference, field))],
                "uncertainty": ["A service error is not evidence that the DOI or work is invalid."],
                "duplicate_of_record": None,
            }

        # Crossref is the first source queried. Keep the chosen record explicit if
        # both registries happen to return a DOI record.
        record = records[0]
        if len(records) > 1:
            source_names = ", ".join(item.get("source", "unknown") for item in records)
            uncertainty = [
                f"Both registries returned metadata ({source_names}); v0.1.0 compares against the first returned record and retains both records in source evidence."
            ]
        else:
            uncertainty = []

        field_checks = []
        doi_check = _check("doi", canonical_doi, record)
        field_checks.append(doi_check)
        submitted_fields = {}
        for field in BIBLIOGRAPHIC_FIELDS:
            value = _get_value(reference, field)
            if _present(value):
                submitted_fields[field] = value
                result = _check(field, value, record)
                if result:
                    field_checks.append(result)

        mismatches = [item for item in field_checks if item["status"] == "mismatch"]
        matched_bibliographic = [
            item for item in field_checks
            if item["field"] != "doi" and item["status"] == "matched"
        ]
        checks_by_field = {item["field"]: item for item in field_checks}
        core_complete = all(
            field in submitted_fields and checks_by_field.get(field, {}).get("status") == "matched"
            for field in CORE_FIELDS
        )
        all_submitted_matched = all(item["status"] == "matched" for item in field_checks)

        if mismatches:
            classification = "METADATA_MISMATCH"
            reason_code = "ONE_OR_MORE_FIELDS_DISAGREE"
            summary = "At least one supplied bibliographic field disagrees with returned registry metadata."
            uncertainty.append("A metadata mismatch is a disagreement with deposited metadata, not proof of fabrication or misconduct.")
        elif core_complete and all_submitted_matched:
            classification = "VERIFIED"
            reason_code = "CORE_FIELDS_AND_SUPPLIED_FIELDS_MATCH"
            summary = "Title, authors, year, and every other supplied field matched the selected registry record."
        elif matched_bibliographic:
            classification = "PARTIAL_MATCH"
            reason_code = "RECORD_FOUND_WITH_INCOMPLETE_COMPARISON"
            summary = "A registry record was found and at least one supplied bibliographic field matched, but the required verification set is incomplete."
            uncertainty.append("A missing input field or an unavailable deposited field was not treated as a mismatch.")
        else:
            classification = "INSUFFICIENT_EVIDENCE"
            reason_code = "NO_COMPARABLE_BIBLIOGRAPHIC_FIELDS"
            summary = "A DOI record was returned, but the input did not provide enough bibliographic fields to compare."
            uncertainty.append("A DOI lookup alone does not verify the cited title, authors, or publication year.")

        missing_input = [field for field in BIBLIOGRAPHIC_FIELDS if not _present(_get_value(reference, field))]
        if any(item.get("error_kind") for item in sources):
            failed = ", ".join(item["source"] for item in sources if item.get("error_kind"))
            uncertainty.append(f"A registry request failed ({failed}); the available record was still assessed.")
        if any(item["status"] == "unavailable" for item in field_checks):
            uncertainty.append("A source metadata field was unavailable; absence from a registry record is not a mismatch.")

        return {
            "classification": classification,
            "reason_code": reason_code,
            "summary": summary,
            "raw_reference": raw,
            "normalized_doi": canonical_doi,
            "checked_at_utc": checked_at,
            "sources": sources,
            "field_checks": field_checks,
            "missing_input_fields": missing_input,
            "uncertainty": uncertainty,
            "duplicate_of_record": None,
        }

    def audit_batch(self, references):
        results = []
        first_record_by_doi = {}
        lookup_by_doi = {}
        for index, reference in enumerate(references, start=1):
            original_doi = _get_value(reference, "doi") if isinstance(reference, dict) else None
            try:
                canonical = normalize_doi(original_doi)
            except DOIFormatError:
                canonical = None
            if canonical and canonical in lookup_by_doi:
                result = self.audit(reference, lookup_result=lookup_by_doi[canonical])
                result["duplicate_of_record"] = first_record_by_doi[canonical]
                result["uncertainty"] = list(result.get("uncertainty", []))
                result["uncertainty"].append(
                    f"Registry lookup reused from input record {first_record_by_doi[canonical]}; no duplicate network request was made."
                )
            else:
                if canonical:
                    lookup = self.client.lookup(canonical)
                    lookup_by_doi[canonical] = deepcopy(lookup)
                    first_record_by_doi[canonical] = index
                    result = self.audit(reference, lookup_result=lookup)
                else:
                    result = self.audit(reference)
            result["record_number"] = index
            results.append(result)
        return results
