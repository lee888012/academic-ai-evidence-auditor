# Changelog

## 0.1.0 — development candidate

Initial local implementation:

- DOI normalization and DOI-only lookups against the public Crossref and DataCite APIs.
- Conservative bibliographic field comparison and six evidence classifications.
- UTC request/response trace, retry details, and uncertainty recording.
- CSV/JSON batch input and JSON/CSV/Markdown output.
- Offline simulated tests and opt-in live DOI tests.
- Python 3.11+ package metadata and continuous integration.
- Pre-release audit corrections: use the documented Crossref path, trace DOI path parameters separately from query parameters, independently recheck duplicate-DOI references, and avoid retries earlier than a long Retry-After value.

No formal GitHub Release exists for this version. Source-control and CI status are reported by the repository itself.
