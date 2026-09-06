from __future__ import annotations

import copy
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
STATIC_ASSET_ROOT = (ROOT / "static" / "assets").resolve()
STATIC_ASSET_URL_PREFIX = "/static/assets/"
QUESTION_ASSET_ROOT = (STATIC_ASSET_ROOT / "questions").resolve()
QUESTION_ASSET_URL_PREFIX = "/static/assets/questions/"
QUESTION_IMAGE_FITS = {"contain", "cover"}
THEME_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")
THEME_KEYS = {
    "background",
    "background_alt",
    "card",
    "text",
    "text_soft",
    "text_faint",
    "primary",
    "primary_dark",
    "primary_deep",
    "primary_soft",
    "accent",
    "accent_dark",
    "accent_soft",
    "danger",
    "line",
}


@dataclass(frozen=True)
class Settings:
    root: Path
    config_path: Path
    db_path: Path
    upload_dir: Path
    session_secret: str
    data: dict[str, Any]

    @property
    def event(self) -> dict[str, Any]:
        return self.data["event"]

    @property
    def checkpoints(self) -> list[dict[str, Any]]:
        return self.data["checkpoints"]

    @property
    def activities(self) -> list[dict[str, Any]]:
        return self.data["activities"]

    @property
    def start_at(self) -> datetime:
        return datetime.fromisoformat(self.event["start_at"])

    @property
    def end_at(self) -> datetime:
        return datetime.fromisoformat(self.event["end_at"])


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _asset_path(src: str, root: Path, prefix: str, label: str) -> Path:
    if not src.startswith(prefix):
        raise RuntimeError(f"{label} 必须位于 {prefix}。")
    path = (ROOT / src.lstrip("/")).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise RuntimeError(f"{label} 路径越界。") from exc
    if not path.is_file():
        raise RuntimeError(f"{label} 文件不存在：{src}")
    return path


def public_content_images(item: dict[str, Any]) -> list[dict[str, str]]:
    """Return only browser-safe image metadata from a validated content item."""
    images = item.get("images") or []
    return [
        {
            "src": str(image["src"]),
            "alt": str(image.get("alt") or ""),
            "caption": str(image.get("caption") or ""),
            "fit": str(image.get("fit") or "contain"),
        }
        for image in images
    ]


def _validate_image(image: dict[str, Any], label: str, *, question: bool = True) -> None:
    if not isinstance(image, dict):
        raise RuntimeError(f"{label} 配置必须是对象。")
    src = image.get("src")
    root = QUESTION_ASSET_ROOT if question else STATIC_ASSET_ROOT
    prefix = QUESTION_ASSET_URL_PREFIX if question else STATIC_ASSET_URL_PREFIX
    if not isinstance(src, str):
        raise RuntimeError(f"{label} 缺少 src。")
    _asset_path(src, root, prefix, label)
    alt = image.get("alt", "")
    if not isinstance(alt, str):
        raise RuntimeError(f"{label} 的 alt 必须是文字。")
    caption = image.get("caption", "")
    if not isinstance(caption, str):
        raise RuntimeError(f"{label} 的 caption 必须是文字。")
    fit = image.get("fit", "contain")
    if fit not in QUESTION_IMAGE_FITS:
        raise RuntimeError(f"{label} 的 fit 只能是 contain 或 cover。")


def _validate_content_images(item: dict[str, Any], label: str) -> None:
    images = item.get("images")
    if images is None:
        return
    if not isinstance(images, list) or not images:
        raise RuntimeError(f"{label} 的 images 必须是非空数组。")
    for index, image in enumerate(images, 1):
        _validate_image(image, f"{label} 的第 {index} 张题图")


def score_breakdown(source: Settings | dict[str, Any]) -> dict[str, int]:
    data = source.data if isinstance(source, Settings) else source
    checkpoints = data["checkpoints"]
    activities = data["activities"]
    story = data["story"]
    mandatory = sum(int(item["points"]) for item in checkpoints if item["kind"] == "mandatory")
    hidden = sum(int(item["points"]) for item in checkpoints if item["kind"] == "hidden")
    activity = sum(int(item["points_success"]) for item in activities)
    story_total = int(story["order_points"]) + int(story["easter_points"])
    return {
        "mandatory": mandatory,
        "hidden": hidden,
        "activities": activity,
        "story": story_total,
        "maximum": mandatory + hidden + activity + story_total,
    }


