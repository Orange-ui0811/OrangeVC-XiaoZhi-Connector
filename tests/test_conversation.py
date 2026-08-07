import tempfile
import unittest
from pathlib import Path

from orangevc_xiaozhi_connector.conversation import ConversationStore, GuidedConversation


class FakeClient:
    def __init__(self):
        self.prepared = []
        self.status_result = {}

    def prepare(self, action, parameters, summary):
        self.prepared.append((action, parameters, summary))
        if action == "leaderboard.github.list":
            return {
                "supported": True,
                "taskId": f"task-{len(self.prepared)}",
                "actionKey": action,
                "status": "SUCCEEDED",
                "quotaCost": 0,
                "needsConfirmation": False,
                "spokenMessage": "已经找到项目",
                "result": {"records": [
                    {
                        "name": "open-agent",
                        "fullName": "orange/open-agent",
                        "descriptionZh": "一个开源智能体工作流项目",
                        "stars": 1234,
                        "language": "TypeScript",
                    },
                    {
                        "name": "rag-kit",
                        "fullName": "orange/rag-kit",
                        "descriptionZh": "一个检索增强工具包",
                        "stars": 900,
                        "language": "Python",
                    },
                ]},
            }
        return {
            "supported": True,
            "taskId": f"task-{len(self.prepared)}",
            "actionKey": action,
            "status": "PREPARED",
            "quotaCost": 50,
            "needsConfirmation": True,
            "confirmationId": f"task-{len(self.prepared)}",
            "spokenMessage": "请确认",
        }

    def confirm(self, task_id):
        action = self.prepared[-1][0]
        return {"taskId": task_id, "actionKey": action, "status": "QUEUED"}

    def status(self, task_id=""):
        return self.status_result

    def cancel(self, task_id):
        return {"taskId": task_id, "status": "CANCELLED"}


class GuidedConversationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.client = FakeClient()
        self.service = GuidedConversation(
            self.client,
            ConversationStore(Path(self.temp.name) / "conversation.json"),
        )
        self.service.prepare("可以使用 OrangeVC 平台了吗")

    def tearDown(self):
        self.temp.cleanup()

    def test_collects_profile_without_using_the_router(self):
        result = self.service.prepare("我要进行趋势分析")
        self.assertTrue(result["awaitingInput"])
        self.assertIn("AI智能体", result["displayOptions"])

        self.service.prepare("AI智能体和RAG检索增强")
        self.service.prepare("为了学习和求职")
        self.service.prepare("新手入门")
        self.service.prepare("Python和TypeScript")
        result = self.service.prepare("每周五到十小时")
        self.assertIn("是否开始", result["spokenMessage"])

        prepared = self.service.prepare("开始分析")
        self.assertEqual("PREPARED", prepared["status"])
        action, parameters, _ = self.client.prepared[-1]
        self.assertEqual("trend.profile.generate", action)
        self.assertEqual(["AI智能体", "RAG检索增强"], parameters["topics"])
        self.assertEqual(["Python", "TypeScript"], parameters["languages"])

    def test_platform_requires_activation_and_lists_every_available_feature(self):
        self.service.platform_store.clear()
        self.service.platform_active = False
        self.service.store.clear()

        locked = self.service.prepare("帮我查询配额")
        self.assertIn("可以使用 OrangeVC 平台了吗", locked["spokenMessage"])
        locked_notification = self.service.prepare("我有多少未读通知")
        self.assertIn("可以使用 OrangeVC 平台了吗", locked_notification["spokenMessage"])

        menu = self.service.prepare("可以使用 OrangeVC 平台了吗")
        self.assertIn("可以使用了，你想使用什么功能呢", menu["spokenMessage"])
        self.assertIn("智能分析", menu["displayOptions"])
        self.assertIn("最近语音任务", menu["displayOptions"])
        self.assertIn("未读通知", menu["displayOptions"])
        self.assertIn("GitHub 榜单", menu["displayOptions"])

    def test_platform_activation_accepts_natural_voice_variants(self):
        variants = (
            "我可以使用 OrangeVC 平台功能了吗",
            "OrangeVC 平台现在是否可用",
            "这里支持使用 OrangeVC 平台吗",
            "帮我连接 OrangeVC 平台",
            "我能用 Orange VC 平台吗",
            "启用 OrangeVC 平台功能",
            "确认当前平台是否支持操作",
            "激活平台能力",
        )

        for message in variants:
            with self.subTest(message=message):
                self.service.platform_store.clear()
                self.service.platform_active = False
                self.service.store.clear()
                result = self.service.prepare(message)
                self.assertIn("可以使用了", result["spokenMessage"])
                self.assertTrue(result["awaitingInput"])

        unrelated = self.service._is_platform_activation("帮我设计一个电商平台")
        self.assertFalse(unrelated)

    def test_platform_activation_survives_mcp_process_recreation(self):
        first = self.service.prepare("可以使用 OrangeVC 平台了吗")
        self.assertIn("你想使用什么功能", first["spokenMessage"])

        recreated = GuidedConversation(
            self.client,
            ConversationStore(Path(self.temp.name) / "conversation.json"),
        )
        result = recreated.prepare("GitHub 榜单")

        self.assertIn("本周涨星最快", result["displayOptions"])

    def test_github_leaderboard_guides_period_topic_and_reads_selected_card(self):
        period = self.service.prepare("GitHub 榜单")
        self.assertIn("本周涨星最快", period["displayOptions"])

        topic = self.service.prepare("本周最新")
        self.assertIn("AI 智能体", topic["displayOptions"])

        choices = self.service.prepare("AI 智能体")
        self.assertEqual("leaderboard.github.list", self.client.prepared[-1][0])
        self.assertEqual("new", self.client.prepared[-1][1]["period"])
        self.assertEqual("ai-agents", self.client.prepared[-1][1]["topicName"])
        self.assertEqual(["1. open-agent", "2. rag-kit"], choices["displayOptions"])

        card = self.service.prepare("第二个")
        self.assertIn("rag-kit", card["spokenMessage"])
        self.assertIn("900", card["spokenMessage"])
        self.assertIn("Python", card["spokenMessage"])

    def test_direct_plan_from_menu_collects_one_complete_description(self):
        prompt = self.service.prepare("方案设计")
        self.assertIn("项目目标", prompt["spokenMessage"])

        prepared = self.service.prepare("为刚入门开发者设计一个能够发现开源任务并生成学习路线的平台")

        self.assertEqual("PREPARED", prepared["status"])
        action, parameters, _ = self.client.prepared[-1]
        self.assertEqual("plan.phase.generate", action)
        self.assertEqual(1, parameters["phase"])
        self.assertIn("开源任务", parameters["summary"])

    def test_menu_can_query_new_read_only_features(self):
        recent = self.service.prepare("最近语音任务")
        self.assertEqual("agent.task.list", self.client.prepared[-1][0])
        self.assertEqual("PREPARED", recent["status"])

        self.service.prepare("功能菜单")
        unread = self.service.prepare("未读通知")
        self.assertEqual("notification.unread.read", self.client.prepared[-1][0])
        self.assertEqual("PREPARED", unread["status"])

    def test_running_analysis_locks_other_orangevc_actions_and_lists_results(self):
        self._prepare_trend()
        running = self.service.prepare("确认继续")
        self.assertTrue(running["busy"])

        self.client.status_result = {
            "taskId": "task-1",
            "actionKey": "trend.profile.generate",
            "status": "RUNNING",
        }
        blocked = self.service.prepare("帮我查询配额")
        self.assertTrue(blocked["busy"])
        self.assertIn("不能开始其他", blocked["spokenMessage"])

        self.client.status_result = {
            "taskId": "task-1",
            "actionKey": "trend.profile.generate",
            "status": "SUCCEEDED",
            "result": {"recommendations": [
                {"name": "AI 工作流平台", "description": "构建可组合的智能体工作流。", "difficulty": "入门"},
                {"name": "知识库问答工具", "description": "使用 RAG 完成知识检索。", "difficulty": "中等"},
            ]},
        }
        completed = self.service.prepare("分析完成了吗")
        self.assertEqual(2, len(completed["displayOptions"]))
        self.assertIn("是否需要我读", completed["spokenMessage"])

        read_result = self.service.prepare("读给我听")
        self.assertIn("知识库问答工具", read_result["spokenMessage"])

        selected = self.service.prepare("第二个")
        self.assertIn("知识库问答工具", selected["spokenMessage"])
        self.assertIn("一键导入", selected["spokenMessage"])

    def test_selected_recommendation_imports_analysis_and_prepares_plan_directly(self):
        self._complete_and_select_trend()
        prepared = self.service.prepare("导入方案设计")
        self.assertEqual("PREPARED", prepared["status"])
        action, parameters, _ = self.client.prepared[-1]
        self.assertEqual("plan.phase.generate", action)
        self.assertEqual(1, parameters["phase"])
        self.assertIn("用户画像", parameters["summary"])
        self.assertIn("AI 工作流平台", parameters["summary"])
        self.assertNotIn("目标用户与场景：", parameters["summary"])

    def test_legacy_plan_question_resumes_at_price_confirmation(self):
        self._complete_and_select_trend()
        state = self.service.store.load()
        state["step"] = "PLAN_AUDIENCE"
        self.service.store.save(state)

        prepared = self.service.prepare("这是我刚才准备回答的目标用户")

        self.assertEqual("PREPARED", prepared["status"])
        self.assertEqual("plan.phase.generate", self.client.prepared[-1][0])

    def test_analysis_can_skip_reading_and_still_choose_a_project(self):
        self._prepare_trend()
        self.service.prepare("确认继续")
        self.client.status_result = {
            "taskId": "task-1",
            "actionKey": "trend.profile.generate",
            "status": "SUCCEEDED",
            "result": {"recommendations": [
                {"name": "AI 工作流平台", "description": "构建智能体工作流。"},
            ]},
        }
        self.service.prepare("完成了吗")
        skipped = self.service.prepare("不用读")
        self.assertIn("显示在屏幕", skipped["spokenMessage"])
        self.assertEqual(["1. AI 工作流平台"], skipped["displayOptions"])

    def test_each_plan_phase_asks_to_read_before_offering_the_next_phase(self):
        self._complete_and_select_trend()
        self.service.prepare("导入方案设计")
        self.service.prepare("确认继续")
        self.client.status_result = {
            "taskId": "task-2",
            "actionKey": "plan.phase.generate",
            "status": "SUCCEEDED",
            "result": {"phase": 1, "content": "第一阶段完整设计内容"},
        }
        completed = self.service.prepare("完成了吗")
        self.assertIn("是否需要我读", completed["spokenMessage"])

        read_result = self.service.prepare("读给我听")
        self.assertIn("第一阶段完整设计内容", read_result["spokenMessage"])
        self.assertIn("是否进入方案设计第 2 阶段", read_result["spokenMessage"])

        prepared = self.service.prepare("进入第二阶段")
        self.assertEqual("PREPARED", prepared["status"])
        action, parameters, _ = self.client.prepared[-1]
        self.assertEqual("plan.phase.generate", action)
        self.assertEqual(2, parameters["phase"])

    def test_last_plan_phase_closes_only_after_read_choice(self):
        self._complete_and_select_trend()
        self.service.prepare("导入方案设计")
        state = self.service.store.load()
        state["step"] = "PLAN_RUNNING"
        state["data"]["planPhase"] = 4
        state["taskId"] = "task-4"
        self.service.store.save(state)
        self.client.status_result = {
            "taskId": "task-4",
            "actionKey": "plan.phase.generate",
            "status": "SUCCEEDED",
            "result": {"phase": 4, "content": "第四阶段任务计划"},
        }
        completed = self.service.prepare("完成了吗")
        self.assertIn("是否需要我读", completed["spokenMessage"])
        finished = self.service.prepare("不读")
        self.assertEqual("SUCCEEDED", finished["status"])
        self.assertIn("全部完成", finished["spokenMessage"])
        self.assertEqual({}, self.service.store.load())

    def _prepare_trend(self):
        self.service.prepare("我要进行智能分析")
        self.service.prepare("AI智能体")
        self.service.prepare("学习")
        self.service.prepare("新手入门")
        self.service.prepare("Python")
        self.service.prepare("每周五小时")
        self.service.prepare("开始分析")

    def _complete_and_select_trend(self):
        self._prepare_trend()
        self.service.prepare("确认继续")
        self.client.status_result = {
            "taskId": "task-1",
            "actionKey": "trend.profile.generate",
            "status": "SUCCEEDED",
            "result": {"recommendations": [{
                "name": "AI 工作流平台",
                "description": "构建可组合的智能体工作流。",
                "difficulty": "入门",
                "prerequisites": "Python",
            }]},
        }
        self.service.prepare("完成了吗")
        self.service.prepare("不读")
        self.service.prepare("第一个")


if __name__ == "__main__":
    unittest.main()

