import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from orangevc_xiaozhi_connector.diagnostics import (
    REQUIRED_TOOLS,
    bridge_summary,
    diagnostic_lines,
    last_tool_call_summary,
    read_runtime_state,
    tool_discovery_summary,
    write_runtime_state,
)


class ConnectorDiagnosticsTest(unittest.TestCase):
    def test_reads_complete_connection_state(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict("os.environ", {"ORANGEVC_CONNECTOR_HOME": temp}):
                write_runtime_state(
                    bridgeState="connected",
                    mcpState="tools_ready",
                    toolsDiscovered=list(REQUIRED_TOOLS),
                    lastToolCall="orangevc_agent_prepare",
                    lastToolCallAt=datetime.now(timezone.utc).isoformat(),
                    lastToolCallStatus="succeeded",
                )
                state = read_runtime_state()

        self.assertFalse(state["stale"])
        self.assertEqual("已连接", bridge_summary(state, True))
        self.assertEqual("已发现 4/4", tool_discovery_summary(state))
        self.assertIn("准备操作 · 成功", last_tool_call_summary(state))

    def test_marks_old_state_as_stale(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict("os.environ", {"ORANGEVC_CONNECTOR_HOME": temp}):
                write_runtime_state(bridgeState="connected")
                future = datetime.now(timezone.utc) + timedelta(minutes=3)
                state = read_runtime_state(now=future)

        self.assertTrue(state["stale"])
        self.assertEqual("状态已过期", bridge_summary(state, True))

    def test_diagnostic_summary_does_not_include_credentials(self):
        state = {
            "bridgeState": "connected",
            "mcpState": "tools_ready",
            "toolsDiscovered": list(REQUIRED_TOOLS),
            "lastToolCall": "",
            "lastError": "",
            "stale": False,
        }
        summary = "\n".join(
            diagnostic_lines(
                state,
                process_running=True,
                platform_status="接口正常",
            )
        )

        self.assertIn("OrangeVC 平台：接口正常", summary)
        self.assertIn("工具发现：已发现 4/4", summary)
        self.assertNotIn("token", summary.lower())


if __name__ == "__main__":
    unittest.main()
