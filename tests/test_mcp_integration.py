import os
import sys
import tempfile
import unittest
import json

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class McpIntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_lists_and_calls_public_tools(self):
        with tempfile.TemporaryDirectory() as temp:
            env = os.environ.copy()
            env["ORANGEVC_CONNECTOR_HOME"] = temp
            env["ORANGEVC_CONNECTOR_AGENT"] = "fake"
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "orangevc_xiaozhi_connector.mcp_server"],
                env=env,
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    initialization = await session.initialize()
                    self.assertEqual(
                        "orangevc-xiaozhi-connector",
                        initialization.serverInfo.name,
                    )
                    listed = await session.list_tools()
                    names = {tool.name for tool in listed.tools}
                    self.assertEqual(
                        {
                            "orangevc_agent_prepare",
                            "orangevc_agent_confirm",
                            "orangevc_agent_status",
                            "orangevc_agent_cancel",
                        },
                        names,
                    )
                    result = await session.call_tool(
                        "orangevc_agent_prepare",
                        {"instruction": "我的 OrangeVC 配额还有多少"},
                    )
                    self.assertFalse(result.isError)
                    if result.structuredContent:
                        payload = result.structuredContent.get("result", result.structuredContent)
                    else:
                        payload = json.loads(result.content[0].text)
                    self.assertEqual("SUCCEEDED", payload["status"])


if __name__ == "__main__":
    unittest.main()

