from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from mcp.server.fastmcp import FastMCP

from .agent import ClaudeCodeRouter, OpenAiCompatibleRouter, RuleFirstRouter
from .adapters.orangevc import OrangeVCAdapter
from .config import Settings, data_dir
from .credentials import load_local_model_api_key, load_orangevc_credentials
from .service import BridgeService, RemoteBridgeService
from .store import TaskStore
from .workflows import OrangeVCWorkflowProvider


def create_service():
    settings = Settings.load()
    mode = os.environ.get(
        "ORANGEVC_CONNECTOR_AGENT",
        settings.agent_mode,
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
        router = (
            ClaudeCodeRouter(settings.claude_command)
            if mode == "claude"
            else RuleFirstRouter()
        )
    backend = os.environ.get(
        "ORANGEVC_CONNECTOR_BACKEND",
        "fake",
    ).lower()
    if backend == "remote":
        base_url, token = load_orangevc_credentials()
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
                "任务尚未完成。不要等待用户询问，也不要结束本轮对话；"
                "请继续调用 orangevc_agent_status，并沿用当前 taskId。"
            ),
        })
    else:
        response["autoPoll"] = False
        response["assistantInstruction"] = (
            "任务已经结束。请主动向用户播报 spokenMessage，"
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
    """处理用户对 OrangeVC 平台的全部语音请求。

    用户提到 OrangeVC、平台功能、配额、趋势分析、方案设计、上线体检、
    GitHub 榜单、Issue、任务或通知时，必须调用本工具，不能直接回答没有该功能。
    用户询问“可以使用 OrangeVC 平台了吗”时，将用户原话作为 instruction 调用本工具。
    每次调用后必须原样播报 spokenMessage，并在设备支持时显示 displayOptions。
    返回 awaitingInput=true 时，继续把用户下一句回答传给本工具。
    返回 needsConfirmation=true 时，先向用户播报确认内容，再调用确认工具。
    """
    result = await asyncio.to_thread(service.prepare, instruction)
    response = dict(result)
    response.setdefault(
        "assistantInstruction",
        "请原样播报 spokenMessage；如有 displayOptions，请向用户列出并等待选择。",
    )
    return response


@mcp.tool()
async def orangevc_agent_confirm(confirmation_id: str) -> dict:
    """确认用户已经明确同意的 OrangeVC 付费或写入操作。

    只有用户明确确认后才能调用。返回 autoPoll=true 时，立即使用 taskId
    调用 orangevc_agent_status，不要等待用户再次询问。
    """
    result = await asyncio.to_thread(service.confirm, confirmation_id)
    return _polling_response(result)


@mcp.tool()
async def orangevc_agent_status(task_id: str = "") -> dict:
    """查询并等待 OrangeVC 异步任务完成。

    如果 autoPoll=true，继续使用相同 taskId 调用本工具；不要让用户反复询问。
    完成后主动播报 spokenMessage，并按 displayOptions 继续流程。
    """
    return await _long_poll_status(task_id)


@mcp.tool()
async def orangevc_agent_cancel(task_id: str) -> dict:
    """取消仍处于准备中或排队中的 OrangeVC 任务。"""
    return await asyncio.to_thread(service.cancel, task_id)


if __name__ == "__main__":
    mcp.run()
