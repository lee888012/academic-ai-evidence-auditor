# Methodology

## Scope and services

For each syntactically valid DOI, v0.1.0 sends sequential read-only GET requests to:

1. Crossref REST API: https://api.crossref.org/works/{doi}
2. DataCite public REST API: https://api.datacite.org/dois/{doi}

The endpoints are documented by their operators: [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/), [Crossref access and rate limits](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/), and [DataCite REST API](https://support.datacite.org/docs/rest-api).

The software sends the normalized DOI in the request path. It does not send the title, author names, journal, year, or other reference fields. A contact address is omitted unless explicitly set with the mailto option or AEA_MAILTO. No API key is used. Full text and abstracts are not requested.

Requests are sequential, use an 8 second default timeout, and are paced at a minimum 0.22 seconds between starts. HTTP 408, 429, 500, 502, 503, 504 and transport errors receive up to two retries by default. Exponential backoff is bounded. A numeric or HTTP-date Retry-After is honored when it is within the configured maximum wait; if it exceeds that bound, the client stops retrying and records the service response rather than retrying early. HTTP 401/403 are service restrictions, 404 is a no-record response for that service, and other unsuccessful responses are recorded as service errors. These defaults are configurable for command-line runs.

## DOI normalization

The original DOI text remains in raw_reference. For lookup, the parser:

- trims surrounding whitespace and recognizes doi: and doi.org/dx.doi.org prefixes;
- decodes percent escapes;
- removes common terminal citation punctuation;
- validates the 10.<4–9 digits>/<non-whitespace suffix> shape; and
- compares DOI strings case-insensitively by lowercasing the normalized identifier.

A missing or invalid DOI is not sent to either service. It receives INSUFFICIENT_EVIDENCE with reason code MISSING_DOI or DOI_FORMAT_ERROR.

## Field comparison

The report retains the submitted value, the values returned by the selected registry record, the comparison status, and a plain-language matching rule.

- **Title:** compare against returned title variants. Unicode NFKC normalization and case folding are applied; punctuation and whitespace are treated as separators and collapsed. The normalized strings must match exactly. No fuzzy or semantic title similarity is inferred.
- **Authors:** compare the complete supplied list in author order. Within each person name, normalized tokens are order-independent so “Ana López” and “López, Ana” can match. Punctuation, spacing, and case differences are normalized. Accents are retained. An explicit trailing “et al.” or “and others” permits a matching leading subset. Initials are not expanded into full given names.
- **Year:** compare four-digit years. Crossref year selection uses print date, online date, issued date, then created date, in that order. DataCite uses publicationYear.
- **Journal/container, volume, issue:** compare when both input and source provide the field using Unicode compatibility, case, punctuation, and spacing normalization. **Pages/e-locators:** normalize Unicode and case, remove punctuation, then require the remaining alphanumeric characters to match exactly. Crossref page and DataCite container page values are used as deposited. No value is inferred when a source field is absent.
- **DOI:** compare normalized identifiers.

If both services return a record, Crossref is the first record used for field comparison; both source responses remain in the trace and the report marks this limitation. If one service returns a usable record and the other fails, the usable record is compared and the service failure is retained as uncertainty.

## Classification rules

| Category | Operational rule |
|---|---|
| VERIFIED | A record was returned; title, authors, and year were supplied and each matched; DOI and every other supplied bibliographic field also matched. |
| PARTIAL_MATCH | A record was returned and at least one supplied bibliographic field matched, but a core field was omitted or a submitted value could not be compared because the source did not deposit it. |
| METADATA_MISMATCH | At least one supplied, comparable field disagreed with the selected registry record. Missing source values alone do not count as disagreement. |
| NOT_FOUND | Both Crossref and DataCite returned HTTP 404 without a service error for the requested DOI. |
| INSUFFICIENT_EVIDENCE | The DOI is absent or malformed, or a record was found but no bibliographic field beyond DOI can be meaningfully compared. |
| SERVICE_ERROR | No usable record was returned and one or more requests ended in a timeout, network failure, rate limit, restriction, malformed response, or other service error. |

A DOI format error is a reason code under INSUFFICIENT_EVIDENCE, not a separate top-level category. An HTTP 404 from only one registry is not enough for NOT_FOUND; if the other service fails, the result is SERVICE_ERROR.

**NOT_FOUND does not mean fabricated.** It only describes the responses from these two public endpoints at the logged request times. Crossref and DataCite do not represent every DOI registry or every visibility state.

## Traceability

Each result preserves:

- the exact input object;
- normalized DOI and classification/reason code;
- each source name, endpoint, DOI path parameter, actual query parameters, UTC request time, final HTTP status, attempt count and per-attempt time/status;
- key metadata returned by the provider;
- field-level submitted and returned values, comparison status, and matching rule;
- fields missing from the input; and
- uncertainty notes, including service failures and duplicate lookup reuse.

No response is fabricated or synthesized by production code. Offline tests use clearly marked simulated payloads. Real-network tests are in tests/live/ and are opt-in.

## Evidence boundary

The tool checks whether supplied bibliographic details agree with metadata deposited in two public registries. It does not validate scientific claims, peer review, authorship, publication ethics, retractions, or the existence of full text. Registry metadata can be incomplete, stale, or wrong. A match is evidence of bibliographic consistency with the recorded metadata, not proof of the work's scientific validity.
