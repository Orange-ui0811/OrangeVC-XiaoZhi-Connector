# Architecture

OrangeVC XiaoZhi Connector separates transport, platform behavior, and guided
voice workflows so each can evolve independently.

```text
XiaoZhi client / custom device service
              |
       DeviceTransport
              |
        MCP tool surface
              |
       Connector service
          /       \
 WorkflowProvider  AgentRouter (optional)
          \       /
       PlatformAdapter
              |
   OrangeVC / custom platform
```

## Core contracts

The stable contracts live in `orangevc_xiaozhi_connector.core`.

- `DeviceTransport.run()` owns the connection lifecycle and reconnection.
- `PlatformAdapter` exposes bind, prepare, confirm, status, and cancel.
- `WorkflowProvider` supplies discoverable menus and a multi-turn conversation.
- `normalize_platform_response()` gives device clients a predictable response.

Built-in implementations are `XiaoZhiTransport`, `OrangeVCAdapter`, and
`OrangeVCWorkflowProvider`.

## Confirmation boundary

The connector never treats free-form model output as permission to execute a
paid or state-changing action. The platform prepares an action and returns a
confirmation ID. Only explicit confirmation calls `confirm`.

## Process model

The desktop GUI starts a connector process. The XiaoZhi transport connects to
the WSS service and starts the MCP server as a child process. Runtime workflow
state is persisted locally so transient child-process reconnects do not lose the
current conversation. A manual stop clears the active platform session.

## Compatibility

Version `0.2.x` provides `orangejd_bridge` import shims and legacy command names.
Credentials and non-secret runtime settings migrate on first use. New extensions
must import from `orangevc_xiaozhi_connector`.
