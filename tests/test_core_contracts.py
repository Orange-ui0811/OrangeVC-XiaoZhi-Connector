import asyncio
import unittest

from orangevc_xiaozhi_connector.core import (
    DeviceTransport,
    PlatformAdapter,
    PlatformResponse,
    normalize_platform_response,
)


class MemoryTransport(DeviceTransport):
    def __init__(self):
        self.running = False

    async def run(self):
        self.running = True

    async def close(self):
        self.running = False


class MemoryPlatform(PlatformAdapter):
    def bind(self, code, device_name):
        return {"deviceName": device_name, "token": "memory"}

    def prepare(self, action, parameters, summary):
        return {"status": "PREPARED", "spokenMessage": summary}

    def confirm(self, confirmation_id):
        return {"status": "SUCCEEDED", "spokenMessage": "done"}

    def status(self, task_id=""):
        return {"status": "SUCCEEDED", "spokenMessage": "done", "taskId": task_id}

    def cancel(self, task_id):
        return {"status": "CANCELLED", "spokenMessage": "cancelled", "taskId": task_id}


class CoreContractTest(unittest.IsolatedAsyncioTestCase):
    async def test_custom_transport_needs_no_core_changes(self):
        transport = MemoryTransport()
        await transport.run()
        self.assertTrue(transport.running)
        await transport.close()
        self.assertFalse(transport.running)

    async def test_custom_platform_implements_public_contract(self):
        platform = MemoryPlatform()
        response = normalize_platform_response(
            platform.prepare("demo", {}, "Run demo")
        )
        self.assertEqual("PREPARED", response["status"])
        self.assertEqual("Run demo", response["displayText"])
        self.assertEqual([], response["displayOptions"])

    async def test_dataclass_response_preserves_extra_fields(self):
        response = normalize_platform_response(
            PlatformResponse(
                status="RUNNING",
                spokenMessage="Working",
                taskId="task-1",
                extra={"progress": 25},
            )
        )
        self.assertEqual(25, response["progress"])
        self.assertFalse(response["needsConfirmation"])


if __name__ == "__main__":
    unittest.main()
