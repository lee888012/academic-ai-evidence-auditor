# Academic AI Evidence Auditor

A small, conservative command-line tool for checking DOI-linked bibliographic metadata in AI-generated or manually assembled references against the public Crossref and DataCite registries.

**Current state:** v0.1.0 development candidate. No formal GitHub Release exists.

It checks deposited metadata. It does not decide whether a paper is “real” based on a single database, and a **NOT_FOUND** result must never be treated as proof that a work was fabricated.

## What it does

- Normalizes DOI URLs, DOI labels, percent escapes, and case.
- Looks up each valid DOI in both public registries, sequentially.
- Compares title, authors, year, journal/container, volume, issue, pages, and DOI when those values are supplied.
- Preserves the submitted reference and records source, endpoint, path and query parameters, UTC request time, HTTP status, retry attempts, returned key metadata, field rules, result, and uncertainty.
- Reads a batch from CSV or JSON and writes JSON, CSV, and Markdown reports.
- Reuses network lookups for duplicate DOIs while comparing each submitted reference independently.
- Uses no API key and has no runtime package dependencies.

Only the DOI identifier is sent to the metadata services. Titles, author lists, and the rest of each input record stay local. An optional contact address is sent only when the operator explicitly supplies it using the mailto option or AEA_MAILTO. Do not put credentials in the contact option.

## Requirements

- Python 3.11 or newer. GitHub Actions run 49812914793 passed on Python 3.11, 3.12, 3.13, 3.14 and 3.15 (39 tests per version; 36 passed and 3 were skipped, including opt-in live tests and the Python 3.9 import probe). See the [workflow run](https://github.com/lee888012/academic-ai-evidence-auditor/actions/runs/49812914793). Python 3.9 reached end of life on 2025-10-31 and is not supported by this package. See the [Python version status table](https://devguide.python.org/versions/).
- Git is needed to clone the repository.
- Network access is needed for live DOI lookups. Simulated tests work offline.

The project does not modify or require a system Python installation. Create a project-local virtual environment:

~~~sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install .
~~~

If Python 3.14 is unavailable, use another supported interpreter, such as python3.11, to create .venv. The package uses the standard library at runtime; setuptools is the build-time package installer declared in pyproject.toml.

## Input formats

JSON can be an array of reference objects or an object containing a references array:

~~~json
{
  "references": [
    {
      "title": "ACE-2-like enzymatic activity in COVID-19 convalescents with persistent pulmonary symptoms associated with immunoglobulin",
      "authors": ["Yufeng Song", "Frances Mehl"],
      "year": 2025,
      "journal": "mBio",
      "doi": "10.1128/mbio.01735-25",
      "volume": "16",
      "issue": "8",
      "pages": "e0173525"
    }
  ]
}
~~~

CSV uses column names title, authors, year, journal, doi, volume, issue, pages. Separate multiple authors with semicolons or vertical bars; quote the CSV cell if needed. Other columns remain in the preserved raw input.

Published example records and the intentionally synthetic invalid-DOI example are in examples/. Their provenance is recorded in [examples/README.md](examples/README.md).

## Run an audit

~~~sh
academic-evidence-auditor audit examples/references.json --output-dir audit-results --stem sample
~~~

This writes:

- audit-results/sample.json — complete trace and structured results.
- audit-results/sample.csv — flat columns with the original input, field checks, and source evidence retained as JSON cells.
- audit-results/sample.md — readable summary, field-by-field checks, API evidence, and uncertainty.

Useful options:

- timeout sets the limit for each request; default is 8 seconds.
- retries sets the maximum retries for transient failures; default is 2.
- mailto opts in to sending a contact address to Crossref and identifying frequent requests to DataCite. No contact value is sent by default.
- AEA_MAILTO may be set instead of the command-line option.

Do not use the contact option if you do not want that address transmitted to the public services. No API key is required.

## Audit categories

| Category | Meaning |
|---|---|
| VERIFIED | A DOI record was returned; title, authors, and year were supplied and matched; every other supplied field also matched. |
| PARTIAL_MATCH | A record and at least one bibliographic match exist, but required input or source metadata is incomplete. |
| METADATA_MISMATCH | At least one comparable supplied field disagrees with returned metadata. |
| NOT_FOUND | Both queried public endpoints returned HTTP 404. This is scoped to those endpoints and is not a fabrication finding. |
| INSUFFICIENT_EVIDENCE | DOI is missing/malformed, or too few bibliographic fields can be compared. |
| SERVICE_ERROR | No record could be assessed because a request failed, timed out, was rate limited, or was restricted. |

A provider not returning a field is recorded as unavailable, not as a mismatch. Full operational definitions and matching rules are in [METHODOLOGY.md](METHODOLOGY.md); coverage and interpretation limits are in [LIMITATIONS.md](LIMITATIONS.md).

## Tests

Run the offline test suite:

~~~sh
python -m unittest discover -s tests -v
~~~

Offline tests use simulated API responses clearly labeled in test code. The optional real-network tests use public DOI records and are disabled unless explicitly enabled:

~~~sh
AEA_RUN_LIVE_TESTS=1 python -m unittest discover -s tests/live -v
~~~

Live checks make read-only requests to Crossref and DataCite. Network availability and provider responses can change.

## Data sources and responsible use

- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) — public DOI metadata endpoint. The client makes one sequential request per service and paces requests conservatively.
- [Crossref access, rate limits, and best practices](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) — the client does not use a paid Metadata Plus key.
- [DataCite REST API](https://support.datacite.org/docs/rest-api) — uses the public, unauthenticated read API.
- [DataCite API guidance](https://support.datacite.org/docs/api) — frequent integrations should identify themselves and include contact information; this tool does so only when an operator opts in.

Crossref says registered metadata and identifiers are reusable without restriction through its public APIs in its [membership terms](https://www.crossref.org/membership/terms/). DataCite states its metadata is openly available under CC0 in its [harvesting guidance](https://support.datacite.org/docs/harvesting-datacite-doi-metadata). The project MIT license applies to project code; third-party metadata retains its source terms and attribution.

The current software supports DOI lookup and bibliographic metadata comparison only. References without a DOI cannot be searched by title. The tool does not verify scientific claims, retraction status, research integrity, peer review, authorship, plagiarism, or publication ethics; it does not fetch full text or abstracts. See LIMITATIONS.md for the evidence boundary and CONTRIBUTING.md before adding sources or example data.

## License

The project retains its existing MIT License.
