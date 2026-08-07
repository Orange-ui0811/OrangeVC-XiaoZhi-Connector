from __future__ import annotations

import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlparse

from .agent import OpenAiCompatibleRouter
from .adapters.orangevc import OrangeVCAdapter
from .client import OrangeVCClient
from .config import Settings, data_dir
from .credentials import (
    clear_all_credentials,
    clear_local_model_api_key,
    clear_orangevc_credentials,
    clear_xiaozhi_endpoint,
    credential_status,
    load_local_model_api_key,
    load_orangevc_credentials,
    load_xiaozhi_endpoint,
    save_orangevc_credentials,
    save_local_model_api_key,
    save_xiaozhi_endpoint,
    validate_orangevc_base_url,
)
from .diagnostics import (
    bridge_summary,
    diagnostic_lines,
    last_tool_call_summary,
    read_runtime_state,
    tool_discovery_summary,
    write_runtime_state,
)
from .security import redact


TEST_MODE = "SSH 隧道测试"
HTTPS_MODE = "HTTPS 正式地址"
LOCAL_MODE = "本机项目"
DEFAULT_SERVER = ""
DEFAULT_USER = ""
DEFAULT_PORT = 28080


def https_api_base(value: str) -> str:
    raw = value.strip()
    if not raw:
        raise ValueError("请输入 OrangeVC 的 HTTPS 网站地址")
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("正式地址必须使用 HTTPS")
    path = parsed.path.rstrip("/")
    if not path:
        path = "/api"
    return validate_orangevc_base_url(
        f"{parsed.scheme}://{parsed.netloc}{path}"
    )


def local_api_base(host: str, port: str, api_path: str) -> str:
    hostname = host.strip() or "127.0.0.1"
    if hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("本机项目地址只能使用 127.0.0.1、localhost 或 ::1")
    try:
        port_number = int(port.strip())
    except ValueError as exc:
        raise ValueError("本机项目端口必须是数字") from exc
    if not 1 <= port_number <= 65535:
        raise ValueError("本机项目端口必须在 1 到 65535 之间")
    path = api_path.strip() or "/api"
    if not path.startswith("/"):
        path = "/" + path
    parsed_path = urlparse(path)
    if parsed_path.scheme or parsed_path.netloc or parsed_path.query or parsed_path.fragment:
        raise ValueError("API 地址只能填写路径，例如 /api")
    authority = f"[{hostname}]" if hostname == "::1" else hostname
    return validate_orangevc_base_url(
        f"http://{authority}:{port_number}{path.rstrip('/')}"
    )


def binding_page_url(api_base: str) -> str:
    base = api_base.rstrip("/")
    if base.endswith("/api"):
        base = base[:-4]
    return base + "/me/agent-devices"


def tunnel_command(server: str, username: str, key_path: str, local_port: int) -> list[str]:
    ssh = shutil.which("ssh")
    if not ssh:
        raise ValueError("未找到 Windows OpenSSH，请先安装 OpenSSH 客户端")
    if not server.strip() or not username.strip():
        raise ValueError("请填写服务器地址和 SSH 用户名")
    key = Path(key_path.strip())
    if not key.is_file():
        raise ValueError("找不到 SSH 私钥文件")
    return [
        ssh, "-N", "-T",
        "-o", "BatchMode=yes",
        "-o", "ExitOnForwardFailure=yes",
        "-o", "ServerAliveInterval=30",
        "-o", "StrictHostKeyChecking=accept-new",
        "-i", str(key),
        "-L", f"{local_port}:127.0.0.1:80",
        f"{username.strip()}@{server.strip()}",
    ]


def default_key_path() -> str:
    return ""


class ConnectorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("OrangeVC 小智连接器")
        self.root.geometry("860x920")
        self.root.minsize(780, 780)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.mode = tk.StringVar(value=TEST_MODE)
        self.server = tk.StringVar(value=DEFAULT_SERVER)
        self.username = tk.StringVar(value=DEFAULT_USER)
        self.key_path = tk.StringVar(value=default_key_path())
        self.https_url = tk.StringVar(value="")
        self.local_host = tk.StringVar(value="127.0.0.1")
        self.local_port = tk.StringVar(value="8080")
        self.local_api_path = tk.StringVar(value="/api")
        self.device_name = tk.StringVar(value="小智客户端")
        self.link_code = tk.StringVar(value="")
        self.xiaozhi_endpoint = tk.StringVar(value="")
        self.status = tk.StringVar(value="尚未连接")
        self.saved_xiaozhi = tk.StringVar(value="未配置")
        self.saved_orangevc = tk.StringVar(value="未绑定")
        self.platform_health = tk.StringVar(value="未绑定")
        self.xiaozhi_health = tk.StringVar(value="未启动")
        self.tools_health = tk.StringVar(value="尚未发现（0/4）")
        self.tool_call_health = tk.StringVar(value="从未调用")
        settings = Settings.load()
        self.local_model_enabled = tk.BooleanVar(value=settings.local_model_enabled)
        self.local_model_endpoint = tk.StringVar(value=settings.local_model_endpoint)
        self.local_model_name = tk.StringVar(value=settings.local_model_name)
        self.local_model_api_key = tk.StringVar(value="")
        self.local_model_status = tk.StringVar(
            value="已测试并启用" if settings.local_model_enabled else "未启用"
        )
        self.local_model_verified = settings.local_model_enabled
        self.custom_xiaozhi_service = tk.BooleanVar(value=settings.custom_xiaozhi_service)
        self.model_panel_visible = False
        self.model_window: tk.Toplevel | None = None
        self.events: queue.Queue[str] = queue.Queue()
        self.tunnel_process: subprocess.Popen | None = None
        self.bridge_process: subprocess.Popen | None = None
        self.platform_verified = False
        self._last_overview_refresh = 0.0

        self._configure_style()
        self._build()
        self.local_model_endpoint.trace_add("write", self._invalidate_local_model_test)
        self.local_model_name.trace_add("write", self._invalidate_local_model_test)
        self._refresh_saved_state()
        self._switch_mode()
        self._poll_events()

    def _configure_style(self) -> None:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 20, "bold"))
        style.configure("Sub.TLabel", font=("Microsoft YaHei UI", 10), foreground="#6b625c")
        style.configure("Section.TLabel", font=("Microsoft YaHei UI", 11, "bold"), foreground="#a64213")
        style.configure("Primary.TButton", font=("Microsoft YaHei UI", 10, "bold"), padding=(18, 10))
        style.configure("TButton", font=("Microsoft YaHei UI", 9), padding=(12, 7))
        style.configure("TLabel", font=("Microsoft YaHei UI", 9))
        style.configure("TEntry", padding=6)

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=24)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="OrangeVC 小智连接器", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="连接小智客户端，无需刷机。StackChan 是推荐设备之一。",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(4, 20))

        mode_row = ttk.Frame(outer)
        mode_row.pack(fill="x")
        ttk.Label(mode_row, text="连接方式", style="Section.TLabel").pack(side="left")
        mode_box = ttk.Combobox(
            mode_row,
            textvariable=self.mode,
            values=[TEST_MODE, LOCAL_MODE, HTTPS_MODE],
            state="readonly",
            width=22,
        )
        mode_box.pack(side="right")
        mode_box.bind("<<ComboboxSelected>>", lambda _event: self._switch_mode())

        self.test_frame = ttk.LabelFrame(outer, text="当前服务器测试", padding=14)
        self.test_frame.pack(fill="x", pady=(10, 12))
        self._field(self.test_frame, "服务器", self.server, 0)
        self._field(self.test_frame, "SSH 用户", self.username, 1)
        self._field(self.test_frame, "私钥文件", self.key_path, 2, browse=True)

        self.https_frame = ttk.LabelFrame(outer, text="正式 HTTPS 地址", padding=14)
        self._field(self.https_frame, "网站地址", self.https_url, 0)

        self.local_frame = ttk.LabelFrame(outer, text="本机项目地址", padding=14)
        self._field(self.local_frame, "主机地址", self.local_host, 0)
        self._field(self.local_frame, "端口", self.local_port, 1)
        self._field(self.local_frame, "API 地址", self.local_api_path, 2)

        self.bind_frame = ttk.LabelFrame(outer, text="设备绑定", padding=14)
        self.bind_frame.pack(fill="x", pady=(0, 12))
        self._field(self.bind_frame, "设备名称", self.device_name, 0)
        self._field(self.bind_frame, "一次性绑定码", self.link_code, 1)
        self._field(self.bind_frame, "小智 MCP 地址（首次必填）", self.xiaozhi_endpoint, 2, secret=True)
        ttk.Checkbutton(
            self.bind_frame,
            text="使用自定义小智兼容服务（非 api.xiaozhi.me）",
            variable=self.custom_xiaozhi_service,
            command=self._save_custom_service_mode,
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        state = ttk.Frame(self.bind_frame)
        state.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(9, 0))
        ttk.Label(state, text="小智凭据：").pack(side="left")
        ttk.Label(state, textvariable=self.saved_xiaozhi, foreground="#287a47").pack(side="left")
        ttk.Label(state, text="    OrangeVC：").pack(side="left")
        ttk.Label(state, textvariable=self.saved_orangevc, foreground="#287a47").pack(side="left")

        self.model_frame = ttk.LabelFrame(outer, text="语音识别增强（可选）", padding=14)
        ttk.Checkbutton(
            self.model_frame,
            text="使用我的模型辅助理解自由表达",
            variable=self.local_model_enabled,
            command=self._toggle_local_model,
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self._field(self.model_frame, "API 接口", self.local_model_endpoint, 1)
        self._field(self.model_frame, "模型名称", self.local_model_name, 2)
        self._field(self.model_frame, "API Key", self.local_model_api_key, 3, secret=True)
        model_actions = ttk.Frame(self.model_frame)
        model_actions.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(7, 0))
        ttk.Button(
            model_actions, text="测试连接并启用", command=self.test_local_model
        ).pack(side="left")
        ttk.Button(
            model_actions, text="清除模型密钥", command=self.clear_local_model
        ).pack(side="left", padx=8)
        ttk.Label(model_actions, textvariable=self.local_model_status).pack(side="right")

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(0, 12))
        ttk.Button(actions, text="1. 打开绑定页面", command=self.open_binding_page).pack(side="left")
        ttk.Button(actions, text="2. 绑定并连接", style="Primary.TButton", command=self.bind_and_connect).pack(side="left", padx=8)
        ttk.Button(actions, text="直接连接", command=self.connect_existing).pack(side="left")
        ttk.Button(actions, text="停止", command=self.stop).pack(side="right")
        ttk.Button(actions, text="清除授权", command=self.clear_auth).pack(side="right", padx=8)

        tools = ttk.Frame(outer)
        tools.pack(fill="x", pady=(0, 10))
        self.model_panel_button = ttk.Button(
            tools,
            text="打开识别增强设置",
            command=self.open_model_settings,
        )
        self.model_panel_button.pack(side="left")
        ttk.Button(
            tools,
            text="安全与诊断",
            command=self.open_security_status,
        ).pack(side="left", padx=(8, 0))
        ttk.Label(
            tools,
            text="标准菜单无需配置模型",
            style="Sub.TLabel",
        ).pack(side="left", padx=10)

        overview = ttk.LabelFrame(outer, text="连接验收", padding=12)
        overview.pack(fill="x", pady=(0, 10))
        overview.columnconfigure((0, 1, 2, 3), weight=1)
        self._status_item(overview, "OrangeVC 平台", self.platform_health, 0)
        self._status_item(overview, "小智 MCP", self.xiaozhi_health, 1)
        self._status_item(overview, "工具发现", self.tools_health, 2)
        self._status_item(overview, "最近真实调用", self.tool_call_health, 3)
        ttk.Button(
            overview,
            text="测试 OrangeVC",
            command=self.test_orangevc,
        ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=(0, 5), pady=(10, 0))
        ttk.Button(
            overview,
            text="查看完整诊断",
            command=self.open_security_status,
        ).grid(row=2, column=2, columnspan=2, sticky="ew", padx=(5, 0), pady=(10, 0))

        self.status_bar = ttk.Frame(outer)
        self.status_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(self.status_bar, text="连接状态", style="Section.TLabel").pack(side="left")
        self.progress = ttk.Progressbar(
            self.status_bar, mode="indeterminate", length=180
        )
        self.progress.pack(side="right")
        ttk.Label(self.status_bar, textvariable=self.status).pack(side="right", padx=(0, 12))

        self.log = tk.Text(
            outer, height=12, state="disabled", wrap="word", relief="solid", borderwidth=1,
            font=("Consolas", 9), background="#fffaf6", foreground="#3f332c",
        )
        self.log.pack(fill="both", expand=True)
        self._append_log("准备就绪。测试环境先打开绑定页面，登录后生成绑定码。")

    @staticmethod
    def _status_item(parent, title: str, variable: tk.StringVar, column: int) -> None:
        cell = ttk.Frame(parent)
        cell.grid(row=0, column=column, sticky="nsew", padx=6)
        ttk.Label(cell, text=title, style="Sub.TLabel").pack(anchor="w")
        ttk.Label(
            cell,
            textvariable=variable,
            font=("Microsoft YaHei UI", 9, "bold"),
            wraplength=170,
        ).pack(anchor="w", pady=(3, 0))

    def open_model_settings(self) -> None:
        if self.model_window and self.model_window.winfo_exists():
            self.model_window.deiconify()
            self.model_window.lift()
            self.model_window.focus_force()
            return

        window = tk.Toplevel(self.root)
        self.model_window = window
        window.title("OrangeVC 识别增强设置")
        window.geometry("780x440")
        window.minsize(720, 400)
        window.transient(self.root)

        outer = ttk.Frame(window, padding=22)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer, text="使用我的模型辅助理解自由表达", style="Title.TLabel"
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="标准菜单始终优先使用本地规则。只有规则无法识别时才会调用你的模型。",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(4, 16))

        form = ttk.LabelFrame(outer, text="OpenAI 兼容模型配置", padding=14)
        form.pack(fill="x")
        ttk.Checkbutton(
            form,
            text="启用模型辅助识别",
            variable=self.local_model_enabled,
            command=self._toggle_local_model,
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 7))
        self._field(form, "API 接口", self.local_model_endpoint, 1)
        self._field(form, "模型名称", self.local_model_name, 2)
        self._field(form, "API Key", self.local_model_api_key, 3, secret=True)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(14, 0))
        ttk.Button(
            actions,
            text="测试连接并启用",
            style="Primary.TButton",
            command=self.test_local_model,
        ).pack(side="left")
        ttk.Button(
            actions, text="清除模型密钥", command=self.clear_local_model
        ).pack(side="left", padx=8)
        ttk.Label(actions, textvariable=self.local_model_status).pack(side="right")

        def close_window():
            self.model_window = None
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", close_window)

    def _field(self, parent, label: str, variable: tk.StringVar, row: int,
               browse: bool = False, secret: bool = False) -> None:
        parent.columnconfigure(1, weight=1)
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
        entry = ttk.Entry(parent, textvariable=variable, show="●" if secret else "")
        entry.grid(row=row, column=1, sticky="ew", pady=5)
        if browse:
            ttk.Button(parent, text="选择", command=self._choose_key).grid(row=row, column=2, padx=(8, 0))

    def _switch_mode(self) -> None:
        self.test_frame.pack_forget()
        self.local_frame.pack_forget()
        self.https_frame.pack_forget()
        if self.mode.get() == TEST_MODE:
            self.test_frame.pack(fill="x", pady=(10, 12), before=self.bind_frame)
        elif self.mode.get() == LOCAL_MODE:
            self.local_frame.pack(fill="x", pady=(10, 12), before=self.bind_frame)
        else:
            self.https_frame.pack(fill="x", pady=(10, 12), before=self.bind_frame)

    def _invalidate_local_model_test(self, *_args) -> None:
        if hasattr(self, "local_model_verified"):
            self.local_model_verified = False
            if self.local_model_enabled.get():
                self.local_model_status.set("配置已更改，请重新测试")

    def _toggle_local_model(self) -> None:
        if not self.local_model_enabled.get():
            settings = replace(Settings.load(), local_model_enabled=False)
            settings.save()
            self.local_model_verified = False
            self.local_model_status.set("未启用，标准流程使用规则识别")
        elif not self.local_model_verified:
            self.local_model_status.set("请填写配置并测试连接")

    def _save_custom_service_mode(self) -> None:
        replace(
            Settings.load(),
            custom_xiaozhi_service=self.custom_xiaozhi_service.get(),
        ).save()

    def test_local_model(self) -> None:
        endpoint = self.local_model_endpoint.get().strip()
        model = self.local_model_name.get().strip()
        supplied_key = self.local_model_api_key.get().strip()

        def work():
            self._set_status("正在测试模型辅助识别…")
            api_key = supplied_key or load_local_model_api_key()
            router = OpenAiCompatibleRouter(endpoint, api_key, model)
            router.test_connection()
            save_local_model_api_key(api_key)
            replace(
                Settings.load(),
                local_model_enabled=True,
                local_model_endpoint=endpoint.rstrip("/"),
                local_model_name=model,
            ).save()
            self.local_model_verified = True
            self.root.after(0, self.local_model_enabled.set, True)
            self.root.after(0, self.local_model_api_key.set, "")
            self.root.after(0, self.local_model_status.set, "测试成功，已启用")
            self.events.put("模型辅助识别测试成功。只有规则无法识别时才会调用该模型。")
            self._set_status("模型测试成功")
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "模型测试成功",
                    "API 已接通。模型辅助识别已经启用，标准菜单仍优先使用本地规则。",
                ),
            )

        self._background(work)

    def clear_local_model(self) -> None:
        clear_local_model_api_key()
        replace(Settings.load(), local_model_enabled=False).save()
        self.local_model_enabled.set(False)
        self.local_model_verified = False
        self.local_model_api_key.set("")
        self.local_model_status.set("密钥已清除")
        self._append_log("本机保存的模型 API Key 已清除。")

    def _choose_key(self) -> None:
        path = filedialog.askopenfilename(title="选择 SSH 私钥", filetypes=[("PEM 私钥", "*.pem"), ("所有文件", "*.*")])
        if path:
            self.key_path.set(path)

    def _api_base(self) -> str:
        if self.mode.get() == TEST_MODE:
            return f"http://127.0.0.1:{DEFAULT_PORT}/api"
        if self.mode.get() == LOCAL_MODE:
            return local_api_base(
                self.local_host.get(),
                self.local_port.get(),
                self.local_api_path.get(),
            )
        return https_api_base(self.https_url.get())

    def _ensure_tunnel(self) -> None:
        if self.mode.get() != TEST_MODE:
            return
        if self.tunnel_process and self.tunnel_process.poll() is None:
            if not self._port_open(DEFAULT_PORT):
                self._stop_process("tunnel_process")
                raise RuntimeError("SSH 隧道进程仍在运行，但本地端口不可用，请重新连接。")
            self.events.put("SSH 隧道已经可用。")
            return
        if self._port_open(DEFAULT_PORT):
            raise RuntimeError(
                f"本地端口 {DEFAULT_PORT} 已被其他程序占用。请关闭占用程序后重试。"
            )
        command = tunnel_command(self.server.get(), self.username.get(), self.key_path.get(), DEFAULT_PORT)
        self.tunnel_process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for _ in range(50):
            if self._port_open(DEFAULT_PORT):
                self.events.put("SSH 隧道连接成功。")
                return
            if self.tunnel_process.poll() is not None:
                error = self.tunnel_process.stderr.read().strip() if self.tunnel_process.stderr else ""
                raise RuntimeError("SSH 隧道建立失败。请检查私钥、服务器地址和防火墙。" + (f"\n{error[-300:]}" if error else ""))
            time.sleep(0.1)
        self._stop_process("tunnel_process")
        raise RuntimeError("SSH 隧道连接超时")

    @staticmethod
    def _port_open(port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            return False

    def open_binding_page(self) -> None:
        def work():
            self._set_status("正在准备绑定页面…")
            self._ensure_tunnel()
            url = binding_page_url(self._api_base())
            webbrowser.open(url)
            self.events.put("绑定页面已打开。登录后进入“设置 → 智能设备”生成绑定码。")
            self._set_status("等待输入绑定码")

        self._background(work)

    def bind_and_connect(self) -> None:
        code = self.link_code.get().strip()
        device_name = self.device_name.get().strip() or "小智客户端"
        endpoint = self.xiaozhi_endpoint.get().strip()

        def work():
            if not code:
                raise ValueError("请输入一次性绑定码")
            self._set_status("正在绑定设备…")
            self._ensure_tunnel()
            if endpoint:
                save_xiaozhi_endpoint(
                    endpoint,
                    allow_custom=self.custom_xiaozhi_service.get(),
                )
            else:
                load_xiaozhi_endpoint(
                    allow_custom=self.custom_xiaozhi_service.get(),
                )
            base_url = self._api_base()
            result = OrangeVCAdapter(base_url).bind(code, device_name)
            save_orangevc_credentials(base_url, str(result["token"]))
            self.events.put(f"OrangeVC 绑定成功：{result['deviceName']}。")
            self._probe_orangevc()
            self.root.after(0, self._refresh_saved_state)
            self._start_bridge()
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "绑定并连接成功",
                    f"设备“{result['deviceName']}”已经绑定，连接器已连接到小智。",
                ),
            )

        self._background(work)

    def connect_existing(self) -> None:
        def work():
            self._set_status("正在连接…")
            load_xiaozhi_endpoint(allow_custom=self.custom_xiaozhi_service.get())
            base_url, _token = load_orangevc_credentials()
            if urlparse(base_url).hostname in {"127.0.0.1", "localhost", "::1"}:
                self._ensure_tunnel()
            self._probe_orangevc()
            self._start_bridge()
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "连接成功", "连接器已连接到小智，可以开始语音使用 OrangeVC。"
                ),
            )

        self._background(work)

    def _start_bridge(self) -> None:
        if self.bridge_process and self.bridge_process.poll() is None:
            self.events.put("Bridge 已经在运行。")
            self._set_status("桥接运行中")
            return
        if self.local_model_enabled.get() and not self.local_model_verified:
            raise ValueError("模型配置尚未测试通过，请先点击“测试连接并启用”")
        if self.local_model_enabled.get():
            load_local_model_api_key()
        agent_mode = "api" if self.local_model_enabled.get() else "fake"
        (data_dir() / "platform-session.json").unlink(missing_ok=True)
        (data_dir() / "guided-conversation.json").unlink(missing_ok=True)
        command = [
            sys.executable,
            "-m",
            "orangevc_xiaozhi_connector",
            "run",
            "--agent",
            agent_mode,
            "--backend",
            "remote",
        ]
        self.bridge_process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._read_bridge_log, daemon=True).start()
        time.sleep(0.8)
        if self.bridge_process.poll() is not None:
            raise RuntimeError("Bridge 启动失败，请查看下方日志")
        route_mode = "规则优先，模型辅助" if agent_mode == "api" else "仅规则识别"
        self.events.put(f"连接器已启动（{route_mode}），正在等待小智语音调用。")
        self._set_status("桥接已启动，等待小智")

    def test_orangevc(self) -> None:
        def work():
            self._set_status("正在测试 OrangeVC…")
            self._probe_orangevc()
            self.events.put("OrangeVC 平台、设备授权和只读工具接口均正常。")
            self._set_status("OrangeVC 测试通过")
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "测试通过",
                    "OrangeVC 可以连接，设备授权有效，只读工具调用成功。",
                ),
            )

        self._background(work)

    def _probe_orangevc(self) -> dict:
        try:
            base_url, token = load_orangevc_credentials()
            if urlparse(base_url).hostname in {"127.0.0.1", "localhost", "::1"}:
                self._ensure_tunnel()
            result = OrangeVCClient(base_url, token).probe()
            balance = result.get("balance")
            label = "接口正常" if balance is None else f"接口正常 · 配额 {balance}"
            self.platform_verified = True
            self.root.after(0, self.platform_health.set, label)
            return result
        except Exception:
            self.platform_verified = False
            self.root.after(0, self.platform_health.set, "测试失败")
            raise

    def _read_bridge_log(self) -> None:
        process = self.bridge_process
        if not process or not process.stdout:
            return
        for line in process.stdout:
            clean = line.strip()
            if clean:
                self.events.put(redact(clean))
        if process.poll() not in (None, 0):
            self.events.put("Bridge 已断开，请检查网络或重新连接。")
            self._set_status("连接已断开")

    def clear_auth(self) -> None:
        if not messagebox.askyesno("清除授权", "确定删除本机保存的 OrangeVC 设备授权吗？\n网页中的设备记录仍需单独撤销。"):
            return
        self.stop()
        clear_orangevc_credentials()
        self._refresh_saved_state()
        self._append_log("本机 OrangeVC 授权已清除。")

    def stop(self) -> None:
        self._stop_process("bridge_process")
        self._stop_process("tunnel_process")
        (data_dir() / "platform-session.json").unlink(missing_ok=True)
        (data_dir() / "guided-conversation.json").unlink(missing_ok=True)
        write_runtime_state(
            bridgeState="stopped",
            mcpState="waiting",
            toolsDiscovered=[],
            lastError="",
        )
        self.status.set("已停止")
        self._append_log("连接已停止，小智客户端原有功能不受影响。")

    def open_security_status(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("安全与诊断")
        window.geometry("760x560")
        window.minsize(700, 500)
        window.transient(self.root)

        outer = ttk.Frame(window, padding=22)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="安全与诊断", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="这里只显示配置状态，不显示任何凭据内容。",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(4, 14))

        status_text = tk.StringVar()
        status_label = ttk.Label(
            outer,
            textvariable=status_text,
            justify="left",
            anchor="nw",
        )
        status_label.pack(fill="x")

        def refresh() -> None:
            status = credential_status()
            settings = Settings.load()
            bridge_running = bool(
                self.bridge_process and self.bridge_process.poll() is None
            )
            runtime = read_runtime_state()
            platform = (
                self.platform_health.get()
                if status["orangevc"]
                else "未绑定"
            )
            lines = [
                f"小智凭据：{'已保存' if status['xiaozhi'] else '未配置'}",
                f"OrangeVC 授权：{'已保存' if status['orangevc'] else '未绑定'}",
                f"模型密钥：{'已保存' if status['model'] else '未配置'}",
                f"连接模式：{'自定义兼容服务' if settings.custom_xiaozhi_service else '官方小智'}",
                f"连接进程：{'运行中' if bridge_running else '未运行'}",
                "",
                *diagnostic_lines(
                    runtime,
                    process_running=bridge_running,
                    platform_status=platform,
                ),
                "",
                f"运行数据：{data_dir()}",
                "",
                "检查结果：公网平台要求 HTTPS；敏感信息保存在系统凭据库；",
                "日志会脱敏 Authorization、Token、绑定码、API Key 和 URL 查询凭据。",
            ]
            status_text.set("\n".join(lines))
            self._refresh_saved_state()

        def clear_part(label: str, operation, stop_connection: bool = False) -> None:
            if not messagebox.askyesno(
                "确认清理",
                f"确定从本机系统凭据库删除{label}吗？",
                parent=window,
            ):
                return
            if stop_connection:
                self.stop()
            operation()
            refresh()

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(20, 0))
        ttk.Button(actions, text="刷新诊断", command=refresh).pack(side="left")
        ttk.Button(actions, text="测试 OrangeVC", command=self.test_orangevc).pack(side="left", padx=8)
        ttk.Button(
            actions,
            text="打开运行目录",
            command=lambda: os.startfile(data_dir()),
        ).pack(side="left")

        cleanup = ttk.LabelFrame(outer, text="凭据清理", padding=12)
        cleanup.pack(fill="x", pady=(16, 0))
        ttk.Button(
            cleanup,
            text="清除小智凭据",
            command=lambda: clear_part("小智凭据", clear_xiaozhi_endpoint, True),
        ).pack(side="left")
        ttk.Button(
            cleanup,
            text="清除 OrangeVC 授权",
            command=lambda: clear_part(" OrangeVC 授权", clear_orangevc_credentials, True),
        ).pack(side="left", padx=8)
        ttk.Button(
            cleanup,
            text="清除模型密钥",
            command=lambda: clear_part("模型密钥", clear_local_model_api_key),
        ).pack(side="left")
        ttk.Button(
            cleanup,
            text="清除全部",
            command=lambda: clear_part("全部连接器凭据", clear_all_credentials, True),
        ).pack(side="right")
        refresh()

    def _stop_process(self, attribute: str) -> None:
        process = getattr(self, attribute)
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        setattr(self, attribute, None)

    def _refresh_saved_state(self) -> None:
        try:
            load_xiaozhi_endpoint()
            self.saved_xiaozhi.set("已安全保存")
        except Exception:
            self.saved_xiaozhi.set("未配置")
        try:
            base_url, _token = load_orangevc_credentials()
            self.saved_orangevc.set("已绑定 " + base_url)
            if not self.platform_verified:
                self.platform_health.set("授权已保存，待测试")
            if base_url.startswith("https://"):
                self.mode.set(HTTPS_MODE)
                self.https_url.set(base_url)
            elif urlparse(base_url).port == DEFAULT_PORT:
                self.mode.set(TEST_MODE)
            else:
                parsed = urlparse(base_url)
                self.mode.set(LOCAL_MODE)
                self.local_host.set(parsed.hostname or "127.0.0.1")
                self.local_port.set(str(parsed.port or 80))
                self.local_api_path.set(parsed.path or "/api")
            self._switch_mode()
        except Exception:
            self.saved_orangevc.set("未绑定")
            self.platform_verified = False
            self.platform_health.set("未绑定")

    def _refresh_connection_overview(self) -> None:
        process_running = bool(
            self.bridge_process and self.bridge_process.poll() is None
        )
        state = read_runtime_state()
        self.xiaozhi_health.set(bridge_summary(state, process_running))
        self.tools_health.set(tool_discovery_summary(state))
        self.tool_call_health.set(last_tool_call_summary(state))

    def _background(self, function) -> None:
        self._set_busy(True)

        def runner():
            try:
                function()
            except Exception as exc:
                self.events.put("错误：" + str(exc))
                self._set_status("操作失败")
                self.root.after(0, lambda: messagebox.showerror("操作失败", str(exc)))
            finally:
                self._set_busy(False)

        threading.Thread(target=runner, daemon=True).start()

    def _set_status(self, value: str) -> None:
        self.root.after(0, self.status.set, value)

    def _set_busy(self, busy: bool) -> None:
        def update():
            if busy:
                self.progress.start(12)
            else:
                self.progress.stop()
        self.root.after(0, update)

    def _poll_events(self) -> None:
        try:
            while True:
                self._append_log(self.events.get_nowait())
        except queue.Empty:
            pass
        now = time.monotonic()
        if now - self._last_overview_refresh >= 1:
            self._last_overview_refresh = now
            self._refresh_connection_overview()
        self.root.after(150, self._poll_events)

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M:%S ") + text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def close(self) -> None:
        self._stop_process("bridge_process")
        self._stop_process("tunnel_process")
        write_runtime_state(
            bridgeState="stopped",
            mcpState="waiting",
            toolsDiscovered=[],
            lastError="",
        )
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ConnectorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