def event_counts(source: Settings | dict[str, Any]) -> dict[str, int]:
    data = source.data if isinstance(source, Settings) else source
    return {
        "mandatory": sum(item["kind"] == "mandatory" for item in data["checkpoints"]),
        "hidden": sum(item["kind"] == "hidden" for item in data["checkpoints"]),
        "checkpoints": len(data["checkpoints"]),
        "games": sum(item["kind"] == "game" for item in data["activities"]),
        "npcs": sum(item["kind"] == "npc" for item in data["activities"]),
        "activities": len(data["activities"]),
    }


def maximum_score(source: Settings | dict[str, Any]) -> int:
    return score_breakdown(source)["maximum"]


def _default_design(data: dict[str, Any]) -> dict[str, Any]:
    event = data["event"]
    title = str(event["title"])
    title_lines = [part.strip() for part in re.split(r"[·｜|]", title) if part.strip()]
    if not title_lines:
        title_lines = [title]
    default = {
        "brand": {
            "short_title": title_lines[0],
            "mark": title_lines[0][:1] or "迹",
            "footer": event.get("subtitle", title),
        },
        "hero": {
            "eyebrow": event.get("subtitle", "定向越野"),
            "title_lines": title_lines[:2],
            "description": "循着线索完成点位挑战，与队友一起抵达终点。",
            "decorative_text": "\n".join(title_lines[:2]),
        },
        "assets": {
            "favicon": "/static/assets/template/compass-mark.svg",
            "mascot": "/static/assets/template/compass-mark.svg",
            "footer_mascot": "/static/assets/template/route-stamp.svg",
        },
        "theme": {
            "background": "#eef4f1",
            "background_alt": "#e3eeea",
            "card": "#ffffff",
            "text": "#163029",
            "text_soft": "#4f665f",
            "text_faint": "#90a59e",
            "primary": "#138a7d",
            "primary_dark": "#0e6f64",
            "primary_deep": "#0b524a",
            "primary_soft": "#d8ece8",
            "accent": "#c79a52",
            "accent_dark": "#a87f3c",
            "accent_soft": "#ecd9ad",
            "danger": "#c25b43",
            "line": "#dce8e3",
        },
    }
    # Preserve the original event's art direction when an older private config
    # has no explicit design block. New event profiles use their own design.
    if event.get("id") == "yanyuan-2026" and "design" not in data:
        default = _deep_merge(
            default,
            {
                "brand": {
                    "short_title": "燕园逐迹",
                    "mark": "社",
                    "footer": "社会学系 丨 迎新定向",
                },
                "hero": {
                    "title_lines": ["燕园逐迹", "社启新章"],
                    "description": "触摸九处燕园印记，遇见神秘游戏和神秘来客，解锁一场智力与体力的较量。",
                    "decorative_text": "燕园\n逐\n迹",
                },
                "assets": {
                    "favicon": "/static/assets/mascot-sheep.png",
                    "mascot": "/static/assets/mascot-sheep.png",
                    "footer_mascot": "/static/assets/mascot-qunyang-transparent.webp",
                    "checkpoint_map": {
                        "src": "/static/assets/questions/mandatory-checkpoints-map.png",
                        "alt": "必过点位地图",
                        "caption": "必过点位地图 · 点击查看大图",
                        "fit": "contain",
                    },
                },
            },
        )
    return _deep_merge(default, data.get("design") or {})


