"""DOI input validation and normalization."""

import re
import unicodedata
from urllib.parse import unquote


class DOIFormatError(ValueError):
    """Raised when an input does not have a DOI-shaped identifier."""


_DOI_PATTERN = re.compile(r"10\.\d{4,9}/\S+", re.IGNORECASE)
_PREFIX_PATTERN = re.compile(r"^(?:(?:https?://)?(?:dx\.)?doi\.org/|doi\s*:\s*)", re.IGNORECASE)


def normalize_doi(value):
    """Return a canonical lower-case DOI, or raise DOIFormatError.

    The caller should preserve the original value separately for traceability.
    """
    if value is None:
        raise DOIFormatError("DOI is missing")
    text = unicodedata.normalize("NFKC", str(value)).strip()
    text = _PREFIX_PATTERN.sub("", text, count=1)
    text = unquote(text).strip()
    # Citation punctuation is commonly appended after DOI links.
    while text.endswith((".", ",", ";", ":")):
        text = text[:-1].rstrip()
    if not _DOI_PATTERN.fullmatch(text):
        raise DOIFormatError("DOI must match 10.<4-9 digits>/<non-whitespace suffix>")
    return text.casefold()
