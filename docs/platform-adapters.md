# Platform adapters

`PlatformAdapter` is the business boundary between the connector and a remote
platform. Implementations must preserve the platform's authentication,
authorization, confirmation, quota, refund, and audit behavior.

Required methods:

- `bind(code, device_name)`
- `prepare(action, parameters, summary)`
- `confirm(confirmation_id)`
- `status(task_id)`
- `cancel(task_id)`

Responses are normalized to these common fields:

| Field | Purpose |
| --- | --- |
| `status` | Prepared, queued, running, succeeded, failed, or cancelled state |
| `spokenMessage` | Text the voice client should speak |
| `displayText` | Short screen-friendly text |
| `displayOptions` | Choices suitable for a small device display |
| `needsConfirmation` | Whether explicit user confirmation is required |
| `taskId` | Stable task identifier for polling |
| `confirmationId` | Stable prepared-action identifier |

Do not put API keys in adapter source. Load credentials from an operating-system
credential store or another platform-appropriate secret provider.
