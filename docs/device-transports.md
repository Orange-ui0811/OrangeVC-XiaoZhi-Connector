# Device transports

A device transport moves MCP protocol messages between a device-facing service
and the local connector. It must not contain OrangeVC business rules.

Implement `DeviceTransport`:

```python
from orangevc_xiaozhi_connector.core import DeviceTransport

class MyTransport(DeviceTransport):
    async def run(self) -> None:
        ...

    async def close(self) -> None:
        ...
```

Transport responsibilities:

- establish an authenticated device connection;
- forward complete MCP messages without rewriting business payloads;
- reconnect with bounded backoff and heartbeats;
- stop cleanly when the user disconnects;
- avoid logging endpoint query credentials.

The built-in `XiaoZhiTransport` uses WSS and the local MCP subprocess. Custom
services should require TLS outside localhost and should expose an explicit
trust setting in their UI.
