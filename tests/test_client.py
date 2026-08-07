import unittest
from unittest.mock import patch

from orangevc_xiaozhi_connector.client import OrangeVCClient


class OrangeVCClientTest(unittest.TestCase):
    def test_probe_uses_read_only_quota_action(self):
        client = OrangeVCClient("https://orange.example/api", "device-token")
        with patch.object(
            client,
            "_request",
            return_value={"status": "SUCCEEDED", "balance": "100"},
        ) as request:
            result = client.probe()

        self.assertEqual("SUCCEEDED", result["status"])
        request.assert_called_once_with(
            "POST",
            "/agent/actions/prepare",
            {
                "action": "quota.balance.read",
                "parameters": {},
                "summary": "连接诊断：读取当前配额",
            },
        )


if __name__ == "__main__":
    unittest.main()
