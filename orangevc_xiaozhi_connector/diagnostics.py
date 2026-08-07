from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import data_dir


REQUIRED_TOOLS = (
    "orangevc_agent_prepare",
    "orangevc_agent_confirm",
    "orangevc_agent_status",
    "orangevc_agent_cancel",
)
RUNTIME_STATE_FILE = "connection-state.json"
RUNTIME_STATE_MAX_AGE_SECONDS = 90


def runtime_state_path() -> Path:
    return data_dir() / RUNTIME_STATE_FILE


def write_runtime_state(**changes: Any) -> dict[str, Any]:
    path = runtime_state_path()
    state = _read_json(path)
    state.update(changes)
    state["schemaVersion"] = 1
    state["updatedAt"] = datetime.now(timezone.utc).isoformat()
    temporary = path.with_name(
        f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)
    return state


def read_runtime_state(now: datetime | None = None) -> dict[str, Any]:
    state = _read_json(runtime_state_path())
    state.setdefault("bridgeState", "stopped")
    state.setdefault("mcpState", "waiting")
    state.setdefault("toolsDiscovered", [])
    state.setdefault("lastToolCall", "")
    state.setdefault("lastToolCallAt", "")
    state.setdefault("lastError", "")
    state["stale"] = _is_stale(state.get("updatedAt"), now)
    return state


def tool_discovery_summary(state: dict[str, Any]) -> str:
    discovered = {
        str(name) for name in state.get("toolsDiscovered", [])
        if isinstance(name, str)
    }
    count = len(discovered.intersection(REQUIRED_TOOLS))
    if count == len(REQUIRED_TOOLS):
        return f"已发现 {count}/{len(REQUIRED_TOOLS)}"
    if state.get("mcpState") in {"listing_tools", "initialized"}:
        return f"等待发现（{count}/{len(REQUIRED_TOOLS)}）"
    return f"尚未发现（{count}/{len(REQUIRED_TOOLS)}）"


def last_tool_call_summary(state: dict[str, Any]) -> str:
    tool = str(state.get("lastToolCall") or "")
    if not tool:
        return "从未调用"
    label = {
        "orangevc_agent_prepare": "准备操作",
        "orangevc_agent_confirm": "确认执行",
        "orangevc_agent_status": "查询状态",
        "orangevc_agent_cancel": "取消任务",
    }.get(tool, tool)
    result = {
        "received": "处理中",
        "succeeded": "成功",
        "failed": "失败",
    }.get(str(state.get("lastToolCallStatus") or ""), "")
    called_at = _local_time(str(state.get("lastToolCallAt") or ""))
    parts = [label]
    if result:
        parts.append(result)
    if called_at:
        parts.append(called_at)
    return " · ".join(parts)


def bridge_summary(state: dict[str, Any], process_running: bool) -> str:
    if not process_running:
        return "未启动"
    if state.get("stale"):
        return "状态已过期"
    return {
        "connecting": "正在连接",
        "connected": "已连接",
        "retrying": "连接中断，正在重试",
        "stopped": "已停止",
    }.get(str(state.get("bridgeState")), "正在启动")


def diagnostic_lines(
    state: dict[str, Any],
    *,
    process_running: bool,
    platform_status: str,
) -> list[str]:
    return [
        f"OrangeVC 平台：{platform_status}",
        f"小智 MCP：{bridge_summary(state, process_running)}",
        f"MCP 协议：{_mcp_summary(state)}",
        f"工具发现：{tool_discovery_summary(state)}",
        f"最近调用：{last_tool_call_summary(state)}",
        f"最近心跳：{_local_time(str(state.get('lastHeartbeatAt') or '')) or '未收到'}",
        f"最近错误：{state.get('lastError') or '无'}",
    ]


def _mcp_summary(state: dict[str, Any]) -> str:
    return {
        "waiting": "等待初始化",
        "initializing": "正在初始化",
        "initialized": "初始化成功",
        "listing_tools": "正在读取工具",
        "tools_ready": "工具清单已返回",
    }.get(str(state.get("mcpState")), "未知")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _is_stale(value: Any, now: datetime | None) -> bool:
    if not value:
        return True
    try:
        updated = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        current = now or datetime.now(timezone.utc)
        return (current - updated).total_seconds() > RUNTIME_STATE_MAX_AGE_SECONDS
    except ValueError:
        return True


def _local_time(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%m-%d %H:%M:%S")
    except ValueError:
        return ""
