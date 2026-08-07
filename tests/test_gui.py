import unittest

from orangevc_xiaozhi_connector.gui import (
    DEFAULT_PORT,
    binding_page_url,
    https_api_base,
    local_api_base,
    tunnel_command,
)


class ConnectorGuiTest(unittest.TestCase):
    def test_tunnel_uses_a_port_separate_from_local_backend(self):
        self.assertEqual(28080, DEFAULT_PORT)

    def test_https_root_uses_api_prefix(self):
        self.assertEqual("https://orange.example/api", https_api_base("orange.example"))

    def test_existing_api_path_is_preserved(self):
        self.assertEqual("https://orange.example/api", https_api_base("https://orange.example/api/"))

    def test_local_project_builds_api_base(self):
        self.assertEqual(
            "http://127.0.0.1:8080/api/v1",
            local_api_base("127.0.0.1", "8080", "api/v1"),
        )

    def test_local_project_accepts_ipv6_loopback(self):
        self.assertEqual(
            "http://[::1]:8080/api",
            local_api_base("::1", "8080", "/api"),
        )

    def test_local_project_rejects_non_loopback_host(self):
        with self.assertRaises(ValueError):
            local_api_base("192.168.1.20", "8080", "/api")

    def test_local_project_rejects_invalid_port(self):
        with self.assertRaises(ValueError):
            local_api_base("localhost", "70000", "/api")

    def test_binding_page_removes_api_suffix(self):
        self.assertEqual(
            "http://127.0.0.1:18080/me/agent-devices",
            binding_page_url("http://127.0.0.1:18080/api"),
        )

    def test_tunnel_command_is_argument_safe(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "orange key.pem"
            key.write_text("test", encoding="utf-8")
            with patch("orangevc_xiaozhi_connector.gui.shutil.which", return_value=r"C:\Windows\ssh.exe"):
                command = tunnel_command("server.example", "connector", str(key), 18080)
        self.assertIn(str(key), command)
        self.assertIn("18080:127.0.0.1:80", command)


if __name__ == "__main__":
    unittest.main()

