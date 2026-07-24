from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable, Mapping


MessageHandler = Callable[[str], Awaitable[str]]


@dataclass(slots=True)
class PlatformResponse:
    status: str
    spokenMessage: str
    displayText: str = ""
    displayOptions: list[str] = field(default_factory=list)
    needsConfirmation: bool = False
    taskId: str = ""
    confirmationId: str = ""
    supported: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        extra = payload.pop("extra")
        payload.update(extra)
        return payload


def normalize_platform_response(
    value: Mapping[str, Any] | PlatformResponse,
) -> dict[str, Any]:
    if isinstance(value, PlatformResponse):
        return value.to_dict()
    payload = dict(value)
    payload.setdefault("status", "SUCCEEDED")
    payload.setdefault("spokenMessage", payload.get("displayText") or "操作已完成")
    payload.setdefault("displayText", payload["spokenMessage"])
    options = payload.get("displayOptions")
    payload["displayOptions"] = list(options) if isinstance(options, (list, tuple)) else []
    payload.setdefault("needsConfirmation", False)
    payload.setdefault("taskId", "")
    payload.setdefault("confirmationId", "")
    payload.setdefault("supported", True)
    return payload


class DeviceTransport(ABC):
    """Moves MCP protocol messages between a device service and this process."""

    @abstractmethod
    async def run(self) -> None:
        """Run until cancelled, reconnecting when the transport supports it."""

    @abstractmethod
    async def close(self) -> None:
        """Release transport resources without changing device firmware."""


class PlatformAdapter(ABC):
    """Platform operations exposed to the connector core."""

    @abstractmethod
    def bind(self, code: str, device_name: str) -> dict[str, Any]:
        """Exchange a one-time code for a device credential."""

    @abstractmethod
    def prepare(
        self, action: str, parameters: dict[str, Any], summary: str
    ) -> dict[str, Any]:
        """Prepare an action without bypassing platform confirmation rules."""

    @abstractmethod
    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        """Confirm a prepared action."""

    @abstractmethod
    def status(self, task_id: str = "") -> dict[str, Any]:
        """Read the latest state of a task."""

    @abstractmethod
    def cancel(self, task_id: str) -> dict[str, Any]:
        """Cancel a task when its state permits cancellation."""


class WorkflowProvider(ABC):
    """Registers voice menus and guided, multi-turn platform workflows."""

    @abstractmethod
    def create_conversation(self, adapter: PlatformAdapter):
        """Return a conversation handler or None for stateless platforms."""

    @abstractmethod
    def menu(self) -> list[dict[str, Any]]:
        """Return discoverable voice workflow metadata."""
