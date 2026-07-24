from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


class TaskStore:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS bridge_task (
                    id TEXT PRIMARY KEY,
                    action_key TEXT NOT NULL,
                    parameters_json TEXT NOT NULL,
                    action_summary TEXT NOT NULL,
                    status TEXT NOT NULL,
                    quota_cost INTEGER NOT NULL,
                    balance INTEGER NOT NULL,
                    spoken_summary TEXT,
                    error_message TEXT,
                    expires_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.commit()

    def create(
        self,
        action_key: str,
        parameters: dict[str, Any],
        summary: str,
        status: str,
        quota_cost: int,
        balance: int,
        spoken_summary: str = "",
    ) -> dict[str, Any]:
        task_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        expires_at = now + timedelta(minutes=5) if status == "PREPARED" else None
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """INSERT INTO bridge_task
                (id, action_key, parameters_json, action_summary, status, quota_cost,
                 balance, spoken_summary, expires_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    task_id,
                    action_key,
                    json.dumps(parameters, ensure_ascii=False),
                    summary,
                    status,
                    quota_cost,
                    balance,
                    spoken_summary,
                    expires_at.isoformat() if expires_at else None,
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
            connection.commit()
        return self.get(task_id)

    def get(self, task_id: str) -> dict[str, Any]:
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute("SELECT * FROM bridge_task WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError("任务不存在")
        return self._to_dict(row)

    def latest(self) -> dict[str, Any]:
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM bridge_task ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            raise KeyError("暂无任务")
        return self._to_dict(row)

    def update(self, task_id: str, status: str, spoken_summary: str = "", error: str = "") -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        with self._lock, closing(self._connect()) as connection:
            changed = connection.execute(
                """UPDATE bridge_task
                   SET status = ?, spoken_summary = ?, error_message = ?, updated_at = ?
                   WHERE id = ?""",
                (status, spoken_summary, error, now, task_id),
            ).rowcount
            connection.commit()
        if changed != 1:
            raise KeyError("任务不存在")
        return self.get(task_id)

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["parameters"] = json.loads(item.pop("parameters_json"))
        return item
