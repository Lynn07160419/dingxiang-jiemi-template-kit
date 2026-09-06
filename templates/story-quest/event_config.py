"""Configuration loader for the reusable individual story-quest engine."""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path


HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def config_path(root: Path) -> Path:
    explicit = os.environ.get("ORIENTATION_CONFIG", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    local = root / "config" / "event.local.json"
    return local if local.exists() else root / "config" / "event.example.json"


def load_event_config(root: Path) -> tuple[dict, Path]:
    path = config_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"活动配置不存在：{path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"活动配置不是有效 JSON：{path}:{exc.lineno}") from exc
    validate_event_config(data, root)
    return data, path


def _nonempty_text(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} 必须是非空文字。")
    return value.strip()


def validate_event_config(data: dict, root: Path) -> None:
    if not isinstance(data, dict):
        raise ValueError("活动配置顶层必须是对象。")
    project = data.get("project")
    if not isinstance(project, dict):
        raise ValueError("缺少 project 对象。")
    project_id = _nonempty_text(project.get("id"), "project.id")
    if not PROJECT_ID.fullmatch(project_id):
        raise ValueError("project.id 只能使用小写字母、数字和连字符。")
    _nonempty_text(project.get("name"), "project.name")

    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions 必须是非空数组。")
    ids: list[str] = []
    kinds: list[str] = []
    for index, item in enumerate(questions):
        label = f"questions[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{label} 必须是对象。")
        qid = _nonempty_text(item.get("id"), f"{label}.id")
        kind = item.get("kind")
        if kind not in {"main", "bonus", "final"}:
            raise ValueError(f"{label}.kind 必须是 main、bonus 或 final。")
        for field in ("title", "location", "prompt", "answer_format"):
            _nonempty_text(item.get(field), f"{label}.{field}")
        aliases = item.get("aliases")
        if not isinstance(aliases, list) or not aliases or not all(isinstance(v, str) and v.strip() for v in aliases):
            raise ValueError(f"{label}.aliases 必须是非空文字数组。")
        hints = item.get("hints", [])
        if not isinstance(hints, list) or not all(isinstance(v, str) for v in hints):
            raise ValueError(f"{label}.hints 必须是文字数组。")
        image = item.get("image")
        if image:
            src = _nonempty_text(image.get("src"), f"{label}.image.src")
            if not src.startswith("/static/assets/") or ".." in src:
                raise ValueError(f"{label}.image.src 必须位于 /static/assets/。")
            asset = root / "static" / src.removeprefix("/static/")
            if not asset.is_file():
                raise ValueError(f"{label}.image.src 文件不存在：{asset}")
        ids.append(qid)
        kinds.append(kind)

    if len(ids) != len(set(ids)):
        raise ValueError("题目 id 不得重复。")
    main_ids = [qid for qid, kind in zip(ids, kinds) if kind == "main"]
    final_ids = [qid for qid, kind in zip(ids, kinds) if kind == "final"]
    if len(main_ids) < 2:
        raise ValueError("至少需要两道主线题。")
    if final_ids != ["Final"]:
        raise ValueError("当前引擎要求恰好一题终章，id 必须为 Final。")

    waves = data.get("main_waves")
    if not isinstance(waves, list) or not waves or not all(isinstance(w, list) and w for w in waves):
        raise ValueError("main_waves 必须是非空的二维数组。")
    flattened = [qid for wave in waves for qid in wave]
    if len(flattened) != len(set(flattened)) or set(flattened) != set(main_ids):
        raise ValueError("main_waves 必须且只能覆盖全部主线题一次。")

    rewards = data.get("rewards", {})
    if not isinstance(rewards, dict):
        raise ValueError("rewards 必须是对象。")
    for key in ("base_stock",):
        if not isinstance(rewards.get(key, 0), int) or rewards.get(key, 0) < 0:
            raise ValueError(f"rewards.{key} 必须是非负整数。")
    prizes = rewards.get("lottery_prizes", [])
    if not isinstance(prizes, list):
        raise ValueError("rewards.lottery_prizes 必须是数组。")
    seen_tiers: set[str] = set()
    seen_labels: set[str] = set()
    for index, prize in enumerate(prizes):
        if not isinstance(prize, dict):
            raise ValueError(f"rewards.lottery_prizes[{index}] 必须是对象。")
        tier = _nonempty_text(prize.get("tier"), f"lottery_prizes[{index}].tier")
        label = _nonempty_text(prize.get("label"), f"lottery_prizes[{index}].label")
        if tier in seen_tiers or label in seen_labels:
            raise ValueError("抽奖奖项的 tier 与 label 均不得重复。")
        if not isinstance(prize.get("stock"), int) or prize["stock"] < 0:
            raise ValueError(f"lottery_prizes[{index}].stock 必须是非负整数。")
        seen_tiers.add(tier)
        seen_labels.add(label)

    theme = data.get("design", {}).get("theme", {})
    if not isinstance(theme, dict):
        raise ValueError("design.theme 必须是对象。")
    for key, value in theme.items():
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            raise ValueError(f"design.theme.{key} 必须是六位十六进制颜色。")
    assets = data.get("design", {}).get("assets", {})
    if not isinstance(assets, dict):
        raise ValueError("design.assets 必须是对象。")
    for key, src in assets.items():
        if not isinstance(src, str) or not re.fullmatch(r"/static/assets/[^\s\"'<>]+", src) or ".." in src:
            raise ValueError(f"design.assets.{key} 必须是 /static/assets/ 下的安全路径。")
        asset = root / "static" / src.removeprefix("/static/")
        if not asset.is_file():
            raise ValueError(f"design.assets.{key} 文件不存在：{asset}")

    for index, image in enumerate(data.get("score_images", [])):
        src = _nonempty_text(image.get("src"), f"score_images[{index}].src")
        if not src.startswith("/static/assets/") or ".." in src:
            raise ValueError(f"score_images[{index}].src 必须位于 /static/assets/。")
        asset = root / "static" / src.removeprefix("/static/")
        if not asset.is_file():
            raise ValueError(f"score_images[{index}].src 文件不存在：{asset}")


