import logging
import unittest

from orangevc_xiaozhi_connector.security import RedactingFilter, redact


class SecurityTest(unittest.TestCase):
    def test_redacts_headers_query_tokens_and_device_tokens(self):
        header_secret = "secret" + "-value"
        query_secret = "query" + "-secret"
        api_secret = "key" + "-secret"
        device_secret = "ojd_" + "abcdefghijklmnopqrstuvwxyz"
        message = (
            f"Authorization: Bearer {header_secret} "
            f"https://example.test/mcp?token={query_secret} "
            f"api_key={api_secret} {device_secret}"
        )
        cleaned = redact(message)
        self.assertNotIn(header_secret, cleaned)
        self.assertNotIn(query_secret, cleaned)
        self.assertNotIn(api_secret, cleaned)
        self.assertNotIn(device_secret, cleaned)

    def test_logging_filter_redacts_formatted_arguments(self):
        record = logging.LogRecord(
            "test", logging.INFO, __file__, 1, "token=%s", ("sec" + "ret",), None
        )
        self.assertTrue(RedactingFilter().filter(record))
        self.assertNotIn("sec" + "ret", record.getMessage())


if __name__ == "__main__":
    unittest.main()
