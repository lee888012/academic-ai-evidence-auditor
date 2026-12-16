# Contributing

Thank you for improving a tool intended to make reference checking more transparent and reproducible.

## Development environment

Use Python 3.11 or newer. Local development and verification were performed on Python 3.14.11; do not treat a configured CI matrix entry as verified until its Actions job passes:

~~~sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m unittest discover -s tests -v
academic-evidence-auditor --version
~~~

The package has no runtime dependencies. The build backend is setuptools. Offline unit tests use the standard library and simulated API responses; live tests are opt-in and contact public registry endpoints only.

## Evidence and privacy rules

- Never upload unpublished manuscripts, interview material, research data, personal information, credentials, or API keys in an issue, pull request, test fixture, or example.
- Production requests send only the normalized DOI to Crossref and DataCite. Contact information is sent only when an operator explicitly configures it.
- Do not add a title-search request that transmits citation text without documenting the privacy implications and obtaining an explicit design decision.
- Keep synthetic DOI examples clearly labeled. Attribute public reference examples to their source and do not present invented provider responses as real.
- Preserve the distinction between NOT_FOUND, SERVICE_ERROR, and evidence of fabrication. No registry result alone should be described as proof that a reference is fake.

## Tests

- Add or update offline tests for every changed behavior. Simulated API fixtures must be identified as simulated.
- Run python -m unittest discover -s tests -v.
- To opt into current public-service checks, set AEA_RUN_LIVE_TESTS=1 and run python -m unittest discover -s tests/live -v. Do not add live network dependence to ordinary tests or CI.
- Record failures and skips accurately. Live-service availability is outside the project's control.

## Change review

Keep changes focused. Update METHODOLOGY.md, LIMITATIONS.md, README examples, and the changelog whenever implementation or classification rules change. Review the final diff for private input, secrets, generated reports, and dependency/license changes.

The project retains the MIT License. By contributing, you agree that your contribution may be distributed under that license.
