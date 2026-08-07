from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone

import websockets

from .config import data_dir
from .credentials import load_xiaozhi_endpoint
from .diagnostics import write_runtime_state
from .security import redact


log = logging.getLogger("orangevc-connector.xiaozhi")
PROTOCOL_LOG_MAX_BYTES = 512 * 1024
_pending_requests: dict[str | int, dict[str, str]] = {}


def _protocol_event(direction: str, message: str) -> dict[str, object]:
    event: dict[str, object] = {
        "time": datetime.now(timezone.utc).isoformat(),
        "direction": direction,
    }
    try:
        payload = json.loads(message)
    except (TypeError, json.JSONDecodeError):
        event["type"] = "non-json"
        return event
    if not isinstance(payload, dict):
        event["type"] = "json"
        return event
    method = payload.get("method")
    event["type"] = "request" if method else "response"
    if isinstance(method, str):
        event["method"] = method
        if method == "tools/call":
            params = payload.get("params")
            if isinstance(params, dict) and isinstance(params.get("name"), str):
                event["tool"] = params["name"]
    request_id = payload.get("id")
    if isinstance(request_id, (str, int)):
        event["id"] = request_id
    return event


def _write_protocol_event(direction: str, message: str) -> None:
    path = data_dir() / "mcp-protocol.jsonl"
    try:
        if path.exists() and path.stat().st_size >= PROTOCOL_LOG_MAX_BYTES:
            path.replace(path.with_suffix(".jsonl.old"))
        event = _protocol_event(direction, message)
        _enrich_protocol_event(event, message)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=True) + "\n")
        _update_runtime_from_event(event)
    except OSError:
        log.debug("Unable to write MCP protocol diagnostics", exc_info=True)


def _enrich_protocol_event(event: dict[str, object], message: str) -> None:
    request_id = event.get("id")
    method = event.get("method")
    if event.get("direction") == "xiaozhi-to-mcp" and isinstance(method, str):
        if isinstance(request_id, (str, int)):
            _pending_requests[request_id] = {
                "method": method,
                "tool": str(event.get("tool") or ""),
            }
        return
    if event.get("direction") != "mcp-to-xiaozhi":
        return
    if not isinstance(request_id, (str, int)):
        return
    pending = _pending_requests.pop(request_id, {})
    response_to = pending.get("method", "")
    if response_to:
        event["responseTo"] = response_to
    if response_to == "tools/call":
        try:
            payload = json.loads(message)
            result = payload.get("result")
            is_error = (
                "error" in payload
                or (isinstance(result, dict) and bool(result.get("isError")))
            )
            event["tool"] = pending.get("tool", "")
            event["callSucceeded"] = not is_error
        except (AttributeError, TypeError, json.JSONDecodeError):
            event["callSucceeded"] = False
        return
    if response_to != "tools/list":
        return
    try:
        payload = json.loads(message)
        tools = payload.get("result", {}).get("tools", [])
        event["tools"] = [
            item["name"] for item in tools
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]
    except (AttributeError, TypeError, json.JSONDecodeError):
        event["tools"] = []


def _update_runtime_from_event(event: dict[str, object]) -> None:
    method = event.get("method")
    now = str(event.get("time") or datetime.now(timezone.utc).isoformat())
    if method == "initialize":
        write_runtime_state(mcpState="initializing")
    elif method == "tools/list":
        write_runtime_state(mcpState="listing_tools")
    elif method == "tools/call":
        write_runtime_state(
            lastToolCall=str(event.get("tool") or ""),
            lastToolCallAt=now,
            lastToolCallStatus="received",
        )
    elif method == "ping":
        # A live MCP ping is authoritative evidence that the bridge is connected.
        # Another GUI/runner instance may have written "stopped" while this
        # session remained healthy, so refresh the bridge state on every ping.
        write_runtime_state(bridgeState="connected", lastHeartbeatAt=now)
    elif event.get("responseTo") == "initialize":
        write_runtime_state(mcpState="initialized")
    elif event.get("responseTo") == "tools/list":
        write_runtime_state(
            mcpState="tools_ready",
            toolsDiscovered=list(event.get("tools") or []),
        )
    elif event.get("responseTo") == "tools/call":
        write_runtime_state(
            lastToolCall=str(event.get("tool") or ""),
            lastToolCallAt=now,
            lastToolCallStatus=(
                "succeeded" if event.get("callSucceeded") else "failed"
            ),
        )


async def run_bridge() -> None:
    endpoint = load_xiaozhi_endpoint()
    backoff = 1
    write_runtime_state(
        bridgeState="connecting",
        mcpState="waiting",
        toolsDiscovered=[],
        lastError="",
    )
    while True:
        try:
            log.info("正在连接小智 MCP（凭据已隐藏）")
            write_runtime_state(bridgeState="connecting", lastError="")
            async with websockets.connect(
                endpoint,
                open_timeout=15,
                ping_interval=20,
                ping_timeout=20,
            ) as websocket:
                backoff = 1
                await _run_connected_session(websocket)
        except asyncio.CancelledError:
            write_runtime_state(bridgeState="stopped")
            raise
        except Exception as exc:
            label = _error_label(exc)
            write_runtime_state(
                bridgeState="retrying",
                mcpState="waiting",
                toolsDiscovered=[],
                lastError=label,
            )
            log.warning("小智连接中断（%s），%s 秒后重试", label, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


async def _run_connected_session(websocket) -> None:
    _pending_requests.clear()
    write_runtime_state(
        bridgeState="connected",
        mcpState="waiting",
        toolsDiscovered=[],
        lastError="",
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "orangevc_xiaozhi_connector.mcp_server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=os.environ.copy(),
    )
    log.info("连接成功，OrangeVC 工具正在等待语音调用")
    tasks = [
        asyncio.create_task(_websocket_to_stdio(websocket, process)),
        asyncio.create_task(_stdio_to_websocket(process, websocket)),
        asyncio.create_task(_stderr_to_log(process)),
    ]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            error = task.exception()
            if error:
                raise error
        for task in pending:
            task.cancel()
    finally:
        for task in tasks:
            task.cancel()
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


def _error_label(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    reason = getattr(exc, "reason", "")
    if code is not None:
        return f"WebSocket {code}: {reason or 'no reason'}"
    return type(exc).__name__


async def _websocket_to_stdio(websocket, process: subprocess.Popen) -> None:
    while True:
        message = await websocket.recv()
        if isinstance(message, bytes):
            message = message.decode("utf-8")
        _write_protocol_event("xiaozhi-to-mcp", message)
        if process.stdin is None:
            raise RuntimeError("MCP 子进程 stdin 不可用")
        process.stdin.write(message + "\n")
        process.stdin.flush()


async def _stdio_to_websocket(process: subprocess.Popen, websocket) -> None:
    if process.stdout is None:
        raise RuntimeError("MCP 子进程 stdout 不可用")
    while True:
        line = await asyncio.to_thread(process.stdout.readline)
        if not line:
            raise RuntimeError("MCP 子进程已退出")
        _write_protocol_event("mcp-to-xiaozhi", line)
        await websocket.send(line)


async def _stderr_to_log(process: subprocess.Popen) -> None:
    if process.stderr is None:
        return
    while True:
        line = await asyncio.to_thread(process.stderr.readline)
        if not line:
            return
        log.info("MCP: %s", redact(line.rstrip()))