def _default_ui(data: dict[str, Any]) -> dict[str, Any]:
    event = data["event"]
    counts = event_counts(data)
    score = score_breakdown(data)
    cooldown = int(event.get("wrong_answer_cooldown_seconds", 15))
    mandatory_values = sorted(
        {int(item["points"]) for item in data["checkpoints"] if item["kind"] == "mandatory"}
    )
    hidden_values = sorted(
        {int(item["points"]) for item in data["checkpoints"] if item["kind"] == "hidden"}
    )

    def per_checkpoint(values: list[int]) -> str:
        if len(values) == 1:
            return f"每处 {values[0]} 分"
        return f"每处 {values[0]}–{values[-1]} 分"

    story = data["story"]
    rules = [
        {
            "eyebrow": "规则 · 01",
            "title": "游戏规则",
            "kind": "paragraphs",
            "content": [
                "全员到齐并听完规则后，由队长扫描起点二维码。系统按服务器时间开始计时，重新登录即可恢复队伍进度。",
                f"依照地图或手册前往 {counts['mandatory']} 个必过点，顺序不限。每个点位依次完成观察题、上传全队合照和照片审核；审核通过后才正式计分。",
                "合照应让点位和全体队员清晰可辨，且不得重复使用旧照片。被驳回后需按提示重新拍摄上传。",
                (
                    f"另有 {counts['hidden']} 个隐藏点可选做。已提交但尚未通过的隐藏点会阻塞停表，可在终点前等待、重传或主动放弃。"
                    if counts["hidden"]
                    else "本场活动没有选做隐藏点。"
                ),
                f"答错不扣分，但会触发全队 {cooldown} 秒冷却；冷却期间所有题目都不能再次提交。",
                (
                    f"现场另有 {counts['activities']} 个游戏或 NPC 项目。网页勾选只用于整理待办，成绩以纸质盖章或现场记录为准，由总控补录。"
                    if counts["activities"]
                    else "本场活动没有额外的线下盖章项目。"
                ),
                f"完成全部 {counts['mandatory']} 个必过点并处理完已提交的隐藏点后，返回终点扫描终点二维码停表。",
                "活动截止后不再接受新的答题和照片上传；未完赛队伍按截止时间停表并参与结算。",
            ],
        },
        {
            "eyebrow": "规则 · 02",
            "title": "计分规则",
            "lede": f"最终成绩由四部分组成，满分 {score['maximum']} 分",
            "kind": "scores",
            "content": [
                f"必过点：{per_checkpoint(mandatory_values)}，共 {score['mandatory']} 分；",
                f"隐藏点：{per_checkpoint(hidden_values)}，共 {score['hidden']} 分；" if counts["hidden"] else "隐藏点：本场未设置；",
                f"游戏与 NPC：按每项配置计分，最高共 {score['activities']} 分；" if counts["activities"] else "游戏与 NPC：本场未设置；",
                f"剧情排序与彩蛋：最高共 {score['story']} 分，其中排序 {story['order_points']} 分、彩蛋 {story['easter_points']} 分。",
            ],
        },
        {
            "eyebrow": "规则 · 03",
            "title": "结果评定",
            "kind": "paragraphs",
            "content": [
                "完赛队伍按总分从高到低排名，同分时用时短者优先；未完赛队伍排在完赛队伍之后，并按相同规则排序。分数与用时完全相同则并列。",
                "成绩会在总控完成照片和纸面记录核验后统一发布。",
            ],
        },
        {
            "eyebrow": "规则 · 04",
            "title": "安全与秩序",
            "kind": "notices",
            "content": [
                "全程步行，遵守场地规定和工作人员调度，不进入危险或封闭区域。",
                "队伍成员保持同行；发生伤病、走失或其他紧急情况时立即停止比赛并联系工作人员。",
                "爱护环境与公共设施，不攀折花木，不影响正常教学、办公或通行。",
                "名次很重要，但安全、协作与共同完成更重要。",
            ],
        },
    ]
    defaults = {
        "loading_text": "正在铺开活动地图…",
        "rules_read_seconds": 30,
        "welcome": {
            "title": "亲爱的玩家：",
            "paragraphs": [
                f"欢迎来到“{event['title']}”。",
                "开始前请确认队友已经到齐，并确认队长可以使用报名信息登录。比赛期间建议由队长统一提交，其他成员协助观察和提醒。",
            ],
            "signoff": ["事不宜迟，请出发吧，", "祝你们一路顺利。"],
            "enter_label": "进入队长登录",
        },
        "rules": {"pages": rules, "emergency_label": "紧急联系电话", "emergency_phone": ""},
        "sections": {
            "checkpoints": {
                "eyebrow": "顺序不限",
                "title": "点位任务",
                "lede": "答对观察题——上传全队合照——等待审核——前往下一个点位。审核通过后计入得分。",
            },
            "story": {
                "eyebrow": "沿途拾章",
                "title": "路线故事",
                "lede": "合照上传成功后，剧情卡会收入这里。",
            },
            "activities": {
                "eyebrow": "现场互动",
                "title": "游戏与神秘来客",
                "lede": "完成并确认纸质记录后在网页中打勾；勾选只整理待办，不直接计分。",
            },
            "finish": {"eyebrow": "抵达终点", "title": "本队已经完赛"},
        },
        "npc": {"eyebrow": "NPC 识别方式", "title_prefix": "寻找身穿", "title_suffix": "的人"},
        "credits": "",
    }
    return _deep_merge(defaults, data.get("ui") or {})


