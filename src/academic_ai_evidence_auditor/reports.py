"""Traceable JSON, CSV, and Markdown report writers."""

import csv
from datetime import datetime, timezone
import json
from pathlib import Path

from .audit import CLASSIFICATIONS


CSV_COLUMNS = (
    "record_number",
    "classification",
    "reason_code",
    "summary",
    "normalized_doi",
    "checked_at_utc",
    "raw_reference_json",
    "field_checks_json",
    "source_evidence_json",
    "missing_input_fields_json",
    "uncertainty_json",
    "duplicate_of_record",
)


def _json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _counts(results):
    return {classification: sum(1 for item in results if item.get("classification") == classification)
            for classification in CLASSIFICATIONS}


def _markdown_text(value):
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def markdown_report(results):
    counts = _counts(results)
    lines = [
        "# Academic AI Evidence Auditor — Audit report",
        "",
        f"Generated (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')}",
        "",
        "NOT_FOUND does not mean fabricated. It means only that the queried public endpoints did not return a record at the recorded time.",
        "",
        "## Summary",
        "",
        "| Classification | Count |",
        "|---|---:|",
    ]
    lines.extend(f"| {name} | {counts[name]} |" for name in CLASSIFICATIONS)
    lines.extend(["", "## Records", ""])
    for index, item in enumerate(results, start=1):
        raw = item.get("raw_reference") or {}
        title = raw.get("title") or "(title not supplied)"
        display_title = _markdown_text(title)
        doi = item.get("normalized_doi") or "(no valid DOI)"
        lines.extend([
            f"### Record {item.get('record_number', index)} — {item.get('classification', 'UNKNOWN')}",
            "",
            f"- Title: {display_title}",
            f"- DOI: {doi}",
            f"- Checked (UTC): {item.get('checked_at_utc', 'unknown')}",
            f"- Finding: {item.get('summary', '')}",
        ])
        if item.get("duplicate_of_record"):
            lines.append(f"- Duplicate of input record: {item['duplicate_of_record']}")
        lines.extend(["", "Field checks:", ""])
        checks = item.get("field_checks") or []
        if checks:
            lines.extend(["| Field | Status | Submitted | Registry value(s) | Rule |",
                          "|---|---|---|---|---|"])
            for check in checks:
                cells = [
                    check.get("field", ""),
                    check.get("status", ""),
                    _cell(check.get("submitted_value")),
                    _cell(check.get("source_values")),
                    _cell(check.get("rule")),
                ]
                lines.append("| " + " | ".join(cells) + " |")
        else:
            lines.append("No bibliographic field comparison was possible.")
        lines.extend(["", "Sources:", ""])
        for evidence in item.get("sources") or []:
            lines.append(
                f"- {evidence.get('source')}: HTTP {evidence.get('http_status')}; "
                f"requested {evidence.get('request_time_utc')}; "
                f"path {_cell(evidence.get('path_parameters'))}; "
                f"query {_cell(evidence.get('query_parameters'))}; "
                f"attempts {evidence.get('attempts')}; error {evidence.get('error_kind') or 'none'}."
            )
            metadata = evidence.get("metadata")
            if metadata:
                lines.append(f"  - Returned key metadata: {_cell(metadata)}")
        if item.get("uncertainty"):
            lines.extend(["", "Uncertainty:", ""])
            lines.extend(f"- {message}" for message in item["uncertainty"])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _cell(value):
    if isinstance(value, (dict, list, tuple)):
        text = _json_text(value)
    elif value is None:
        text = ""
    else:
        text = str(value)
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def write_reports(results, output_dir, stem="audit"):
    if not stem or Path(stem).name != stem or stem in (".", ".."):
        raise ValueError("stem must be a single filename component")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{stem}.json"
    csv_path = output_dir / f"{stem}.csv"
    markdown_path = output_dir / f"{stem}.md"

    document = {
        "schema_version": "0.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "classification_counts": _counts(results),
        "results": results,
    }
    json_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for item in results:
            writer.writerow({
                "record_number": item.get("record_number", ""),
                "classification": item.get("classification", ""),
                "reason_code": item.get("reason_code", ""),
                "summary": item.get("summary", ""),
                "normalized_doi": item.get("normalized_doi", ""),
                "checked_at_utc": item.get("checked_at_utc", ""),
                "raw_reference_json": _json_text(item.get("raw_reference")),
                "field_checks_json": _json_text(item.get("field_checks")),
                "source_evidence_json": _json_text(item.get("sources")),
                "missing_input_fields_json": _json_text(item.get("missing_input_fields")),
                "uncertainty_json": _json_text(item.get("uncertainty")),
                "duplicate_of_record": item.get("duplicate_of_record") or "",
            })

    markdown_path.write_text(markdown_report(results), encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "markdown": str(markdown_path)}
