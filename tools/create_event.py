#!/usr/bin/env python3
"""Create a safe, independent activity project from one packaged template."""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = {
    "team": PACKAGE_ROOT / "templates" / "team-route",
    "story": PACKAGE_ROOT / "templates" / "story-quest",
}
EVENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,48}$")


def default_event_id() -> str:
    return datetime.now().strftime("event-%Y%m%d-%H%M")


def safe_folder_name(name: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "-", name).strip(" .-")
    return cleaned[:64] or "我的定向活动"


def ignored(_directory: str, names: list[str]) -> set[str]:
    blocked = {".DS_Store", ".venv", "__pycache__", ".pytest_cache", "data", "outputs"}
    return {name for name in names if name in blocked or name.endswith((".pyc", ".log", ".pid"))}


def write_private(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


def create_team_config(target: Path, name: str, event_id: str) -> str:
    path = target / "config" / "event.local.json"
    data = json.loads((target / "config" / "event.example.json").read_text(encoding="utf-8"))
    data["event"]["id"] = event_id
    data["event"]["title"] = name
    data["event"]["subtitle"] = "校园定向越野"
    data["design"]["brand"]["short_title"] = name[:12]
    data["design"]["hero"]["title_lines"] = [name]
    data["security"]["qr_secret"] = secrets.token_urlsafe(36)
    data["security"]["admin_password"] = secrets.token_urlsafe(20)
    data["testing"]["access_code"] = secrets.token_urlsafe(12)
    for role in data.get("staff_roles", []):
        role["code"] = secrets.token_urlsafe(12)
    write_private(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    session_secret = secrets.token_urlsafe(40)
    env = (
        "ORIENTATION_CONFIG=config/event.local.json\n"
        f"ORIENTATION_DB=data/{event_id}.sqlite3\n"
        f"ORIENTATION_UPLOAD_DIR=data/{event_id}-uploads\n"
        f"ORIENTATION_SESSION_SECRET={session_secret}\n"
        f"ADMIN_PASSWORD={data['security']['admin_password']}\n"
        "COOKIE_SECURE=0\nTRUST_PROXY=0\nPORT=8016\n"
    )
    write_private(target / ".env.local", env)
    return "config/event.local.json"


def create_story_config(target: Path, name: str, event_id: str) -> str:
    path = target / "config" / "event.local.json"
    data = json.loads((target / "config" / "event.example.json").read_text(encoding="utf-8"))
    data["project"]["id"] = event_id
    data["project"]["name"] = name
    data["project"]["short_name"] = name[:12]
    write_private(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    admin_password = secrets.token_urlsafe(20)
    env = (
        "ORIENTATION_CONFIG=config/event.local.json\n"
        f"ORIENTATION_DB=data/{event_id}.sqlite3\n"
        f"ADMIN_PASSWORD={admin_password}\n"
        "HOST=0.0.0.0\nPORT=8027\n"
    )
    write_private(target / ".env.local", env)
    return "config/event.local.json"


def create_project(mode: str, name: str, event_id: str, output: Path) -> None:
    source = TEMPLATES[mode]
    if output.exists():
        raise SystemExit(f"拒绝覆盖已有目录：{output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, output, ignore=ignored)
    if mode == "team":
        config = create_team_config(output, name, event_id)
    else:
        config = create_story_config(output, name, event_id)
    launcher = output / "启动本地预览.command"
    if launcher.exists():
        launcher.chmod(0o755)
    print(f"已创建：{output}")
    print(f"活动配置：{output / config}")
    print(f"私密环境：{output / '.env.local'}")
    print("下一步：先替换示例题目与答案，再双击“启动本地预览.command”。")


def main() -> None:
    parser = argparse.ArgumentParser(description="从模板包创建独立定向越野网页")
    parser.add_argument("--mode", choices=sorted(TEMPLATES), required=True, help="team=团队竞赛版，story=个人剧情版")
    parser.add_argument("--name", default="我的定向活动", help="活动名称")
    parser.add_argument("--id", dest="event_id", default=default_event_id(), help="小写字母、数字和连字符组成的活动 ID")
    parser.add_argument("--output", type=Path, help="输出目录；默认在桌面创建")
    args = parser.parse_args()
    if not EVENT_ID_RE.fullmatch(args.event_id):
        raise SystemExit("活动 ID 需为 3—49 位小写字母、数字或连字符，并以字母或数字开头。")
    output = args.output.expanduser().resolve() if args.output else Path.home() / "Desktop" / f"{safe_folder_name(args.name)}-网页"
    create_project(args.mode, args.name.strip() or "我的定向活动", args.event_id, output)


if __name__ == "__main__":
    main()