def public_design(settings: Settings) -> dict[str, Any]:
    return _default_design(settings.data)


def public_ui(settings: Settings) -> dict[str, Any]:
    return _default_ui(settings.data)


def _validate_design(data: dict[str, Any]) -> None:
    design = data.get("design")
    if design is None:
        return
    if not isinstance(design, dict):
        raise RuntimeError("design 必须是对象。")
    theme = design.get("theme") or {}
    if not isinstance(theme, dict):
        raise RuntimeError("design.theme 必须是对象。")
    unknown_theme = set(theme) - THEME_KEYS
    if unknown_theme:
        raise RuntimeError(f"design.theme 含未知字段：{', '.join(sorted(unknown_theme))}")
    for key, value in theme.items():
        if not isinstance(value, str) or not THEME_COLOR_RE.fullmatch(value):
            raise RuntimeError(f"design.theme.{key} 必须是六位十六进制颜色。")
    brand = design.get("brand") or {}
    hero = design.get("hero") or {}
    if not isinstance(brand, dict) or not isinstance(hero, dict):
        raise RuntimeError("design.brand 与 design.hero 必须是对象。")
    title_lines = hero.get("title_lines")
    if title_lines is not None and (
        not isinstance(title_lines, list)
        or not 1 <= len(title_lines) <= 3
        or not all(isinstance(item, str) and item.strip() for item in title_lines)
    ):
        raise RuntimeError("design.hero.title_lines 必须包含 1–3 行非空文字。")
    assets = design.get("assets") or {}
    if not isinstance(assets, dict):
        raise RuntimeError("design.assets 必须是对象。")
    for key in ("favicon", "mascot", "footer_mascot"):
        src = assets.get(key)
        if src is None or src == "":
            continue
        if not isinstance(src, str):
            raise RuntimeError(f"design.assets.{key} 必须是本地资源地址。")
        _asset_path(src, STATIC_ASSET_ROOT, STATIC_ASSET_URL_PREFIX, f"design.assets.{key}")
    checkpoint_map = assets.get("checkpoint_map")
    if checkpoint_map is not None:
        _validate_image(checkpoint_map, "design.assets.checkpoint_map")


def _validate_ui(data: dict[str, Any]) -> None:
    ui = data.get("ui")
    if ui is None:
        return
    if not isinstance(ui, dict):
        raise RuntimeError("ui 必须是对象。")
    read_seconds = ui.get("rules_read_seconds", 30)
    if not isinstance(read_seconds, int) or not 0 <= read_seconds <= 300:
        raise RuntimeError("ui.rules_read_seconds 必须是 0–300 的整数。")
    rules = ui.get("rules") or {}
    if not isinstance(rules, dict):
        raise RuntimeError("ui.rules 必须是对象。")
    pages = rules.get("pages")
    if pages is not None:
        if not isinstance(pages, list) or not pages:
            raise RuntimeError("ui.rules.pages 必须是非空数组。")
        for index, page in enumerate(pages, 1):
            if not isinstance(page, dict) or page.get("kind") not in {"paragraphs", "scores", "notices"}:
                raise RuntimeError(f"ui.rules.pages 第 {index} 页类型无效。")
            if not isinstance(page.get("content"), list) or not all(
                isinstance(item, str) for item in page["content"]
            ):
                raise RuntimeError(f"ui.rules.pages 第 {index} 页 content 必须是文字数组。")


