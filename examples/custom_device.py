from __future__ import annotations

import asyncio

from orangevc_xiaozhi_connector.core import DeviceTransport


class ConsoleDeviceTransport(DeviceTransport):
    """Minimal transport example for adapter development."""

    def __init__(self) -> None:
        self._closed = False

    async def run(self) -> None:
        print("Console device connected. Press Ctrl+C to stop.")
        while not self._closed:
            await asyncio.sleep(1)

    async def close(self) -> None:
        self._closed = True


async def main() -> None:
    transport = ConsoleDeviceTransport()
    try:
        await transport.run()
    finally:
        await transport.close()


if __name__ == "__main__":
    asyncio.run(main())
