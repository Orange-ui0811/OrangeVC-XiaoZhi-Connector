from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from mcp.server.fastmcp import FastMCP

from .agent import ClaudeCodeRouter, OpenAiCompatibleRouter, RuleFirstRouter
from .adapters.orangevc import OrangeVCAdapter
from .config import Settings, data_dir
from .credentials import load_local_model_api_key, load_orangejd_credentials
from .service import BridgeService, RemoteBridgeService
from .store import TaskStore
from .workflows import OrangeVCWorkflowProvider


def create_service():
    settings = Settings.load()
    mode = os.environ.get(
        "ORANGEVC_CONNECTOR_AGENT",
        os.environ.get("ORANGEJD_BRIDGE_AGENT", settings.agent_mode),
    ).lower()
    if mode == "api":
        router = RuleFirstRouter(
            OpenAiCompatibleRouter(
                settings.local_model_endpoint,
                load_local_model_api_key(),
                settings.local_model_name,
            )
        )
    else:
        router = ClaudeCodeRouter(settings.claude_command) if mode == "claude" else RuleFirstRouter()
    backend = os.environ.get(
        "ORANGEVC_CONNECTOR_BACKEND",
        os.environ.get("ORANGEJD_BRIDGE_BACKEND", "fake"),
    ).lower()
    if backend == "remote":
        base_url, token = load_orangejd_credentials()
        adapter = OrangeVCAdapter(base_url, token)
        conversation = OrangeVCWorkflowProvider().create_conversation(adapter)
        return RemoteBridgeService(router, adapter, conversation)
    store = TaskStore(data_dir() / "bridge.db")
    return BridgeService(router, store, settings.mock_balance)


mcp = FastMCP("orangevc-xiaozhi-connector")
service = create_service()

RUNNING_STATUSES = {"QUEUED", "RUNNING"}
STATUS_LONG_POLL_SECONDS = 18
STATUS_POLL_INTERVAL_SECONDS = 2


def _polling_response(result: dict[str, Any]) -> dict[str, Any]:
    response = dict(result)
    status = str(response.get("status", ""))
    if status in RUNNING_STATUSES:
        response.update({
            "autoPoll": True,
            "pollAfterSeconds": 1,
            "displayText": response.get("displayText") or "OrangeVC 仍在生成中",
            "assistantInstruction": (
                "任务尚未完成。不要等待用户询问，不要结束本轮对话；"
                "请立即再次调用 orangevc_agent_status，并沿用当前 taskId。"
            ),
        })
    else:
        response["autoPoll"] = False
        response["assistantInstruction"] = (
            "任务已经结束。现在主动向用户播报 spokenMessage，"
            "并根据 displayOptions 继续当前语音流程。"
        )
    return response


async def _long_poll_status(task_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + STATUS_LONG_POLL_SECONDS
    while True:
        result = await asyncio.to_thread(service.status, task_id)
        if str(result.get("status", "")) not in RUNNING_STATUSES:
            return _polling_response(result)
        if time.monotonic() >= deadline:
            return _polling_response(result)
        await asyncio.sleep(STATUS_POLL_INTERVAL_SECONDS)


@mcp.tool()
async def orangevc_agent_prepare(instruction: str) -> dict:
    """Prepare a safe OrangeVC action from the user's Chinese voice instruction.

    Paid or state-changing actions are not executed immediately. Return the exact
    spokenMessage to the user and wait for explicit confirmation. When the result
    has awaitingInput=true, call this same tool with the user's next answer so the
    guided OrangeVC workflow can continue. Show displayOptions on the device when
    possible, and do not start unrelated OrangeVC work while busy=true.
    OrangeVC platform actions remain locked after each bridge connection until the
    user asks "可以使用 OrangeVC 平台了吗".
    """
    return await asyncio.to_thread(service.prepare, instruction)


@mcp.tool()
async def orangevc_agent_confirm(confirmation_id: str) -> dict:
    """Confirm a prepared OrangeVC action.

    If the returned autoPoll is true, immediately call orangevc_agent_status with
    the returned taskId in the same conversation turn. Do not wait for the user
    to ask whether generation has completed.
    """
    result = await asyncio.to_thread(service.confirm, confirmation_id)
    return _polling_response(result)


@mcp.tool()
async def orangevc_agent_status(task_id: str = "") -> dict:
    """Wait briefly for a task and return its latest status.

    This tool long-polls within the XiaoZhi tool timeout. If autoPoll remains true,
    immediately call this tool again with the same taskId without asking the user
    to speak. Repeat until autoPoll is false, then proactively speak spokenMessage
    and continue with displayOptions when present.
    """
    return await _long_poll_status(task_id)


@mcp.tool()
async def orangevc_agent_cancel(task_id: str) -> dict:
    """Cancel a task only while it is prepared or queued."""
    return await asyncio.to_thread(service.cancel, task_id)


if __name__ == "__main__":
    mcp.run()
