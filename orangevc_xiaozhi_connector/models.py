from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ALLOWED_ACTIONS = {
    "quota.balance.read",
    "launch_check.project.list",
    "launch_check.project.create",
    "launch_check.stage.generate",
    "open_source.issue.list",
    "open_source.issue.detail",
    "open_source.issue.job_match",
    "open_source.issue.guide",
    "trend.analysis.generate",
    "plan.phase.generate",
    "agent.task.list",
    "notification.unread.read",
    "leaderboard.github.list",
    "unsupported",
}


@dataclass(frozen=True)
class AgentDecision:
    action: str
    parameters: dict[str, Any] = field(default_factory=dict)
    summary: str = ""

    def validate(self) -> "AgentDecision":
        if self.action not in ALLOWED_ACTIONS:
            raise ValueError(f"不允许的动作: {self.action}")
        if not isinstance(self.parameters, dict):
            raise ValueError("parameters 必须是对象")
        if len(self.summary) > 200:
            raise ValueError("summary 过长")
        return self
