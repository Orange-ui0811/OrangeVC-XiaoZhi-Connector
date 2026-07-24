import tempfile
import time
import unittest
from pathlib import Path

from orangevc_xiaozhi_connector.agent import AgentTimeoutError, FakeAgentRouter
from orangevc_xiaozhi_connector.service import BridgeService, RemoteBridgeService
from orangevc_xiaozhi_connector.store import TaskStore


class BridgeServiceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = BridgeService(
            FakeAgentRouter(),
            TaskStore(Path(self.temp.name) / "bridge.db"),
            mock_balance=1000,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_read_only_action_needs_no_confirmation(self):
        result = self.service.prepare("我的配额还有多少")
        self.assertFalse(result["needsConfirmation"])
        self.assertEqual("SUCCEEDED", result["status"])
        self.assertIn("1000", result["spokenMessage"])

    def test_paid_action_requires_confirmation_and_is_idempotent(self):
        prepared = self.service.prepare("帮我生成第一阶段上线体检")
        self.assertTrue(prepared["needsConfirmation"])
        self.assertEqual(50, prepared["quotaCost"])

        first = self.service.confirm(prepared["confirmationId"])
        second = self.service.confirm(prepared["confirmationId"])
        self.assertEqual(first["taskId"], second["taskId"])

        for _ in range(20):
            result = self.service.status(first["taskId"])
            if result["status"] == "SUCCEEDED":
                break
            time.sleep(0.05)
        self.assertEqual("SUCCEEDED", result["status"])

    def test_unsupported_action_does_not_create_task(self):
        result = self.service.prepare("帮我充值一百元")
        self.assertFalse(result["supported"])
        with self.assertRaises(KeyError):
            self.service.status()

    def test_agent_timeout_returns_safe_result_without_task(self):
        class TimeoutRouter:
            def classify(self, instruction):
                raise AgentTimeoutError("test timeout")

        service = BridgeService(
            TimeoutRouter(),
            TaskStore(Path(self.temp.name) / "timeout.db"),
            mock_balance=1000,
        )
        result = service.prepare("测试一条很慢的指令")

        self.assertFalse(result["supported"])
        self.assertEqual("FAILED", result["status"])
        self.assertEqual("AGENT_TIMEOUT", result["errorCode"])
        self.assertEqual(0, result["quotaCost"])
        with self.assertRaises(KeyError):
            service.status()

    def test_remote_service_forwards_classified_action(self):
        class Client:
            def prepare(self, action, parameters, summary):
                return {
                    "status": "SUCCEEDED",
                    "actionKey": action,
                    "spokenMessage": "真实余额是 88 点。",
                }

        service = RemoteBridgeService(FakeAgentRouter(), Client())
        result = service.prepare("我的配额还有多少")

        self.assertEqual("SUCCEEDED", result["status"])
        self.assertEqual("quota.balance.read", result["actionKey"])


if __name__ == "__main__":
    unittest.main()

