from __future__ import annotations

from typing import Any

from ..client import OrangeVCClient
from ..core import PlatformAdapter, normalize_platform_response


class OrangeVCAdapter(PlatformAdapter):
    """Adapter for the OrangeVC device API."""

    def __init__(self, base_url: str, token: str = "", timeout_seconds: int = 6):
        self.base_url = base_url.rstrip("/")
        self.client = OrangeVCClient(self.base_url, token, timeout_seconds)

    def bind(self, code: str, device_name: str) -> dict[str, Any]:
        return OrangeVCClient.exchange(self.base_url, code, device_name)

    def prepare(
        self, action: str, parameters: dict[str, Any], summary: str
    ) -> dict[str, Any]:
        return normalize_platform_response(
            self.client.prepare(action, parameters, summary)
        )

    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        return normalize_platform_response(self.client.confirm(confirmation_id))

    def status(self, task_id: str = "") -> dict[str, Any]:
        return normalize_platform_response(self.client.status(task_id))

    def cancel(self, task_id: str) -> dict[str, Any]:
        return normalize_platform_response(self.client.cancel(task_id))
