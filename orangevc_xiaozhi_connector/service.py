from __future__ import annotations

import threading
import time
from datetime import UTC, datetime
from typing import Any

from .agent import AgentRouter, AgentTimeoutError
from .client import OrangeVCApiError
from .conversation import GuidedConversation
from .core import PlatformAdapter, normalize_platform_response
from .store import TaskStore


ACTION_COSTS = {
    "quota.balance.read": 0,
    "launch_check.project.list": 0,
    "launch_check.project.create": 0,
    "launch_check.stage.generate": 50,
    "open_source.issue.list": 0,
    "open_source.issue.detail": 0,
    "open_source.issue.job_match": 50,
    "open_source.issue.guide": 50,
    "trend.analysis.generate": 50,
    "plan.phase.generate": 40,
    "agent.task.list": 0,
    "notification.unread.read": 0,
    "leaderboard.github.list": 0,
}


class BridgeService:
    def __init__(self, router: AgentRouter, store: TaskStore, mock_balance: int = 1000):
        self.router = router
        self.store = store
        self.mock_balance = mock_balance

    def prepare(self, instruction: str) -> dict[str, Any]:
        try:
            decision = self.router.classify(instruction).validate()
        except AgentTimeoutError:
            return self._routing_failure(
                "AGENT_TIMEOUT",
                "本地智能体响应超时。本次没有执行 OrangeVC 操作，也不会扣除配额，请稍后再试。",
            )
        except (RuntimeError, ValueError):
            return self._routing_failure(
                "AGENT_ROUTING_FAILED",
                "本地智能体暂时无法理解这条指令。本次没有执行 OrangeVC 操作，也不会扣除配额。",
            )
        if decision.action == "unsupported":
            return {
                "supported": False,
                "needsConfirmation": False,
                "spokenMessage": decision.summary or "第一阶段暂不支持这项操作",
            }

        cost = ACTION_COSTS[decision.action]
        if decision.action == "quota.balance.read":
            task = self.store.create(
                decision.action,
                decision.parameters,
                decision.summary,
                "SUCCEEDED",
                0,
                self.mock_balance,
                f"你当前有 {self.mock_balance} 点 OrangeVC 配额。",
            )
            return self._response(task, needs_confirmation=False)

        if decision.action == "launch_check.project.list":
            task = self.store.create(
                decision.action,
                decision.parameters,
                decision.summary,
                "SUCCEEDED",
                0,
                self.mock_balance,
                "当前模拟环境有一个上线体检项目：语音测试项目。",
            )
            return self._response(task, needs_confirmation=False)

        if decision.action in {"open_source.issue.list", "open_source.issue.detail"}:
            message = ("模拟环境找到 Issue 编号 12：修复前端无障碍标签。"
                       if decision.action.endswith("list")
                       else f"模拟 Issue {decision.parameters.get('issueId')} 适合前端贡献练习。")
            task = self.store.create(
                decision.action, decision.parameters, decision.summary,
                "SUCCEEDED", 0, self.mock_balance, message,
            )
            return self._response(task, needs_confirmation=False)

        if decision.action in {"agent.task.list", "notification.unread.read"}:
            message = (
                "模拟环境最近没有语音任务。"
                if decision.action == "agent.task.list"
                else "模拟环境当前没有未读通知。"
            )
            task = self.store.create(
                decision.action, decision.parameters, decision.summary,
                "SUCCEEDED", 0, self.mock_balance, message,
            )
            return self._response(task, needs_confirmation=False)

        if decision.action == "leaderboard.github.list":
            task = self.store.create(
                decision.action, decision.parameters, decision.summary,
                "SUCCEEDED", 0, self.mock_balance, "模拟榜单已经返回一个项目。",
            )
            response = self._response(task, needs_confirmation=False)
            response["result"] = {"records": [{
                "name": "orangevc-demo",
                "fullName": "orange/orangevc-demo",
                "descriptionZh": "用于验证语音榜单流程的模拟项目",
                "stars": 100,
                "language": "TypeScript",
            }]}
            return response

        task = self.store.create(
            decision.action,
            decision.parameters,
            decision.summary,
            "PREPARED",
            cost,
            self.mock_balance,
        )
        response = self._response(task, needs_confirmation=True)
        response["confirmationId"] = task["id"]
        response["expiresAt"] = task["expires_at"]
        response["spokenMessage"] = (
            f"准备执行：{decision.summary}。"
            + (f"本次将消耗 {cost} 点配额，请确认是否继续。" if cost else "请确认是否继续。")
        )
        return response

    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        task = self.store.get(confirmation_id)
        if task["status"] in {"QUEUED", "RUNNING", "SUCCEEDED"}:
            return self._response(task, needs_confirmation=False)
        if task["status"] != "PREPARED":
            raise ValueError(f"当前任务状态不能确认: {task['status']}")
        expires_at = datetime.fromisoformat(task["expires_at"])
        if expires_at < datetime.now(UTC):
            task = self.store.update(task["id"], "EXPIRED", "确认已过期，请重新发起操作。")
            return self._response(task, needs_confirmation=False)
        if task["quota_cost"] > task["balance"]:
            task = self.store.update(task["id"], "FAILED", "配额不足，无法开始任务。", "INSUFFICIENT_QUOTA")
            return self._response(task, needs_confirmation=False)

        task = self.store.update(task["id"], "QUEUED", "任务已创建，正在等待执行。")
        threading.Thread(target=self._execute_mock, args=(task["id"],), daemon=True).start()
        return self._response(task, needs_confirmation=False)

    def status(self, task_id: str = "") -> dict[str, Any]:
        task = self.store.get(task_id) if task_id else self.store.latest()
        return self._response(task, needs_confirmation=task["status"] == "PREPARED")

    def cancel(self, task_id: str) -> dict[str, Any]:
        task = self.store.get(task_id)
        if task["status"] not in {"PREPARED", "QUEUED"}:
            raise ValueError("任务已经开始或结束，当前不能取消")
        task = self.store.update(task_id, "CANCELLED", "任务已取消。")
        return self._response(task, needs_confirmation=False)

    def _execute_mock(self, task_id: str) -> None:
        task = self.store.update(task_id, "RUNNING", "任务正在模拟执行。")
        time.sleep(0.25)
        if task["action_key"] == "launch_check.stage.generate":
            message = "模拟上线体检已经完成。正式接入后，完整报告将保存到 OrangeVC。"
        else:
            message = "模拟操作已经完成。"
        self.store.update(task_id, "SUCCEEDED", message)

    @staticmethod
    def _response(task: dict[str, Any], needs_confirmation: bool) -> dict[str, Any]:
        return {
            "supported": True,
            "taskId": task["id"],
            "actionKey": task["action_key"],
            "actionSummary": task["action_summary"],
            "status": task["status"],
            "quotaCost": task["quota_cost"],
            "balance": task["balance"],
            "needsConfirmation": needs_confirmation,
            "spokenMessage": task["spoken_summary"] or task["action_summary"],
        }

    @staticmethod
    def _routing_failure(error_code: str, spoken_message: str) -> dict[str, Any]:
        return {
            "supported": False,
            "status": "FAILED",
            "errorCode": error_code,
            "needsConfirmation": False,
            "quotaCost": 0,
            "spokenMessage": spoken_message,
        }


