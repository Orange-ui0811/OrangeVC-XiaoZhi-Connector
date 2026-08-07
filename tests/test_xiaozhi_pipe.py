import json
import tempfile
import unittest
from unittest.mock import patch

from orangevc_xiaozhi_connector.diagnostics import read_runtime_state
from orangevc_xiaozhi_connector.xiaozhi_pipe import (
    _pending_requests,
    _protocol_event,
    _write_protocol_event,
)


class XiaoZhiProtocolDiagnosticsTest(unittest.TestCase):
    def test_records_tool_name_without_arguments(self):
        message = json.dumps({
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "orangevc_agent_prepare",
                "arguments": {
                    "instruction": "sensitive user instruction",
                    "token": "secret",
                },
            },
        })

        event = _protocol_event("xiaozhi-to-mcp", message)

        self.assertEqual("tools/call", event["method"])
        self.assertEqual("orangevc_agent_prepare", event["tool"])
        self.assertNotIn("params", event)
        self.assertNotIn("arguments", event)
        self.assertNotIn("secret", json.dumps(event))

    def test_records_tool_discovery(self):
        event = _protocol_event(
            "xiaozhi-to-mcp",
            '{"jsonrpc":"2.0","id":2,"method":"tools/list"}',
        )

        self.assertEqual("tools/list", event["method"])
        self.assertEqual(2, event["id"])

    def test_tools_list_response_updates_safe_runtime_state(self):
        request = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
        response = json.dumps({
            "jsonrpc": "2.0",
            "id": 2,
            "result": {
                "tools": [
                    {
                        "name": "orangevc_agent_prepare",
                        "description": "contains implementation text",
                        "inputSchema": {"properties": {"token": {"type": "string"}}},
                    },
                    {"name": "orangevc_agent_status"},
                ]
            },
        })

        with tempfile.TemporaryDirectory() as temp:
            with patch.dict("os.environ", {"ORANGEVC_CONNECTOR_HOME": temp}):
                _pending_requests.clear()
                _write_protocol_event("xiaozhi-to-mcp", request)
                _write_protocol_event("mcp-to-xiaozhi", response)
                state = read_runtime_state()
                protocol = (
                    __import__("pathlib").Path(temp) / "mcp-protocol.jsonl"
                ).read_text(encoding="utf-8")

        self.assertEqual(
            ["orangevc_agent_prepare", "orangevc_agent_status"],
            state["toolsDiscovered"],
        )
        self.assertNotIn("implementation text", protocol)
        self.assertNotIn("inputSchema", protocol)

    def test_tool_response_records_success_without_response_content(self):
        request = json.dumps({
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "orangevc_agent_prepare",
                "arguments": {"instruction": "private voice content"},
            },
        })
        response = json.dumps({
            "jsonrpc": "2.0",
            "id": 9,
            "result": {
                "content": [{"type": "text", "text": "private platform response"}],
                "isError": False,
            },
        })

        with tempfile.TemporaryDirectory() as temp:
            with patch.dict("os.environ", {"ORANGEVC_CONNECTOR_HOME": temp}):
                _pending_requests.clear()
                _write_protocol_event("xiaozhi-to-mcp", request)
                _write_protocol_event("mcp-to-xiaozhi", response)
                state = read_runtime_state()
                protocol = (
                    __import__("pathlib").Path(temp) / "mcp-protocol.jsonl"
                ).read_text(encoding="utf-8")

        self.assertEqual("succeeded", state["lastToolCallStatus"])
        self.assertEqual("orangevc_agent_prepare", state["lastToolCall"])
        self.assertNotIn("private voice content", protocol)
        self.assertNotIn("private platform response", protocol)


if __name__ == "__main__":
    unittest.main()
