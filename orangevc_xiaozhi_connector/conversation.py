from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from .client import OrangeVCClient


TOPIC_OPTIONS = ["创意编程", "游戏开发", "WebGL", "AI智能体", "RAG检索增强", "自托管", "ESP32", "树莓派", "其他"]
PURPOSE_OPTIONS = ["学习 AI 编程知识", "应对求职面试", "赚钱、接单或创业", "探索技术兴趣"]
EXPERIENCE_OPTIONS = ["新手入门", "1-3年", "3年以上"]
LANGUAGE_OPTIONS = ["Python", "JavaScript", "TypeScript", "Java", "C++", "其他", "暂时不会"]
TIME_OPTIONS = ["每周少于5小时", "每周5-15小时", "每周15小时以上"]
LEADERBOARD_PERIOD_OPTIONS = ["本周涨星最快", "本周最新", "全时段最热门"]
LEADERBOARD_TOPICS = {
    "全部方向": None,
    "创意编程": "creative-coding",
    "游戏开发": "game-development",
    "WebGL": "WebGL",
    "Canvas": "Canvas",
    "AI 智能体": "ai-agents",
    "RAG": "RAG",
    "自托管": "self-hosted",
    "Home Assistant": "home-assistant",
    "ESP32": "ESP32",
    "树莓派": "raspberry-pi",
}
PLATFORM_OPTIONS = [
    "查询配额",
    "GitHub 榜单",
    "智能分析",
    "方案设计",
    "上线体检",
    "发现或查看开源 Issue",
    "Issue 岗位匹配",
    "贡献指南",
    "最近语音任务",
    "未读通知",
]


