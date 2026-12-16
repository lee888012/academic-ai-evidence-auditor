"""The HTTPError response body must be closed after preserving its evidence."""
from email.message import Message
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from academic_ai_evidence_auditor.providers import _url_transport


class HTTPErrorCleanupTests(unittest.TestCase):
    def test_http_error_body_is_read_and_closed(self):
        body = io.BytesIO(b"not found")
        headers = Message()
        headers["X-Test"] = "value"
        error = HTTPError("https://example.invalid/doi", 404, "Not Found", headers, body)
        with patch("academic_ai_evidence_auditor.providers.urlopen", side_effect=error):
            status, received_headers, received_body = _url_transport(
                "https://example.invalid/doi", {}, 1
            )
        self.assertEqual(status, 404)
        self.assertEqual(received_headers["X-Test"], "value")
        self.assertEqual(received_body, b"not found")
        self.assertTrue(body.closed)


if __name__ == "__main__":
    unittest.main()
