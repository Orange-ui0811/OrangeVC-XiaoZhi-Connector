# Changelog

## 0.3.0

- Added layered diagnostics for OrangeVC authorization, XiaoZhi WSS, MCP
  initialization, remote tool discovery, and real tool calls.
- Added a read-only OrangeVC probe before starting an existing connection.
- Added an always-visible connection acceptance panel and expanded diagnostics.
- Added an atomic, credential-free runtime state snapshot for GUI and support use.
- Protocol diagnostics now record returned tool names without schemas, arguments,
  voice content, endpoints, or credentials.
- Preserved the established MCP server identity so existing XiaoZhi tool-routing
  caches continue to recognize the OrangeVC tools after the product rename.

## 0.2.0

- Renamed the product to OrangeVC XiaoZhi Connector.
- Added public device transport, platform adapter, and workflow provider contracts.
- Added built-in XiaoZhi, OrangeVC, and OrangeVC workflow implementations.
- Added legacy package, launcher, settings, and credential migration.
- Removed production IP and personal SSH key defaults.
- Added custom-compatible WSS mode, credential cleanup, diagnostics, and log redaction.
- Added extension examples, open-source governance files, CI, security scans, and a
  Windows release builder.