class ConversationStore:
    """Persist the single active local voice workflow without storing credentials."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            try:
                value = json.loads(self.path.read_text(encoding="utf-8"))
                return value if isinstance(value, dict) else {}
            except (OSError, json.JSONDecodeError):
                return {}

    def save(self, state: dict[str, Any]) -> None:
        with self._lock:
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)

    def clear(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)


class PlatformSessionStore:
    """Keep platform activation across transient MCP subprocess reconnects."""

    def __init__(self, path: Path, lifetime_seconds: int = 12 * 60 * 60):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lifetime_seconds = lifetime_seconds
        self._lock = threading.RLock()

    def activate(self) -> None:
        with self._lock:
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"activeUntil": time.time() + self.lifetime_seconds}),
                encoding="utf-8",
            )
            temporary.replace(self.path)

    def is_active(self) -> bool:
        with self._lock:
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                active = float(payload.get("activeUntil", 0)) > time.time()
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                active = False
            if not active:
                self.path.unlink(missing_ok=True)
            return active

    def clear(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)


class GuidedConversation:
    """Stateful voice form for trend recommendations and plan generation."""

    def __init__(
        self,
        client: OrangeVCClient,
        store: ConversationStore,
        platform_store: PlatformSessionStore | None = None,
    ):
        self.client = client
        self.store = store
        self.platform_store = platform_store or PlatformSessionStore(
            store.path.with_name("platform-session.json")
        )
        self.platform_active = self.platform_store.is_active()

    def prepare(self, instruction: str) -> dict[str, Any] | None:
        message = instruction.strip()
        if self._is_platform_activation(message):
            self.platform_active = True
            self.platform_store.activate()
            self.store.clear()
            state = {"workflow": "orangevc_menu", "step": "PLATFORM_MENU", "data": {}}
            return self._save_and_prompt(
                state,
                "可以使用了，你想使用什么功能呢？目前可以使用："
                + "、".join(PLATFORM_OPTIONS)
                + "。请直接说出你要使用的功能。",
                PLATFORM_OPTIONS,
            )
        if self._is_platform_exit(message):
            self.platform_active = False
            self.platform_store.clear()
            self.store.clear()
            return self._local("已退出 OrangeVC 平台模式。", status="SUCCEEDED")
        self.platform_active = self.platform_store.is_active()
        if not self.platform_active:
            if self._looks_like_platform_request(message):
                return self._local(
                    "请先问我：可以使用 OrangeVC 平台了吗。",
                    options=["可以使用 OrangeVC 平台了吗"],
                    awaiting=True,
                )
            return None

        state = self.store.load()
        if not state:
            if self._asks_for_platform_menu(message):
                state = {"workflow": "orangevc_menu", "step": "PLATFORM_MENU", "data": {}}
                return self._save_and_prompt(
                    state,
                    "OrangeVC 当前可以使用：" + "、".join(PLATFORM_OPTIONS) + "。请选择一项。",
                    PLATFORM_OPTIONS,
                )
            if self._starts_direct_plan(message):
                state = {"workflow": "direct_plan", "step": "PLAN_DIRECT_SUMMARY", "data": {}}
                return self._save_and_prompt(
                    state,
                    "请描述你想设计的项目，包括项目目标、主要用户和核心使用场景。",
                )
            if not self._starts_trend_workflow(message):
                return None
            return self._start_trend_workflow()

        if self._asks_for_platform_menu(message) and state.get("step") not in {
            "TREND_RUNNING", "PLAN_RUNNING", "TREND_PREPARED", "PLAN_PREPARED"
        }:
            menu_state = {"workflow": "orangevc_menu", "step": "PLATFORM_MENU", "data": {}}
            return self._save_and_prompt(
                menu_state,
                "OrangeVC 当前可以使用：" + "、".join(PLATFORM_OPTIONS) + "。请选择一项。",
                PLATFORM_OPTIONS,
            )

        if self._is_cancel(message):
            task_id = state.get("taskId")
            if task_id and state.get("step", "").endswith("PREPARED"):
                try:
                    self.client.cancel(str(task_id))
                except Exception:
                    pass
            self.store.clear()
            return self._local("已取消当前语音流程。", status="CANCELLED")

        step = state.get("step")
        if step in {"TREND_RUNNING", "PLAN_RUNNING"}:
            return self.observe_status(self.client.status(str(state.get("taskId", ""))))
        if step in {"TREND_PREPARED", "PLAN_PREPARED"}:
            if self._is_yes(message):
                return self.observe_confirm(self.client.confirm(str(state["taskId"])))
            return self._local("这个操作正在等待确认。请说确认继续，或者说取消。", options=["确认继续", "取消"])

        handlers = {
            "PLATFORM_MENU": self._handle_platform_menu,
            "TREND_TOPICS": self._capture_topics,
            "TREND_PURPOSE": self._capture_purpose,
            "TREND_EXPERIENCE": self._capture_experience,
            "TREND_LANGUAGES": self._capture_languages,
            "TREND_TIME": self._capture_time,
            "TREND_CONFIRM": self._confirm_trend_profile,
            "TREND_READ_CONFIRM": self._handle_trend_read,
            "TREND_CHOOSE": self._choose_recommendation,
            "TREND_SELECTED": self._offer_plan_import,
            "PLAN_AUDIENCE": self._resume_legacy_plan_import,
            "PLAN_FEATURES": self._resume_legacy_plan_import,
            "PLAN_CONSTRAINTS": self._resume_legacy_plan_import,
            "PLAN_CONFIRM": self._resume_legacy_plan_import,
            "PLAN_READ_CONFIRM": self._handle_plan_read,
            "PLAN_CONTINUE": self._continue_plan,
            "PLAN_DIRECT_SUMMARY": self._capture_direct_plan_summary,
            "LEADERBOARD_PERIOD": self._capture_leaderboard_period,
            "LEADERBOARD_TOPIC": self._capture_leaderboard_topic,
            "LEADERBOARD_CHOOSE": self._choose_leaderboard_repository,
        }
        handler = handlers.get(str(step))
        if handler is None:
            self.store.clear()
            return None
        return handler(state, message)

    def _handle_platform_menu(self, state: dict[str, Any], message: str) -> dict[str, Any] | None:
        lowered = message.lower()
        if "配额" in message or "余额" in message:
            self.store.clear()
            return self.client.prepare("quota.balance.read", {}, "查询 OrangeVC 当前配额")
        if "榜单" in message and "issue" not in lowered:
            state = {"workflow": "github_leaderboard", "step": "LEADERBOARD_PERIOD", "data": {}}
            return self._save_and_prompt(
                state,
                "你想查看本周涨星最快、本周最新，还是全时段最热门项目？",
                LEADERBOARD_PERIOD_OPTIONS,
            )
        if self._starts_trend_workflow(message) or "智能分析" in message:
            self.store.clear()
            return self._start_trend_workflow()
        if "方案设计" in message or ("方案" in message and "设计" in message):
            state = {"workflow": "direct_plan", "step": "PLAN_DIRECT_SUMMARY", "data": {}}
            return self._save_and_prompt(
                state,
                "请描述你想设计的项目，包括项目目标、主要用户和核心使用场景。",
            )
        if "上线体检" in message or "体检" in message:
            self.store.clear()
            return self.client.prepare("launch_check.project.list", {}, "查询最近的上线体检")
        if "最近" in message and ("任务" in message or "语音" in message):
            self.store.clear()
            return self.client.prepare("agent.task.list", {"limit": 5}, "查询最近语音任务")
        if "通知" in message or "消息" in message:
            self.store.clear()
            return self.client.prepare("notification.unread.read", {}, "查询未读通知")
        issue_id = self._issue_id(message)
        if "岗位" in message or "职位" in message:
            if issue_id is None:
                return self._repeat(state, "请同时说出 OrangeVC 页面显示的 Issue 编号。")
            self.store.clear()
            return None
        if "指南" in message or ("贡献" in message and ("issue" in lowered or "开源" in message)):
            if issue_id is None:
                return self._repeat(state, "请同时说出 OrangeVC 页面显示的 Issue 编号。")
            self.store.clear()
            return None
        if "issue" in lowered or "开源" in message:
            self.store.clear()
            if issue_id is not None and ("查看" in message or "详情" in message):
                return self.client.prepare(
                    "open_source.issue.detail", {"issueId": issue_id}, f"查看 Issue {issue_id} 详情"
                )
            return self.client.prepare(
                "open_source.issue.list", {"updatedDays": 30}, "查询近期可参与的开源 Issue"
            )
        return self._repeat(state, "请从 OrangeVC 功能菜单中选择一项。", PLATFORM_OPTIONS)

    def _capture_leaderboard_period(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if "最新" in message or "新增" in message:
            period = "new"
            period_label = "本周最新"
        elif "全时" in message or "最热门" in message or "历史" in message:
            period = "all"
            period_label = "全时段最热门"
        elif "涨星" in message or "本周" in message:
            period = "week"
            period_label = "本周涨星最快"
        else:
            return self._repeat(
                state,
                "请选择本周涨星最快、本周最新或全时段最热门。",
                LEADERBOARD_PERIOD_OPTIONS,
            )
        state["data"]["period"] = period
        state["data"]["periodLabel"] = period_label
        state["step"] = "LEADERBOARD_TOPIC"
        return self._save_and_prompt(
            state,
            "接下来请选择技术方向，也可以选择全部方向。",
            list(LEADERBOARD_TOPICS.keys()),
        )

    def _capture_leaderboard_topic(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        topic_label = self._leaderboard_topic_label(message)
        if topic_label is None:
            return self._repeat(
                state,
                "没有识别到这个方向，请从屏幕上的方向中选择，或者说全部方向。",
                list(LEADERBOARD_TOPICS.keys()),
            )
        parameters = {
            "period": state["data"]["period"],
            "size": 5,
        }
        topic_name = LEADERBOARD_TOPICS[topic_label]
        if topic_name:
            parameters["topicName"] = topic_name
        result = self.client.prepare(
            "leaderboard.github.list",
            parameters,
            f"查询{state['data']['periodLabel']}的{topic_label} GitHub 榜单",
        )
        payload = result.get("result") if isinstance(result.get("result"), dict) else {}
        records = payload.get("records") if isinstance(payload, dict) else []
        records = records if isinstance(records, list) else []
        if not records:
            self.store.clear()
            result = dict(result)
            result["spokenMessage"] = (
                f"当前没有找到{state['data']['periodLabel']}的{topic_label}项目，"
                "可以稍后再试或换一个方向。"
            )
            return result
        state["data"]["topicLabel"] = topic_label
        state["data"]["repositories"] = records[:5]
        state["step"] = "LEADERBOARD_CHOOSE"
        options = [
            f"{index + 1}. {item.get('name') or item.get('fullName') or '未命名项目'}"
            for index, item in enumerate(state["data"]["repositories"])
        ]
        return self._save_and_prompt(
            state,
            f"已经找到 {len(options)} 个项目。请选择第几个，我会读出对应卡片的内容。",
            options,
        )

    def _choose_leaderboard_repository(
        self, state: dict[str, Any], message: str
    ) -> dict[str, Any]:
        records = state["data"].get("repositories", [])
        index = self._selection_index(message, records)
        if index is None:
            options = [
                f"{i + 1}. {item.get('name') or item.get('fullName') or '未命名项目'}"
                for i, item in enumerate(records)
            ]
            return self._repeat(state, "请说第一个到第五个中的一个。", options)
        item = records[index]
        name = str(item.get("name") or "未命名项目")
        full_name = str(item.get("fullName") or name)
        description = str(item.get("descriptionZh") or item.get("description") or "暂无描述")
        stars = item.get("stars") or 0
        language = str(item.get("language") or "未标注")
        spoken = (
            f"第 {index + 1} 个项目，{name}。仓库名称是 {full_name}。"
            f"{description}。星标数量 {stars}，主要语言是 {language}。"
        )
        options = [
            f"{i + 1}. {repo.get('name') or repo.get('fullName') or '未命名项目'}"
            for i, repo in enumerate(records)
        ]
        return self._repeat(
            state,
            spoken + "你还可以选择其他编号，或者说功能菜单。",
            options,
        )

    @staticmethod
    def _leaderboard_topic_label(message: str) -> str | None:
        normalized = message.lower().replace(" ", "")
        aliases = {
            "全部方向": ("全部", "不限", "所有"),
            "创意编程": ("创意编程", "creativecoding"),
            "游戏开发": ("游戏", "gamedevelopment"),
            "WebGL": ("webgl",),
            "Canvas": ("canvas",),
            "AI 智能体": ("ai智能体", "智能体", "aiagent"),
            "RAG": ("rag", "检索增强"),
            "自托管": ("自托管", "selfhosted"),
            "Home Assistant": ("homeassistant", "智能家居"),
            "ESP32": ("esp32",),
            "树莓派": ("树莓派", "raspberrypi"),
        }
        for label, words in aliases.items():
            if any(word in normalized for word in words):
                return label
        return None

    def _start_trend_workflow(self) -> dict[str, Any]:
        state = {"workflow": "trend_to_plan", "step": "TREND_TOPICS", "data": {}}
        return self._save_and_prompt(
            state,
            "你对什么技术方向感兴趣？可以选择一个或多个，也可以说自己的方向。",
            TOPIC_OPTIONS,
        )

    def _capture_direct_plan_summary(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if len(message) < 10:
            return self._repeat(
                state,
                "项目描述还不够完整，请至少说明项目目标、主要用户或使用场景。",
            )
        state["data"]["planSummary"] = message
        state["data"]["planPhase"] = 1
        result = self.client.prepare(
            "plan.phase.generate",
            {"phase": 1, "summary": message},
            "生成方案设计第 1 阶段",
        )
        state["step"] = "PLAN_PREPARED"
        state["taskId"] = result.get("taskId")
        self.store.save(state)
        return result

    def observe_confirm(self, result: dict[str, Any]) -> dict[str, Any]:
        state = self.store.load()
        if not state:
            return result
        status = str(result.get("status", ""))
        if status in {"QUEUED", "RUNNING"}:
            state["step"] = "TREND_RUNNING" if state.get("step") == "TREND_PREPARED" else "PLAN_RUNNING"
            state["taskId"] = result.get("taskId")
            self.store.save(state)
            result = dict(result)
            result.update({
                "busy": True,
                "displayText": "智能分析生成中" if state["step"] == "TREND_RUNNING" else "方案设计生成中",
                "spokenMessage": "已经开始生成。生成期间当前 OrangeVC 语音流程会保持锁定，完成后我会主动提示你。",
            })
        elif status in {"FAILED", "CANCELLED", "EXPIRED"}:
            self.store.clear()
        return result

    def observe_status(self, result: dict[str, Any]) -> dict[str, Any]:
        state = self.store.load()
        if not state:
            return result
        status = str(result.get("status", ""))
        if status in {"PREPARED", "QUEUED", "RUNNING"}:
            result = dict(result)
            result["busy"] = status in {"QUEUED", "RUNNING"}
            result["displayText"] = "智能分析生成中" if state.get("step") == "TREND_RUNNING" else "方案设计生成中"
            if result["busy"]:
                result["spokenMessage"] = "还在生成中，当前不能开始其他 OrangeVC 操作。完成后我会主动为你列出下一步选项。"
            return result
        if status != "SUCCEEDED":
            self.store.clear()
            return result
        if result.get("actionKey") == "trend.profile.generate":
            return self._finish_trend(state, result)
        if result.get("actionKey") == "plan.phase.generate":
            return self._finish_plan_phase(state, result)
        return result

    def observe_cancel(self, result: dict[str, Any]) -> dict[str, Any]:
        self.store.clear()
        return result

    def _capture_topics(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        values = self._split_values(message)
        if not values:
            return self._repeat(state, "请至少说一个感兴趣的方向。", TOPIC_OPTIONS)
        state["data"]["topics"] = values
        state["step"] = "TREND_PURPOSE"
        return self._save_and_prompt(state, "为什么想做这个方向的项目？", PURPOSE_OPTIONS)

    def _capture_purpose(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if len(message) < 2:
            return self._repeat(state, "请说说你的主要目的。", PURPOSE_OPTIONS)
        state["data"]["purpose"] = message
        state["step"] = "TREND_EXPERIENCE"
        return self._save_and_prompt(state, "你的编程基础怎么样？", EXPERIENCE_OPTIONS)

    def _capture_experience(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if len(message) < 2:
            return self._repeat(state, "请说明你的编程基础。", EXPERIENCE_OPTIONS)
        state["data"]["experience"] = message
        state["step"] = "TREND_LANGUAGES"
        return self._save_and_prompt(state, "你会哪些编程语言？暂时不会也可以直接说没有。", LANGUAGE_OPTIONS)

    def _capture_languages(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        state["data"]["languages"] = [] if any(word in message for word in ("没有", "不会", "零基础")) else self._split_values(message)
        state["step"] = "TREND_TIME"
        return self._save_and_prompt(state, "你每周能投入多少时间？", TIME_OPTIONS)

    def _capture_time(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if len(message) < 2:
            return self._repeat(state, "请说明每周可以投入的时间。", TIME_OPTIONS)
        state["data"]["timeCommitment"] = message
        state["data"]["useRag"] = True
        state["step"] = "TREND_CONFIRM"
        data = state["data"]
        summary = (
            f"方向是{'、'.join(data['topics'])}；目的是{data['purpose']}；"
            f"基础是{data['experience']}；每周投入{data['timeCommitment']}。是否开始智能分析？"
        )
        return self._save_and_prompt(state, summary, ["开始分析", "取消"])

    def _confirm_trend_profile(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if not self._is_yes(message):
            return self._repeat(state, "请说开始分析，或者说取消。", ["开始分析", "取消"])
        result = self.client.prepare("trend.profile.generate", state["data"], "根据语音画像生成智能趋势分析")
        state["step"] = "TREND_PREPARED"
        state["taskId"] = result.get("taskId")
        self.store.save(state)
        return result

    def _finish_trend(self, state: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        payload = result.get("result") if isinstance(result.get("result"), dict) else {}
        recommendations = payload.get("recommendations") if isinstance(payload, dict) else []
        recommendations = recommendations if isinstance(recommendations, list) else []
        if not recommendations:
            self.store.clear()
            result = dict(result)
            result["spokenMessage"] = "智能分析完成了，但这次没有生成可选择的项目。完整分析已保存到网站记录。"
            return result
        state["data"]["trendResult"] = payload
        state["data"]["recommendations"] = recommendations[:3]
        state["step"] = "TREND_READ_CONFIRM"
        state.pop("taskId", None)
        self.store.save(state)
        result = dict(result)
        result.update({
            "awaitingInput": True,
            "displayOptions": ["朗读分析结果", "暂不朗读"],
            "displayText": "智能分析已完成",
            "spokenMessage": "智能分析已经完成。是否需要我读给你听？",
        })
        return result

    def _handle_trend_read(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if not self._wants_read(message) and not self._declines_read(message):
            return self._repeat(state, "请说朗读，或者说不读。", ["朗读分析结果", "暂不朗读"])
        state["step"] = "TREND_CHOOSE"
        recommendations = state["data"].get("recommendations", [])
        options = [f"{index + 1}. {item.get('name', '未命名项目')}"
                   for index, item in enumerate(recommendations)]
        if self._wants_read(message):
            prompt = self._trend_spoken_summary(state) + "。请选择一个项目，我可以继续介绍并导入方案设计。"
        else:
            prompt = "好的，暂不朗读。推荐项目已经显示在屏幕上，请选择一个项目。"
        return self._save_and_prompt(state, prompt, options)

    def _choose_recommendation(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        recommendations = state["data"].get("recommendations", [])
        index = self._selection_index(message, recommendations)
        if index is None:
            options = [f"{i + 1}. {item.get('name', '未命名项目')}" for i, item in enumerate(recommendations)]
            return self._repeat(state, "请说第一个、第二个或第三个。", options)
        selected = recommendations[index]
        state["data"]["selected"] = selected
        state["step"] = "TREND_SELECTED"
        name = str(selected.get("name", "这个项目"))
        description = str(selected.get("description", "暂无项目介绍"))
        difficulty = str(selected.get("difficulty", "未知"))
        reason = str(selected.get("recommendReason", ""))
        spoken = f"{name}。难度{difficulty}。{description}"
        if reason:
            spoken += f" 推荐理由是：{reason}"
        spoken = spoken[:700] + "。是否一键导入方案设计？"
        return self._save_and_prompt(state, spoken, ["导入方案设计", "暂不导入"])

    def _offer_plan_import(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if not self._is_yes(message) and "导入" not in message:
            self.store.clear()
            return self._local("好的，推荐结果已经保存在网站记录中。", status="SUCCEEDED")
        return self._prepare_imported_plan(state)

    def _resume_legacy_plan_import(self, state: dict[str, Any], _message: str) -> dict[str, Any]:
        return self._prepare_imported_plan(state)

    def _prepare_imported_plan(self, state: dict[str, Any]) -> dict[str, Any]:
        data = state["data"]
        summary = self._build_imported_plan_summary(data)
        data["planSummary"] = summary
        data["planPhase"] = 1
        result = self.client.prepare("plan.phase.generate", {"phase": 1, "summary": summary}, "生成方案设计第 1 阶段")
        state["step"] = "PLAN_PREPARED"
        state["taskId"] = result.get("taskId")
        self.store.save(state)
        return result

    def _finish_plan_phase(self, state: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        payload = result.get("result") if isinstance(result.get("result"), dict) else {}
        phase = int(payload.get("phase") or state.get("data", {}).get("planPhase") or 1)
        content = str(payload.get("content") or "").strip()
        result = dict(result)
        state["data"]["planPhase"] = phase
        state["data"]["lastPlanContent"] = content
        state["step"] = "PLAN_READ_CONFIRM"
        state.pop("taskId", None)
        self.store.save(state)
        result.update({
            "awaitingInput": True,
            "displayOptions": ["朗读本阶段", "暂不朗读"],
            "displayText": f"第 {phase} 阶段完成",
            "spokenMessage": f"方案设计第 {phase} 阶段已经完成。是否需要我读给你听？",
        })
        return result

    def _handle_plan_read(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if not self._wants_read(message) and not self._declines_read(message):
            return self._repeat(state, "请说朗读，或者说不读。", ["朗读本阶段", "暂不朗读"])
        data = state["data"]
        phase = int(data.get("planPhase", 1))
        prefix = ""
        if self._wants_read(message):
            content = str(data.get("lastPlanContent") or "").strip()
            prefix = (content if content else "本阶段没有可朗读的正文") + "。"
        if phase >= 4:
            self.store.clear()
            return self._local(
                prefix + "四个阶段的方案设计已经全部完成，完整内容也已保存到网站记录。",
                status="SUCCEEDED",
            )
        state["step"] = "PLAN_CONTINUE"
        prompt = prefix + f"是否进入方案设计第 {phase + 1} 阶段？"
        return self._save_and_prompt(
            state,
            prompt,
            [f"进入第 {phase + 1} 阶段", "暂时结束"],
        )

    def _continue_plan(self, state: dict[str, Any], message: str) -> dict[str, Any]:
        if not self._is_yes(message) and not any(term in message for term in ("继续", "进入", "下一阶段")):
            self.store.clear()
            return self._local("好的，当前方案阶段已经保存在网站任务记录中。", status="SUCCEEDED")
        phase = int(state["data"].get("planPhase", 1)) + 1
        result = self.client.prepare("plan.phase.generate", {"phase": phase}, f"生成方案设计第 {phase} 阶段")
        state["data"]["planPhase"] = phase
        state["step"] = "PLAN_PREPARED"
        state["taskId"] = result.get("taskId")
        self.store.save(state)
        return result

    @staticmethod
    def _build_imported_plan_summary(data: dict[str, Any]) -> str:
        selected = data.get("selected") if isinstance(data.get("selected"), dict) else {}
        trend_result = data.get("trendResult") if isinstance(data.get("trendResult"), dict) else {}
        profile = {
            "感兴趣方向": data.get("topics", []),
            "项目目的": data.get("purpose", ""),
            "编程基础": data.get("experience", ""),
            "编程语言": data.get("languages", []),
            "每周投入": data.get("timeCommitment", ""),
        }
        summary = (
            "以下内容由 OrangeVC 智能分析一键导入，请直接据此进行方案设计，不要重复询问用户。\n"
            f"用户画像：{json.dumps(profile, ensure_ascii=False)}\n"
            f"选定项目：{json.dumps(selected, ensure_ascii=False)}\n"
            f"智能分析：{json.dumps(trend_result.get('analysis', {}), ensure_ascii=False)}"
        )
        return summary[:9_800]

    @staticmethod
    def _trend_spoken_summary(state: dict[str, Any]) -> str:
        data = state.get("data", {})
        trend_result = data.get("trendResult") if isinstance(data.get("trendResult"), dict) else {}
        analysis = trend_result.get("analysis") if isinstance(trend_result.get("analysis"), dict) else {}
        parts = []
        for label, key in (("趋势判断", "trend"), ("发展前景", "prospect"),
                           ("市场需求", "demand"), ("总结", "summary")):
            value = str(analysis.get(key) or "").strip()
            if value:
                parts.append(f"{label}：{value}")
        recommendations = data.get("recommendations", [])
        for index, item in enumerate(recommendations):
            name = str(item.get("name") or "未命名项目")
            description = str(item.get("description") or "").strip()
            parts.append(f"第 {index + 1} 个项目，{name}" + (f"：{description}" if description else ""))
        return "。".join(parts) or "本次分析生成了项目推荐，详细内容已保存在网站记录中"

    def _save_and_prompt(self, state: dict[str, Any], message: str,
                         options: list[str] | None = None) -> dict[str, Any]:
        state["lastPrompt"] = message
        state["lastOptions"] = options or []
        self.store.save(state)
        return self._local(message, options=options, awaiting=True)

    def _repeat(self, state: dict[str, Any], prefix: str,
                options: list[str] | None = None) -> dict[str, Any]:
        prompt = state.get("lastPrompt", "")
        return self._local(f"{prefix} {prompt}".strip(), options=options or state.get("lastOptions"), awaiting=True)

    @staticmethod
    def _local(message: str, status: str = "COLLECTING",
               options: list[str] | None = None, awaiting: bool = False) -> dict[str, Any]:
        return {
            "supported": True,
            "status": status,
            "needsConfirmation": False,
            "quotaCost": 0,
            "awaitingInput": awaiting,
            "displayOptions": options or [],
            "displayText": "\n".join(options) if options else message,
            "spokenMessage": message,
        }

    @staticmethod
    def _starts_trend_workflow(message: str) -> bool:
        return any(term in message for term in ("智能分析", "榨汁分析", "趋势分析", "项目推荐分析"))

    @staticmethod
    def _starts_direct_plan(message: str) -> bool:
        return "方案设计" in message or ("设计方案" in message and "导入" not in message)

    @staticmethod
    def _is_platform_activation(message: str) -> bool:
        normalized = re.sub(r"[\s，。！？、,.!?：:]", "", message).lower()
        normalized = normalized.replace("orange vc", "orangevc")
        has_platform_context = "orangevc" in normalized or "平台" in normalized
        if not has_platform_context:
            return False
        activation_terms = (
            "使用",
            "可用",
            "可以用",
            "能用",
            "支持",
            "连接",
            "进入",
            "开启",
            "启动",
            "启用",
            "激活",
            "功能",
        )
        return any(term in normalized for term in activation_terms)

    @staticmethod
    def _is_platform_exit(message: str) -> bool:
        lowered = message.lower().replace(" ", "")
        return ("orangevc" in lowered or "平台模式" in message) and any(
            term in message for term in ("退出", "断开", "结束使用", "停止使用")
        )

    @staticmethod
    def _asks_for_platform_menu(message: str) -> bool:
        return any(term in message for term in ("功能菜单", "有什么功能", "能做什么", "可以使用什么"))

    @staticmethod
    def _looks_like_platform_request(message: str) -> bool:
        lowered = message.lower()
        return any(term in lowered for term in (
            "orangevc", "配额", "余额", "智能分析", "趋势", "方案",
            "体检", "榜单", "issue", "开源", "贡献指南", "岗位匹配", "语音任务", "任务记录", "通知",
        ))

    @staticmethod
    def _issue_id(message: str) -> int | None:
        match = re.search(r"(?:issue|编号)\s*[#：:]?\s*(\d+)", message, re.IGNORECASE)
        return int(match.group(1)) if match else None

    @staticmethod
    def _is_cancel(message: str) -> bool:
        return any(term in message for term in ("取消", "退出", "停止", "不做了"))

    @staticmethod
    def _is_yes(message: str) -> bool:
        if any(term in message for term in ("不开始", "不要", "不用", "暂不", "否")):
            return False
        return any(term in message for term in ("确认", "开始", "继续", "进入", "导入", "可以", "好的", "是", "要"))

    @staticmethod
    def _wants_read(message: str) -> bool:
        if GuidedConversation._declines_read(message):
            return False
        return any(term in message for term in ("朗读", "读给我听", "读一下", "要读", "读"))

    @staticmethod
    def _declines_read(message: str) -> bool:
        return any(term in message for term in ("不朗读", "不用读", "不要读", "不读", "跳过朗读", "暂不朗读"))

    @staticmethod
    def _split_values(message: str) -> list[str]:
        cleaned = re.sub(r"^(我对|我会|感兴趣的是|方向是|语言是)", "", message.strip())
        return [part.strip() for part in re.split(r"[、，,/]|以及|和", cleaned) if part.strip()][:6]

    @staticmethod
    def _selection_index(message: str, recommendations: list[dict[str, Any]]) -> int | None:
        words = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4,
                 "1": 0, "2": 1, "3": 2, "4": 3, "5": 4}
        match = re.search(r"第?\s*([一二三四五12345])\s*(?:个|项|号)?", message)
        if match:
            index = words[match.group(1)]
            return index if index < len(recommendations) else None
        for index, item in enumerate(recommendations):
            name = str(item.get("name", ""))
            if name and name in message:
                return index
        return None
