from __future__ import annotations

import asyncio

from ..core import DeviceTransport
from ..xiaozhi_pipe import run_bridge


class XiaoZhiTransport(DeviceTransport):
    """Official XiaoZhi MCP-over-WebSocket transport."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None

    async def run(self) -> None:
        self._task = asyncio.current_task()
        await run_bridge()

    async def close(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
