from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path


APP_DIR_NAME = "XiaoZhiConnector"
ENV_HOME = "ORANGEVC_CONNECTOR_HOME"
LEGACY_ENV_HOME = "ORANGEJD_BRIDGE_HOME"


def data_dir() -> Path:
    override = os.environ.get(ENV_HOME) or os.environ.get(LEGACY_ENV_HOME)
    if override:
        root = Path(override).expanduser()
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        root = Path(base) / "OrangeVC" / APP_DIR_NAME
        _migrate_legacy_data(Path(base) / "OrangeJD" / "StackChanBridge", root)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _migrate_legacy_data(legacy: Path, current: Path) -> None:
    if current.exists() or not legacy.is_dir():
        return
    current.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        legacy,
        current,
        ignore=shutil.ignore_patterns("*.log", "__pycache__", "*.pyc"),
    )


@dataclass(frozen=True)
class Settings:
    agent_mode: str = "fake"
    claude_command: str = ""
    mock_balance: int = 1000
    local_model_enabled: bool = False
    local_model_endpoint: str = "https://api.deepseek.com/v1"
    local_model_name: str = "deepseek-chat"
    custom_xiaozhi_service: bool = False

    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        if not path.exists():
            return cls(claude_command=find_claude_command())
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            agent_mode=str(raw.get("agentMode", "fake")),
            claude_command=str(raw.get("claudeCommand", "")) or find_claude_command(),
            mock_balance=int(raw.get("mockBalance", 1000)),
            local_model_enabled=bool(raw.get("localModelEnabled", False)),
            local_model_endpoint=str(
                raw.get("localModelEndpoint", "https://api.deepseek.com/v1")
            ).rstrip("/"),
            local_model_name=str(raw.get("localModelName", "deepseek-chat")),
            custom_xiaozhi_service=bool(raw.get("customXiaozhiService", False)),
        )

    def save(self) -> Path:
        path = data_dir() / "settings.json"
        body = {
            "agentMode": self.agent_mode,
            "claudeCommand": self.claude_command,
            "mockBalance": self.mock_balance,
            "localModelEnabled": self.local_model_enabled,
            "localModelEndpoint": self.local_model_endpoint,
            "localModelName": self.local_model_name,
            "customXiaozhiService": self.custom_xiaozhi_service,
        }
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        return path


def find_claude_command() -> str:
    for name in ("claude.cmd", "claude.exe", "claude"):
        value = shutil.which(name)
        if value:
            return value
    return ""
