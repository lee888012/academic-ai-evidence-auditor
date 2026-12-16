"""CSV and JSON batch input readers."""

import csv
import json
from pathlib import Path


class InputFormatError(ValueError):
    """Raised for malformed or unsupported batch input."""


def load_references(path):
    path = Path(path)
    suffix = path.suffix.casefold()
    try:
        if suffix == ".json":
            with path.open("r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
            if isinstance(payload, list):
                references = payload
            elif isinstance(payload, dict) and isinstance(payload.get("references"), list):
                references = payload["references"]
            else:
                raise InputFormatError("JSON input must be an array or an object with a references array")
        elif suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    raise InputFormatError("CSV input must include a header row")
                references = list(reader)
        else:
            raise InputFormatError("input extension must be .csv or .json")
    except json.JSONDecodeError as exc:
        raise InputFormatError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from exc

    for index, item in enumerate(references, start=1):
        if not isinstance(item, dict):
            raise InputFormatError(f"reference {index} must be an object")
    return references