def _validate(data: dict[str, Any]) -> None:
    required = {"event", "security", "staff_roles", "checkpoints", "activities", "story"}
    missing = required - data.keys()
    if missing:
        raise RuntimeError(f"活动配置缺少字段：{', '.join(sorted(missing))}")
    if not isinstance(data["checkpoints"], list) or not data["checkpoints"]:
        raise RuntimeError("至少需要配置一个点位。")
    if not isinstance(data["activities"], list):
        raise RuntimeError("activities 必须是数组；没有线下项目时填写空数组。")
    event = data["event"]
    if not isinstance(event, dict):
        raise RuntimeError("event 必须是对象。")
    if not isinstance(event.get("id"), str) or not EVENT_ID_RE.fullmatch(event["id"]):
        raise RuntimeError("event.id 必须是 2–64 位字母、数字、连字符或下划线，且以字母或数字开头。")
    for key in ("title", "subtitle"):
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise RuntimeError(f"event.{key} 必须是非空文字。")
    if event.get("gate_default", "setup") not in {"setup", "open", "locked"}:
        raise RuntimeError("event.gate_default 只能是 setup、open 或 locked。")
    numeric_limits = {
        "wrong_answer_cooldown_seconds": (0, 3600),
        "photo_review_target_seconds": (1, 86400),
        "photo_retention_days": (0, 3650),
    }
    for key, (minimum, maximum) in numeric_limits.items():
        value = event.get(key, minimum)
        if not isinstance(value, int) or not minimum <= value <= maximum:
            raise RuntimeError(f"event.{key} 必须是 {minimum}–{maximum} 的整数。")
    checkpoint_ids = [item.get("id") for item in data["checkpoints"]]
    activity_ids = [item.get("id") for item in data["activities"]]
    if len(checkpoint_ids) != len(set(checkpoint_ids)) or None in checkpoint_ids:
        raise RuntimeError("点位 ID 必须存在且不可重复。")
    if len(activity_ids) != len(set(activity_ids)) or None in activity_ids:
        raise RuntimeError("活动 ID 必须存在且不可重复。")
    for checkpoint in data["checkpoints"]:
        if checkpoint.get("kind") not in {"mandatory", "hidden"}:
            raise RuntimeError(f"点位 {checkpoint.get('id') or '未知'} 的 kind 只能是 mandatory 或 hidden。")
        if not isinstance(checkpoint.get("points"), int) or checkpoint["points"] <= 0:
            raise RuntimeError(f"点位 {checkpoint.get('id') or '未知'} 的 points 必须是正整数。")
        answer = checkpoint.get("answer") or {}
        if answer.get("mode", "aliases") not in {"aliases", "contains_all", "year_pair"}:
            raise RuntimeError(f"点位 {checkpoint.get('id') or '未知'} 的答案模式无效。")
        if not isinstance(answer.get("values"), list) or not answer["values"]:
            raise RuntimeError(f"点位 {checkpoint.get('id') or '未知'} 必须配置答案。")
        _validate_content_images(checkpoint, f"点位 {checkpoint.get('id') or '未知'}")
    for activity in data["activities"]:
        if activity.get("kind") not in {"game", "npc"}:
            raise RuntimeError(f"活动 {activity.get('id') or '未知'} 的 kind 只能是 game 或 npc。")
        for key in ("points_success", "points_fallback"):
            if not isinstance(activity.get(key), int) or activity[key] < 0:
                raise RuntimeError(f"活动 {activity.get('id') or '未知'} 的 {key} 必须是非负整数。")
        _validate_content_images(activity, f"活动 {activity.get('id') or '未知'}")
    mandatory = [item for item in data["checkpoints"] if item.get("kind") == "mandatory"]
    if len(mandatory) < 2:
        raise RuntimeError("剧情排序机制至少需要 2 个必过点。")
    if not all(isinstance(item.get("story"), str) and item["story"].strip() for item in mandatory):
        raise RuntimeError("每个必过点都必须配置非空 story。")
    story = data["story"]
    correct_order = story.get("correct_order")
    mandatory_ids = {item["id"] for item in mandatory}
    if (
        not isinstance(correct_order, list)
        or len(correct_order) != len(mandatory)
        or set(correct_order) != mandatory_ids
    ):
        raise RuntimeError("剧情正确顺序必须且只能覆盖全部必过点。")
    for key in ("order_points", "easter_points"):
        if not isinstance(story.get(key), int) or story[key] < 0:
            raise RuntimeError(f"story.{key} 必须是非负整数。")
    if not isinstance(story.get("easter_answer"), list) or not story["easter_answer"]:
        raise RuntimeError("story.easter_answer 必须是非空数组。")
    if not any(item.get("kind") == "reviewer" for item in data["staff_roles"]):
        raise RuntimeError("至少需要一个合照审核岗位码。")
    if any(item.get("kind") != "reviewer" for item in data["staff_roles"]):
        raise RuntimeError("工作人员线上岗位仅保留合照审核；游戏/NPC 使用线下记录。")
    role_codes = [item.get("code") for item in data["staff_roles"]]
    if None in role_codes or len(role_codes) != len(set(role_codes)):
        raise RuntimeError("岗位码必须存在且不可重复。")
    if maximum_score(data) <= 0:
        raise RuntimeError("活动满分必须大于 0。")
    try:
        start_at = datetime.fromisoformat(data["event"]["start_at"])
        end_at = datetime.fromisoformat(data["event"]["end_at"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("活动起止时间必须使用带时区的 ISO 8601 格式。") from exc
    if start_at.tzinfo is None or end_at.tzinfo is None or end_at <= start_at:
        raise RuntimeError("活动起止时间必须带时区，且结束时间晚于开始时间。")
    _validate_design(data)
    _validate_ui(data)
    if data["event"].get("testing_mode"):
        testing = data.get("testing") or {}
        access_code = str(testing.get("access_code") or "")
        team_codes = testing.get("team_codes")
        if len(access_code) < 8:
            raise RuntimeError("演练模式必须配置至少 8 位的测试通道码。")
        if not isinstance(team_codes, list) or not team_codes or not all(
            isinstance(code, str) and code.strip() for code in team_codes
        ):
            raise RuntimeError("演练模式必须配置测试队伍编号列表。")


def validate_config_data(data: dict[str, Any]) -> dict[str, Any]:
    _validate(data)
    return {
        "event_id": data["event"]["id"],
        "title": data["event"]["title"],
        "counts": event_counts(data),
        "score": score_breakdown(data),
    }


def load_settings(overrides: dict[str, Any] | None = None) -> Settings:
    overrides = overrides or {}
    config_path = Path(
        overrides.get("CONFIG_PATH")
        or os.environ.get("ORIENTATION_CONFIG")
        or ROOT / "config" / "event.local.json"
    ).expanduser().resolve()
    if not config_path.exists():
        raise RuntimeError(
            f"未找到私有活动配置 {config_path}。请复制 config/event.example.json 并填写真实值。"
        )
    data = json.loads(config_path.read_text(encoding="utf-8"))
    _validate(data)
    db_path = Path(
        overrides.get("DB_PATH")
        or os.environ.get("ORIENTATION_DB")
        or ROOT / "data" / f"{data['event']['id']}.sqlite3"
    ).expanduser().resolve()
    upload_dir = Path(
        overrides.get("UPLOAD_DIR")
        or os.environ.get("ORIENTATION_UPLOAD_DIR")
        or ROOT / "data" / "uploads"
    ).expanduser().resolve()
    session_secret = str(
        overrides.get("SESSION_SECRET")
        or os.environ.get("ORIENTATION_SESSION_SECRET")
        or data["security"].get("qr_secret", "development-only")
    )
    db_path.parent.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)
    upload_dir.chmod(0o700)
    return Settings(ROOT, config_path, db_path, upload_dir, session_secret, data)


def public_event(settings: Settings) -> dict[str, Any]:
    event = settings.event
    return {
        "id": event["id"],
        "title": event["title"],
        "subtitle": event["subtitle"],
        "location": event.get("location", ""),
        "start_at": event["start_at"],
        "end_at": event["end_at"],
        "timezone": event.get("timezone", "Asia/Shanghai"),
        "wrong_answer_cooldown_seconds": event.get("wrong_answer_cooldown_seconds", 15),
        "photo_review_target_seconds": event.get("photo_review_target_seconds", 120),
        "photo_retention_days": event.get("photo_retention_days", 7),
        "npc_identity": settings.data.get("npc_identity", {}),
        "counts": event_counts(settings),
        "score": score_breakdown(settings),
        "max_score": maximum_score(settings),
        "design": public_design(settings),
        "ui": public_ui(settings),
    }
