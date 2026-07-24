from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys

import websockets

from .credentials import load_xiaozhi_endpoint
from .security import redact


log = logging.getLogger("orangevc-connector.xiaozhi")


async def run_bridge() -> None:
    endpoint = load_xiaozhi_endpoint()
    backoff = 1
    while True:
        try:
            log.info("正在连接小智 MCP（凭据已隐藏）")
            async with websockets.connect(
                endpoint,
                open_timeout=15,
                ping_interval=20,
                ping_timeout=20,
            ) as websocket:
                backoff = 1
                await _run_connected_session(websocket)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("小智连接中断（%s），%s 秒后重试", _error_label(exc), backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


async def _run_connected_session(websocket) -> None:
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
        await websocket.send(line)


async def _stderr_to_log(process: subprocess.Popen) -> None:
    if process.stderr is None:
        return
    while True:
        line = await asyncio.to_thread(process.stderr.readline)
        if not line:
            return
        log.info("MCP: %s", redact(line.rstrip()))
