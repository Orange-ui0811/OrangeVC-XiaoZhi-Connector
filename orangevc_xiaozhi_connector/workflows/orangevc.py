from __future__ import annotations

from typing import Any

from ..adapters.orangevc import OrangeVCAdapter
from ..config import data_dir
from ..conversation import ConversationStore, GuidedConversation, PlatformSessionStore
from ..core import PlatformAdapter, WorkflowProvider


class OrangeVCWorkflowProvider(WorkflowProvider):
    def create_conversation(self, adapter: PlatformAdapter):
        if not isinstance(adapter, OrangeVCAdapter):
            raise TypeError("OrangeVC workflows require OrangeVCAdapter")
        return GuidedConversation(
            adapter.client,
            ConversationStore(data_dir() / "guided-conversation.json"),
            PlatformSessionStore(data_dir() / "platform-session.json"),
        )

    def menu(self) -> list[dict[str, Any]]:
        return [
            {"id": "quota", "label": "查询配额", "cost": 0},
            {"id": "github", "label": "GitHub 榜单", "cost": 0},
            {"id": "trend", "label": "智能分析", "cost": "platform"},
            {"id": "plan", "label": "方案设计", "cost": "platform"},
            {"id": "launch-check", "label": "上线体检", "cost": "platform"},
            {"id": "issues", "label": "开源 Issue", "cost": "mixed"},
            {"id": "tasks", "label": "最近任务", "cost": 0},
            {"id": "notifications", "label": "未读通知", "cost": 0},
        ]
