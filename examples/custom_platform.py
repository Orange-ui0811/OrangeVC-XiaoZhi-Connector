from __future__ import annotations

from typing import Any

from orangevc_xiaozhi_connector.core import PlatformAdapter, PlatformResponse


class DemoPlatformAdapter(PlatformAdapter):
    """In-memory example. It never performs network requests."""

    def bind(self, code: str, device_name: str) -> dict[str, Any]:
        if code != "DEMO":
            raise ValueError("Invalid demo binding code")
        return {"deviceName": device_name, "token": "stored-by-the-host-application"}

    def prepare(
        self, action: str, parameters: dict[str, Any], summary: str
    ) -> dict[str, Any]:
        return PlatformResponse(
            status="PREPARED",
            spokenMessage=f"Ready to run {summary}. Confirm?",
            displayText=summary,
            needsConfirmation=True,
            confirmationId="demo-confirmation",
        ).to_dict()

    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        return PlatformResponse(
            status="SUCCEEDED",
            spokenMessage="The demo action is complete.",
            taskId="demo-task",
        ).to_dict()

    def status(self, task_id: str = "") -> dict[str, Any]:
        return PlatformResponse(
            status="SUCCEEDED",
            spokenMessage="The demo task is complete.",
            taskId=task_id or "demo-task",
        ).to_dict()

    def cancel(self, task_id: str) -> dict[str, Any]:
        return PlatformResponse(
            status="CANCELLED",
            spokenMessage="The demo task was cancelled.",
            taskId=task_id,
        ).to_dict()
