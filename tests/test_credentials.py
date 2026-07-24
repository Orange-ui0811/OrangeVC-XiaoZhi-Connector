import unittest

import sys
from types import SimpleNamespace
from unittest.mock import patch

from orangevc_xiaozhi_connector.credentials import (
    LEGACY_SERVICE_NAMES,
    ORANGEVC_BASE_URL_KEY,
    SERVICE_NAME,
    migrate_legacy_credentials,
    validate_orangejd_base_url,
    validate_xiaozhi_endpoint,
)


class FakeKeyring:
    class PasswordDeleteError(Exception):
        pass

    errors = SimpleNamespace(PasswordDeleteError=PasswordDeleteError)

    def __init__(self):
        self.values = {}

    def get_password(self, service, key):
        return self.values.get((service, key))

    def set_password(self, service, key, value):
        self.values[(service, key)] = value

    def delete_password(self, service, key):
        if (service, key) not in self.values:
            raise self.PasswordDeleteError()
        del self.values[(service, key)]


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

    def test_accepts_https_or_local_http_orangejd(self):
        self.assertEqual(
            "https://orange.example.com",
            validate_orangejd_base_url("https://orange.example.com/"),
        )
        self.assertEqual(
            "http://127.0.0.1:8080",
            validate_orangejd_base_url("http://127.0.0.1:8080"),
        )

    def test_rejects_public_http_orangejd(self):
        with self.assertRaises(ValueError):
            validate_orangejd_base_url("http://orange.example.com")

    def test_migrates_legacy_credentials_without_exposing_value(self):
        fake = FakeKeyring()
        fake.values[(LEGACY_SERVICE_NAMES[0], "orangejd-base-url")] = (
            "https://orange.example.com/api"
        )
        with patch.dict(sys.modules, {"keyring": fake}):
            migrated = migrate_legacy_credentials()
        self.assertIn(ORANGEVC_BASE_URL_KEY, migrated)
        self.assertEqual(
            "https://orange.example.com/api",
            fake.values[(SERVICE_NAME, ORANGEVC_BASE_URL_KEY)],
        )


if __name__ == "__main__":
    unittest.main()

