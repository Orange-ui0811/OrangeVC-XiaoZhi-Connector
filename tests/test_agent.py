import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from orangevc_xiaozhi_connector.agent import ClaudeCodeRouter, FakeAgentRouter, OpenAiCompatibleRouter


class FakeAgentRouterTest(unittest.TestCase):
    def test_routes_balance(self):
        decision = FakeAgentRouter().classify("我的配额还有多少")
        self.assertEqual("quota.balance.read", decision.action)

    def test_routes_recent_voice_tasks(self):
        decision = FakeAgentRouter().classify("查看最近语音任务")
        self.assertEqual("agent.task.list", decision.action)
        self.assertEqual(5, decision.parameters["limit"])

    def test_routes_unread_notifications(self):
        decision = FakeAgentRouter().classify("我有多少未读通知")
        self.assertEqual("notification.unread.read", decision.action)

    def test_routes_github_leaderboard(self):
        decision = FakeAgentRouter().classify("查看 GitHub 全时段最热门项目榜单")
        self.assertEqual("leaderboard.github.list", decision.action)
        self.assertEqual("all", decision.parameters["period"])

    def test_routes_paid_launch_check(self):
        decision = FakeAgentRouter().classify("帮我生成第一阶段上线体检")
        self.assertEqual("launch_check.stage.generate", decision.action)

    def test_routes_issue_guide_with_platform_id(self):
        decision = FakeAgentRouter().classify("为 Issue 编号 27 生成贡献指南")
        self.assertEqual("open_source.issue.guide", decision.action)
        self.assertEqual(27, decision.parameters["issueId"])

    def test_issue_paid_action_requires_platform_id(self):
        decision = FakeAgentRouter().classify("帮我生成开源 Issue 贡献指南")
        self.assertEqual("unsupported", decision.action)

    def test_routes_trend_analysis(self):
        decision = FakeAgentRouter().classify("帮我分析 React 服务端组件的发展趋势")
        self.assertEqual("trend.analysis.generate", decision.action)
        self.assertIn("React", decision.parameters["question"])

    def test_routes_follow_up_plan_phase(self):
        decision = FakeAgentRouter().classify("继续生成方案设计第二阶段")
        self.assertEqual("plan.phase.generate", decision.action)
        self.assertEqual(2, decision.parameters["phase"])
        self.assertNotIn("summary", decision.parameters)

    def test_rejects_unknown_action_payload(self):
        with self.assertRaises(ValueError):
            from orangevc_xiaozhi_connector.models import AgentDecision
            AgentDecision("shell.run", {}, "dangerous").validate()

    def test_extracts_claude_structured_output(self):
        stdout = json.dumps({
            "structured_output": {
                "action": "quota.balance.read",
                "parameters": {},
                "summary": "查询余额",
            }
        })
        payload = ClaudeCodeRouter._extract_payload(stdout)
        self.assertEqual("quota.balance.read", payload["action"])

    def test_windows_command_shim_is_invoked_directly(self):
        router = object.__new__(ClaudeCodeRouter)
        router.claude_command = r"C:\Tools\claude.cmd"
        self.assertEqual([router.claude_command], router._command_prefix())

    @patch("orangevc_xiaozhi_connector.agent.subprocess.run")
    def test_claude_process_is_started_without_a_console_window(self, run):
        router = object.__new__(ClaudeCodeRouter)
        router.claude_command = r"C:\Tools\claude.cmd"
        router.timeout_seconds = 5
        with tempfile.TemporaryDirectory() as directory:
            router.workdir = Path(directory)
            run.return_value = SimpleNamespace(
                returncode=0,
                stderr="",
                stdout=json.dumps({"structured_output": {
                    "action": "quota.balance.read",
                    "parameters": {},
                    "summary": "查询余额",
                }}),
            )
            router.classify("查询余额")

        self.assertEqual(
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
            run.call_args.kwargs["creationflags"],
        )

    @patch("orangevc_xiaozhi_connector.agent.urllib.request.urlopen")
    def test_openai_compatible_router_uses_structured_api_response(self, urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": json.dumps({
                "action": "quota.balance.read",
                "parameters": {},
                "summary": "查询配额",
            })}}]
        }).encode("utf-8")
        urlopen.return_value.__enter__.return_value = response

        decision = OpenAiCompatibleRouter(
            "https://api.example.com/v1", "test-api-key", "test-model"
        ).classify("查询配额")

        self.assertEqual("quota.balance.read", decision.action)


if __name__ == "__main__":
    unittest.main()

