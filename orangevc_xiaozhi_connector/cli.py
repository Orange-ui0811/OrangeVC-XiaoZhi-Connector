from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import logging
import sys
import time

from .agent import ClaudeCodeRouter, FakeAgentRouter, OpenAiCompatibleRouter, RuleFirstRouter
from .config import Settings, data_dir
from .adapters.orangevc import OrangeVCAdapter
from .credentials import (
    clear_all_credentials,
    clear_orangevc_credentials,
    clear_xiaozhi_endpoint,
    load_orangevc_credentials,
    load_local_model_api_key,
    load_xiaozhi_endpoint,
    save_orangevc_credentials,
    save_xiaozhi_endpoint,
    validate_orangevc_base_url,
)
from .security import configure_secure_logging
from .service import BridgeService, RemoteBridgeService
from .store import TaskStore
from .workflows import OrangeVCWorkflowProvider
from .xiaozhi_pipe import run_bridge


def _service(agent_mode: str, backend: str = "fake"):
    settings = Settings.load()
    if agent_mode == "api":
        router = RuleFirstRouter(
            OpenAiCompatibleRouter(
                settings.local_model_endpoint,
                load_local_model_api_key(),
                settings.local_model_name,
            )
        )
    else:
        router = ClaudeCodeRouter(settings.claude_command) if agent_mode == "claude" else RuleFirstRouter()
    if backend == "remote":
        base_url, token = load_orangevc_credentials()
        adapter = OrangeVCAdapter(base_url, token)
        conversation = OrangeVCWorkflowProvider().create_conversation(adapter)
        return RemoteBridgeService(router, adapter, conversation)
    return BridgeService(router, TaskStore(data_dir() / "bridge.db"), settings.mock_balance)


def configure_xiaozhi(allow_custom: bool = False) -> None:
    endpoint = getpass.getpass("粘贴新的小智 MCP WSS 地址（输入不会显示）：")
    save_xiaozhi_endpoint(endpoint, allow_custom=allow_custom)
    if allow_custom:
        from dataclasses import replace

        replace(Settings.load(), custom_xiaozhi_service=True).save()
    print("小智 MCP 接入点已安全保存到系统凭据库。")


def configure_orangevc(base_url: str, code: str, device_name: str) -> None:
    normalized_url = validate_orangevc_base_url(base_url)
    result = OrangeVCAdapter(normalized_url).bind(code, device_name)
    save_orangevc_credentials(normalized_url, str(result["token"]))
    print(f"OrangeVC 账号绑定成功，设备：{result['deviceName']}。设备令牌已保存到系统凭据库。")


def doctor() -> int:
    settings = Settings.load()
    checks = []
    checks.append(("数据目录", True, str(data_dir())))
    checks.append(("Claude 命令", bool(settings.claude_command), settings.claude_command or "未找到"))
    try:
        load_xiaozhi_endpoint()
        checks.append(("小智 MCP 凭据", True, "已配置（内容隐藏）"))
    except Exception as exc:
        checks.append(("小智 MCP 凭据", False, str(exc)))
    try:
        base_url, _ = load_orangevc_credentials()
        checks.append(("OrangeVC 设备授权", True, base_url + "（令牌已隐藏）"))
    except Exception as exc:
        checks.append(("OrangeVC 设备授权", False, str(exc)))
    for name, ok, detail in checks:
        print(f"[{'OK' if ok else 'MISSING'}] {name}: {detail}")
    return 0 if all(item[1] for item in checks) else 1


def demo(agent_mode: str, backend: str, instruction: str) -> int:
    service = _service(agent_mode, backend)
    prepared = service.prepare(instruction)
    print(json.dumps(prepared, ensure_ascii=False, indent=2))
    confirmation_id = prepared.get("confirmationId")
    if not confirmation_id:
        return 0
    confirmed = service.confirm(confirmation_id)
    print(json.dumps(confirmed, ensure_ascii=False, indent=2))
    for _ in range(20):
        status = service.status(confirmed["taskId"])
        if status["status"] not in {"QUEUED", "RUNNING"}:
            print(json.dumps(status, ensure_ascii=False, indent=2))
            return 0
        time.sleep(0.1)
    print("模拟任务未在预期时间内完成", file=sys.stderr)
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="OrangeVC XiaoZhi Connector")
    sub = parser.add_subparsers(dest="command", required=True)
    xiaozhi_parser = sub.add_parser("configure-xiaozhi", help="安全保存小智 MCP 接入点")
    xiaozhi_parser.add_argument(
        "--custom",
        action="store_true",
        help="允许使用非 api.xiaozhi.me 的 WSS 兼容服务",
    )
    sub.add_parser("clear-xiaozhi", help="删除本机保存的小智 MCP 接入点")
    orangevc_parser = sub.add_parser("configure-orangevc", help="使用一次性绑定码连接 OrangeVC")
    orangevc_parser.add_argument("--base-url", required=True)
    orangevc_parser.add_argument("--code", required=True)
    orangevc_parser.add_argument("--device-name", default="")
    sub.add_parser("clear-orangevc", help="删除本机保存的 OrangeVC 设备授权")
    sub.add_parser("clear-all", help="删除连接器保存的全部凭据")
    sub.add_parser("doctor", help="检查本地运行条件")
    demo_parser = sub.add_parser("demo", help="运行不连接小智客户端的本地演示")
    demo_parser.add_argument("--agent", choices=("fake", "api", "claude"), default="fake")
    demo_parser.add_argument("--backend", choices=("fake", "remote"), default="fake")
    demo_parser.add_argument("--instruction", default="帮我生成第一阶段上线体检")
    run_parser = sub.add_parser("run", help="连接小智 MCP 并提供 OrangeVC 工具")
    run_parser.add_argument("--agent", choices=("fake", "api", "claude"), default="fake")
    run_parser.add_argument("--backend", choices=("fake", "remote"), default="fake")
    args = parser.parse_args()

    configure_secure_logging()
    if args.command == "configure-xiaozhi":
        configure_xiaozhi(args.custom)
    elif args.command == "configure-orangevc":
        configure_orangevc(args.base_url, args.code, args.device_name)
    elif args.command == "clear-xiaozhi":
        clear_xiaozhi_endpoint()
        print("本机保存的小智 MCP 接入点已删除。")
    elif args.command == "clear-orangevc":
        clear_orangevc_credentials()
        print("本机保存的 OrangeVC 设备授权已删除。")
    elif args.command == "clear-all":
        clear_all_credentials()
        print("小智、OrangeVC 和模型凭据均已从系统凭据库删除。")
    elif args.command == "doctor":
        raise SystemExit(doctor())
    elif args.command == "demo":
        raise SystemExit(demo(args.agent, args.backend, args.instruction))
    elif args.command == "run":
        os_agent = args.agent
        import os
        (data_dir() / "platform-session.json").unlink(missing_ok=True)
        (data_dir() / "guided-conversation.json").unlink(missing_ok=True)
        os.environ["ORANGEVC_CONNECTOR_AGENT"] = os_agent
        os.environ["ORANGEVC_CONNECTOR_BACKEND"] = args.backend
        asyncio.run(run_bridge())


if __name__ == "__main__":
    main()
