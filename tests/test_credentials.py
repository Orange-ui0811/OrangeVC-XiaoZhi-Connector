import unittest

from orangevc_xiaozhi_connector.credentials import (
    validate_orangevc_base_url,
    validate_xiaozhi_endpoint,
)


class CredentialValidationTest(unittest.TestCase):
    def test_accepts_official_wss_endpoint(self):
        value = "wss://api.xiaozhi.me/mcp/?token=" + "test-token"
        self.assertEqual(value, validate_xiaozhi_endpoint(value))

    def test_rejects_http(self):
        with self.assertRaises(ValueError):
            validate_xiaozhi_endpoint("http://api.xiaozhi.me/mcp/?token=x")

    def test_rejects_other_host(self):
        with self.assertRaises(ValueError):
            validate_xiaozhi_endpoint("wss://example.com/mcp/?token=x")

    def test_accepts_other_host_only_in_custom_mode(self):
        endpoint = "wss://voice.example.com/mcp/?token=" + "x"
        self.assertEqual(
            endpoint,
            validate_xiaozhi_endpoint(endpoint, allow_custom=True),
        )

    def test_accepts_https_or_local_http_orangevc(self):
        self.assertEqual(
            "https://orange.example.com",
            validate_orangevc_base_url("https://orange.example.com/"),
        )
        self.assertEqual(
            "http://127.0.0.1:8080",
            validate_orangevc_base_url("http://127.0.0.1:8080"),
        )

    def test_rejects_public_http_orangevc(self):
        with self.assertRaises(ValueError):
            validate_orangevc_base_url("http://orange.example.com")


if __name__ == "__main__":
    unittest.main()