def apply_event_config(engine, data: dict, path: Path) -> None:
    project = dict(data["project"])
    ui = dict(data.get("ui", {}))
    design = dict(data.get("design", {}))
    rewards = dict(data.get("rewards", {}))
    questions = [dict(item) for item in data["questions"]]

    engine.EVENT_CONFIG = data
    engine.EVENT_CONFIG_PATH = path
    engine.PROJECT_ID = project["id"]
    engine.COOLDOWN_SECONDS = int(project.get("cooldown_seconds", 15))
    engine.MAIN_WAVES = [list(wave) for wave in data["main_waves"]]
    engine.BASE_REWARD_LABEL = rewards.get("base_label", "完成礼")
    engine.BASE_REWARD_STOCK = int(rewards.get("base_stock", 0))
    engine.LOTTERY_PRIZES = [dict(prize) for prize in rewards.get("lottery_prizes", [])]
    engine.QUESTIONS = questions
    engine.QUESTION_BY_ID = {item["id"]: item for item in questions}
    engine.MAIN_IDS = [item["id"] for item in questions if item["kind"] == "main"]
    engine.BONUS_IDS = [item["id"] for item in questions if item["kind"] == "bonus"]
    engine.RESCUE_HINTS = dict(data.get("rescue_hints", {}))
    engine.BONUS_META = dict(data.get("bonus_meta", {}))
    engine.SCORE_IMAGES = [dict(image) for image in data.get("score_images", [])]
    engine.COOLDOWN_POLICY = ui.get(
        "cooldown_policy",
        "任一题答错后，全部题目暂停 {seconds} 秒。",
    ).format(seconds=engine.COOLDOWN_SECONDS)

    project.update(
        {
            "cooldown_seconds": engine.COOLDOWN_SECONDS,
            "main_count": len(engine.MAIN_IDS),
            "bonus_count": len(engine.BONUS_IDS),
            "final_id": "Final",
            "ui": ui,
            "design": design,
            "identity": dict(data.get("identity", {})),
            "rewards": {
                **rewards,
                "base_label": engine.BASE_REWARD_LABEL,
                "base_stock": engine.BASE_REWARD_STOCK,
                "lottery_prizes": engine.LOTTERY_PRIZES,
            },
        }
    )
    engine.PROJECT = project

    if not os.environ.get("ORIENTATION_DB"):
        engine.DB_PATH = engine.ROOT / "data" / f"{engine.PROJECT_ID}.sqlite3"

    identity = data.get("identity", {})
    primary_pattern = re.compile(identity.get("primary_pattern", r"\d{10}"))
    secondary_pattern = re.compile(identity.get("secondary_pattern", r"\d{11}"))
    primary_error = identity.get("primary_error", "请输入有效的报名编号。")
    secondary_error = identity.get("secondary_error", "请输入有效的联系电话。")

    def normalize_primary(value):
        normalized = unicodedata.normalize("NFKC", value or "")
        return re.sub(r"\s+", "", normalized).upper()

    def normalize_secondary(value):
        normalized = unicodedata.normalize("NFKC", value or "")
        return re.sub(r"\D+", "", normalized)

    def validate_primary(value):
        if not primary_pattern.fullmatch(value or ""):
            raise ValueError(primary_error)

    def validate_secondary(value):
        if not secondary_pattern.fullmatch(value or ""):
            raise ValueError(secondary_error)

    engine.normalize_student_id = normalize_primary
    engine.normalize_phone = normalize_secondary
    engine.validate_student_id = validate_primary
    engine.validate_phone = validate_secondary
