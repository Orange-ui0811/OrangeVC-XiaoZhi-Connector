"""Stable extension contracts for connector integrations."""

from .contracts import (
    DeviceTransport,
    PlatformAdapter,
    PlatformResponse,
    WorkflowProvider,
    normalize_platform_response,
)

__all__ = [
    "DeviceTransport",
    "PlatformAdapter",
    "PlatformResponse",
    "WorkflowProvider",
    "normalize_platform_response",
]
