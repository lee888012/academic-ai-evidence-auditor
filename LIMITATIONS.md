# Limitations

- **Coverage is incomplete.** The tool queries only Crossref and DataCite. A DOI managed by another agency, not yet indexed, or not visible in the public API may return no record. DataCite's public API exposes findable records; some other DOI states require authentication.
- **NOT_FOUND is not a fraud label.** It means both queried public endpoints returned HTTP 404 for that DOI at the logged times. It must not be reported as fabricated without separate evidence.
- **Registry deposits can be incomplete or incorrect.** The tool evaluates deposited metadata and cannot establish the publisher's final record by itself.
- **A match is not research validation.** It does not verify results, methods, peer review, authorship, publication ethics, citation relevance, plagiarism, retraction status, or full-text availability.
- **No DOI search by title is implemented.** A reference without a valid DOI receives INSUFFICIENT_EVIDENCE; v0.1.0 does not guess among title-search candidates.
- **Title matching is deliberately conservative.** It compares normalized deposited title variants exactly. It does not infer a translated title unless the registry returns that language variant.
- **Author names are ambiguous.** Name tokens are normalized without expanding initials. Token order within a name is ignored, while author-list order is retained. Name particles, transliteration, initials, and identity changes may still produce false mismatches or matches.
- **Publication years may differ across versions.** Crossref print, online, issued, and created dates can differ; the method uses that stated priority, which may not match the citation convention chosen by a publisher.
- **Volume, issue, and pagination vary by source and article type.** Missing deposited values are unverified, not automatically mismatches. E-locators and page ranges are compared as text after punctuation normalization.
- **API operation is external.** Network outages, rate limits, request restrictions, and API changes can produce SERVICE_ERROR. A successful result reflects the metadata available at the recorded request time.
- **Two returned registry records are not reconciled.** If both services return metadata for one DOI, v0.1.0 compares the first record (Crossref) and includes both responses in the trace.
- **No persistent cache is provided.** Duplicate DOIs are reused only within a single batch run.

This is an evidence-triage aid. Human review remains necessary for consequential scholarly decisions.