class RemoteBridgeService:
    def __init__(self, router: AgentRouter, client: PlatformAdapter,
                 conversation: GuidedConversation | None = None):
        self.router = router
        self.client = client
        self.conversation = conversation

    def prepare(self, instruction: str) -> dict[str, Any]:
        if self.conversation:
            try:
                guided = self.conversation.prepare(instruction)
                if guided is not None:
                    return guided
            except (OrangeVCApiError, RuntimeError) as exc:
                return self._api_failure(exc)
        try:
            decision = self.router.classify(instruction).validate()
        except AgentTimeoutError:
            return BridgeService._routing_failure(
                "AGENT_TIMEOUT",
                "本地智能体响应超时。本次没有执行 OrangeVC 操作，也不会扣除配额，请稍后再试。",
            )
        except (RuntimeError, ValueError):
            return BridgeService._routing_failure(
                "AGENT_ROUTING_FAILED",
                "本地智能体暂时无法理解这条指令。本次没有执行 OrangeVC 操作，也不会扣除配额。",
            )
        if decision.action == "unsupported":
            return {
                "supported": False,
                "needsConfirmation": False,
                "spokenMessage": decision.summary or "当前不支持这项操作。",
            }
        try:
            return normalize_platform_response(
                self.client.prepare(decision.action, decision.parameters, decision.summary)
            )
        except (OrangeVCApiError, RuntimeError) as exc:
            return self._api_failure(exc)

    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        try:
            result = self.client.confirm(confirmation_id)
            return self.conversation.observe_confirm(result) if self.conversation else result
        except (OrangeVCApiError, RuntimeError) as exc:
            return self._api_failure(exc)

    def status(self, task_id: str = "") -> dict[str, Any]:
        try:
            result = self.client.status(task_id)
            return self.conversation.observe_status(result) if self.conversation else result
        except (OrangeVCApiError, RuntimeError) as exc:
            return self._api_failure(exc)

    def cancel(self, task_id: str) -> dict[str, Any]:
        try:
            result = self.client.cancel(task_id)
            return self.conversation.observe_cancel(result) if self.conversation else result
        except (OrangeVCApiError, RuntimeError) as exc:
            return self._api_failure(exc)

    @staticmethod
    def _api_failure(exc: Exception) -> dict[str, Any]:
        return {
            "supported": False,
            "status": "FAILED",
            "errorCode": "ORANGEVC_API_ERROR",
            "needsConfirmation": False,
            "quotaCost": 0,
            "spokenMessage": str(exc),
        }
