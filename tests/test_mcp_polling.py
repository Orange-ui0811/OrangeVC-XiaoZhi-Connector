import unittest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault(
    "ORANGEVC_CONNECTOR_HOME",
    str(Path(tempfile.gettempdir()) / "orangevc-connector-mcp-tests"),
)

from orangevc_xiaozhi_connector import mcp_server


class SequenceService:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.calls = 0

    def status(self, task_id):
        self.calls += 1
        if len(self.statuses) > 1:
            return self.statuses.pop(0)
        return self.statuses[0]


class McpPollingTest(unittest.IsolatedAsyncioTestCase):
    def test_running_response_requires_same_turn_polling(self):
        result = mcp_server._polling_response({
            "taskId": "task-1",
            "status": "RUNNING",
            "spokenMessage": "仍在生成",
        })

        self.assertTrue(result["autoPoll"])
        self.assertIn("不要等待用户", result["assistantInstruction"])
        self.assertIn("orangevc_agent_status", result["assistantInstruction"])

    async def test_long_poll_returns_completion_without_user_request(self):
        service = SequenceService([
            {"taskId": "task-1", "status": "RUNNING"},
            {"taskId": "task-1", "status": "SUCCEEDED", "spokenMessage": "生成好了"},
        ])
        with (
            patch.object(mcp_server, "service", service),
            patch.object(mcp_server, "STATUS_LONG_POLL_SECONDS", 1),
            patch.object(mcp_server, "STATUS_POLL_INTERVAL_SECONDS", 0),
        ):
            result = await mcp_server._long_poll_status("task-1")

        self.assertEqual(2, service.calls)
        self.assertFalse(result["autoPoll"])
        self.assertEqual("生成好了", result["spokenMessage"])
        self.assertIn("主动", result["assistantInstruction"])

    async def test_long_poll_requests_another_poll_when_still_running(self):
        service = SequenceService([
            {"taskId": "task-2", "status": "RUNNING", "spokenMessage": "仍在生成"},
        ])
        with (
            patch.object(mcp_server, "service", service),
            patch.object(mcp_server, "STATUS_LONG_POLL_SECONDS", 0),
        ):
            result = await mcp_server._long_poll_status("task-2")

        self.assertTrue(result["autoPoll"])
        self.assertEqual("task-2", result["taskId"])


if __name__ == "__main__":
    unittest.main()

