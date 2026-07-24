import unittest


class CompatibilityTest(unittest.TestCase):
    def test_legacy_package_forwards_public_types(self):
        from orangejd_bridge.client import OrangeJdClient
        from orangevc_xiaozhi_connector.client import OrangeVCClient

        self.assertIs(OrangeJdClient, OrangeVCClient)


if __name__ == "__main__":
    unittest.main()
