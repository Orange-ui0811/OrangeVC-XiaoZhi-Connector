import unittest

from orangevc_xiaozhi_connector.gui import binding_page_url, https_api_base, tunnel_command


class ConnectorGuiTest(unittest.TestCase):
    def test_https_root_uses_api_prefix(self):
        self.assertEqual("https://orange.example/api", https_api_base("orange.example"))

    def test_existing_api_path_is_preserved(self):
        self.assertEqual("https://orange.example/api", https_api_base("https://orange.example/api/"))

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

