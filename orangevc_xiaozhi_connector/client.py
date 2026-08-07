from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class OrangeVCApiError(RuntimeError):
    pass


class OrangeVCClient:
    def __init__(self, base_url: str, token: str, timeout_seconds: int = 6):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_seconds = timeout_seconds

    @classmethod
    def exchange(cls, base_url: str, code: str, device_name: str) -> dict[str, Any]:
        client = cls(base_url, "", 6)
        return client._request("POST", "/agent/connect/exchange", {
            "code": code,
            "deviceName": device_name,
        }, authenticated=False)

    def prepare(self, action: str, parameters: dict[str, Any], summary: str) -> dict[str, Any]:
        return self._request("POST", "/agent/actions/prepare", {
            "action": action,
            "parameters": parameters,
            "summary": summary,
        })

    def confirm(self, confirmation_id: str) -> dict[str, Any]:
        safe_id = urllib.parse.quote(confirmation_id, safe="")
        return self._request("POST", f"/agent/actions/{safe_id}/confirm", {})

    def status(self, task_id: str = "") -> dict[str, Any]:
        query = "?taskId=" + urllib.parse.quote(task_id, safe="") if task_id else ""
        return self._request("GET", "/agent/actions/status" + query)

    def cancel(self, task_id: str) -> dict[str, Any]:
        safe_id = urllib.parse.quote(task_id, safe="")
        return self._request("POST", f"/agent/actions/{safe_id}/cancel", {})

    def probe(self) -> dict[str, Any]:
        """Validate the platform URL and device token with a read-only action."""
        return self.prepare(
            "quota.balance.read",
            {},
            "连接诊断：读取当前配额",
        )

    def _request(self, method: str, path: str, body: dict | None = None,
                 authenticated: bool = True) -> dict[str, Any]:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise OrangeVCApiError("OrangeVC 设备授权无效或已撤销") from exc
            raise OrangeVCApiError(f"OrangeVC 接口返回 HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise OrangeVCApiError("无法连接 OrangeVC，请检查网站地址和网络") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OrangeVCApiError("OrangeVC 返回了无法识别的数据") from exc
        if payload.get("code") != 1:
            raise OrangeVCApiError(str(payload.get("msg") or "OrangeVC 操作失败"))
        result = payload.get("data")
        if not isinstance(result, dict):
            raise OrangeVCApiError("OrangeVC 返回缺少结果数据")
        return result
