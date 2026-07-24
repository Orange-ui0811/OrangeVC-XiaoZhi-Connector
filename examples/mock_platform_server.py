from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def _reply(self, data: dict) -> None:
        body = json.dumps({"code": 1, "data": data}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._reply({
            "status": "SUCCEEDED",
            "spokenMessage": "模拟任务已完成",
            "taskId": "mock-task",
        })

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            self.rfile.read(length)
        if self.path.endswith("/exchange"):
            self._reply({"deviceName": "模拟设备", "token": "mock-device-token"})
        else:
            self._reply({
                "status": "SUCCEEDED",
                "spokenMessage": "模拟操作已完成",
                "taskId": "mock-task",
            })

    def log_message(self, *_args) -> None:
        return


if __name__ == "__main__":
    print("Mock platform listening on http://127.0.0.1:19090")
    ThreadingHTTPServer(("127.0.0.1", 19090), Handler).serve_forever()
