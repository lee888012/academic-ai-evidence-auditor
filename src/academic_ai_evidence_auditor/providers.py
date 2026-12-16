"""Read-only clients for the Crossref and DataCite public DOI APIs."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .doi import normalize_doi


RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _url_transport(url, headers, timeout):
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except HTTPError as error:
        try:
            return error.code, dict(error.headers.items()) if error.headers else {}, error.read()
        finally:
            error.close()


def _first_string(value):
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
            if isinstance(item, dict):
                candidate = item.get("title") or item.get("name")
                if isinstance(candidate, str) and candidate.strip():
                    return candidate.strip()
    return None


def _year_from_crossref(message):
    for key in ("published-print", "published-online", "issued", "created"):
        value = message.get(key) or {}
        date_parts = value.get("date-parts") or []
        if date_parts and date_parts[0]:
            try:
                return int(date_parts[0][0])
            except (TypeError, ValueError):
                continue
    return None


def _author_name(author):
    if not isinstance(author, dict):
        return None
    if author.get("name"):
        return str(author["name"]).strip() or None
    parts = [str(author.get(key, "")).strip() for key in ("given", "family")]
    return " ".join(part for part in parts if part) or None


def _parse_crossref(payload):
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, dict) or not message.get("DOI"):
        return None
    title_variants = []
    for key in ("title", "original-title"):
        values = message.get(key) or []
        if isinstance(values, str):
            values = [values]
        title_variants.extend(str(value).strip() for value in values if str(value).strip())
    authors = [_author_name(item) for item in (message.get("author") or [])]
    authors = [name for name in authors if name]
    journal = _first_string(message.get("container-title"))
    return {
        "source": "Crossref",
        "doi": str(message["DOI"]),
        "title": title_variants[0] if title_variants else None,
        "title_variants": list(dict.fromkeys(title_variants)),
        "authors": authors,
        "year": _year_from_crossref(message),
        "journal": journal,
        "volume": _first_string(message.get("volume")),
        "issue": _first_string(message.get("issue")),
        "pages": _first_string(message.get("page")),
    }


def _parse_datacite(payload):
    data = payload.get("data") if isinstance(payload, dict) else None
    attributes = data.get("attributes") if isinstance(data, dict) else None
    if not isinstance(attributes, dict) or not attributes.get("doi"):
        return None
    titles = []
    for item in attributes.get("titles") or []:
        if isinstance(item, dict) and item.get("title"):
            titles.append(str(item["title"]).strip())
    creators = attributes.get("creators") or []
    authors = []
    for item in creators:
        if isinstance(item, dict):
            name = item.get("name")
            if name:
                authors.append(str(name).strip())
    container = attributes.get("container") or {}
    if not isinstance(container, dict):
        container = {}
    first_page = container.get("firstPage")
    last_page = container.get("lastPage")
    pages = None
    if first_page and last_page:
        pages = str(first_page) if str(first_page) == str(last_page) else f"{first_page}-{last_page}"
    else:
        pages = first_page or last_page
    try:
        year = int(attributes["publicationYear"]) if attributes.get("publicationYear") else None
    except (TypeError, ValueError):
        year = None
    return {
        "source": "DataCite",
        "doi": str(attributes["doi"]),
        "title": titles[0] if titles else None,
        "title_variants": list(dict.fromkeys(title for title in titles if title)),
        "authors": authors,
        "year": year,
        "journal": _first_string(container.get("title")),
        "volume": _first_string(container.get("volume")),
        "issue": _first_string(container.get("issue")),
        "pages": str(pages) if pages is not None else None,
    }


class RegistryClient:
    """Sequential public-API client with bounded retries and request pacing."""

    def __init__(
        self,
        timeout=8.0,
        max_retries=2,
        base_delay=0.5,
        max_delay=4.0,
        min_interval=0.22,
        mailto=None,
        transport=None,
        sleeper=None,
        clock=None,
        monotonic=None,
    ):
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)
        self.base_delay = float(base_delay)
        self.max_delay = float(max_delay)
        self.min_interval = float(min_interval)
        self.mailto = mailto.strip() if isinstance(mailto, str) and mailto.strip() else None
        self.transport = transport or _url_transport
        self.sleeper = sleeper or time.sleep
        self.clock = clock or utc_now
        self.monotonic = monotonic or time.monotonic
        self._last_request_started = None

    def _headers(self):
        agent = "academic-ai-evidence-auditor/0.1.0 (public metadata lookup)"
        if self.mailto:
            agent += f" (mailto:{self.mailto})"
        return {
            "Accept": "application/json",
            "User-Agent": agent,
        }

    def _pace(self):
        now = self.monotonic()
        if self._last_request_started is not None:
            remaining = self.min_interval - (now - self._last_request_started)
            if remaining > 0:
                self.sleeper(remaining)
        self._last_request_started = self.monotonic()

    def _retry_after(self, headers):
        raw = None
        for key, value in (headers or {}).items():
            if key.lower() == "retry-after":
                raw = value
                break
        if raw is None:
            return None
        try:
            return max(0.0, float(raw))
        except (TypeError, ValueError):
            try:
                when = parsedate_to_datetime(str(raw))
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                remaining = (when - datetime.now(timezone.utc)).total_seconds()
                return max(0.0, remaining)
            except (TypeError, ValueError, OverflowError):
                return None

    def _request(self, source_name, endpoint, path_parameters, query_parameters):
        started_at = None
        attempts = []
        final_status = None
        final_headers = {}
        payload = None
        error_kind = None
        error_message = None
        url = endpoint
        if source_name == "Crossref" and self.mailto:
            url += "?" + urlencode({"mailto": self.mailto})
        headers = self._headers()

        for attempt in range(1, self.max_retries + 2):
            self._pace()
            request_time = self.clock()
            if started_at is None:
                started_at = request_time
            try:
                status, response_headers, body = self.transport(url, headers, self.timeout)
                final_status = int(status)
                final_headers = response_headers or {}
                error_kind = None
                error_message = None
                attempts.append({
                    "attempt": attempt,
                    "request_time_utc": request_time,
                    "http_status": final_status,
                    "error_kind": None,
                })
                if final_status == 200:
                    try:
                        payload = json.loads(body.decode("utf-8"))
                    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                        error_kind = "INVALID_JSON"
                        error_message = str(exc)[:300]
                    break
                if final_status == 404:
                    break
                if final_status in RETRYABLE_STATUSES and attempt <= self.max_retries:
                    delay = self._retry_after(final_headers)
                    if delay is not None and delay > self.max_delay:
                        error_kind = "RATE_LIMITED" if final_status == 429 else "HTTP_ERROR"
                        error_message = (
                            f"HTTP {final_status}; Retry-After exceeds the configured maximum wait "
                            f"of {self.max_delay} seconds, so no early retry was made"
                        )
                        attempts[-1]["error_kind"] = error_kind
                        attempts[-1]["error_message"] = error_message
                        break
                    if delay is None:
                        delay = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
                    self.sleeper(delay)
                    continue
                error_kind = "RATE_LIMITED" if final_status == 429 else (
                    "SERVICE_RESTRICTED" if final_status in (401, 403) else "HTTP_ERROR"
                )
                error_message = f"HTTP {final_status}"
                break
            except (TimeoutError, socket.timeout) as exc:
                error_kind = "TIMEOUT"
                error_message = str(exc)[:300] or "request timed out"
            except (URLError, OSError) as exc:
                error_kind = "NETWORK_ERROR"
                error_message = str(getattr(exc, "reason", exc))[:300]
            attempts.append({
                "attempt": attempt,
                "request_time_utc": request_time,
                "http_status": None,
                "error_kind": error_kind,
                "error_message": error_message,
            })
            if attempt <= self.max_retries:
                self.sleeper(min(self.max_delay, self.base_delay * (2 ** (attempt - 1))))
                continue
            break

        metadata = None
        if final_status == 200 and error_kind is None:
            metadata = _parse_crossref(payload) if source_name == "Crossref" else _parse_datacite(payload)
            if metadata is None:
                error_kind = "INVALID_RESPONSE"
                error_message = "HTTP 200 response did not contain a DOI metadata record"
        source_evidence = {
            "source": source_name,
            "endpoint": endpoint,
            "path_parameters": dict(path_parameters),
            "query_parameters": dict(query_parameters),
            "request_time_utc": started_at or self.clock(),
            "http_status": final_status,
            "attempts": len(attempts),
            "attempt_log": attempts,
            "metadata": metadata,
            "error_kind": error_kind,
            "error_message": error_message,
        }
        return source_evidence, metadata

    def lookup(self, doi):
        """Query both public registries by DOI; never sends citation text."""
        canonical = normalize_doi(doi)
        path_doi = quote(canonical, safe="/")
        crossref = f"https://api.crossref.org/works/{path_doi}"
        datacite = f"https://api.datacite.org/dois/{path_doi}"
        sources = []
        records = []
        for source_name, endpoint in (("Crossref", crossref), ("DataCite", datacite)):
            query = {}
            if source_name == "Crossref" and self.mailto:
                query["mailto"] = self.mailto
            evidence, metadata = self._request(
                source_name, endpoint, {"doi": canonical}, query
            )
            sources.append(evidence)
            if metadata is not None:
                records.append(metadata)
        return {"sources": sources, "records": records}
