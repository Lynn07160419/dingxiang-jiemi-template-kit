#!/usr/bin/env python3
"""Small management CLI for the story-quest template."""

from __future__ import annotations

import argparse
import json
import secrets
import shutil
from pathlib import Path

import engine
from event_config import apply_event_config, load_event_config, validate_event_config


ROOT = Path(__file__).resolve().parent


def load_selected():
    data, path = load_event_config(ROOT)
    apply_event_config(engine, data, path)
    return data, path


def summary(data: dict, path: Path) -> str:
    main = sum(item["kind"] == "main" for item in data["questions"])
    bonus = sum(item["kind"] == "bonus" for item in data["questions"])
    prizes = data.get("rewards", {}).get("lottery_prizes", [])
    return (
        f"配置有效：{path}\n"
        f"活动：{data['project']['name']} ({data['project']['id']})\n"
        f"结构：{main} 道主线 / {bonus} 道旁枝 / 1 道终章\n"
        f"奖池：{sum(item['stock'] for item in prizes)} 份抽奖礼"
    )


def new_event(target: Path) -> None:
    if target.exists():
        raise SystemExit(f"拒绝覆盖已有文件：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "config" / "event.example.json", target)
    print(f"已创建：{target}")
    print(f"建议后台密码：{secrets.token_urlsafe(18)}")
    print("编辑配置后运行：python3 manage.py validate")


def main():
    parser = argparse.ArgumentParser(description="个人剧情闯关模板管理工具")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="校验当前活动配置")
    sub.add_parser("summary", help="显示活动结构摘要")
    sub.add_parser("init-db", help="初始化当前活动数据库")
    new_parser = sub.add_parser("new-event", help="复制一份新的私有活动配置")
    new_parser.add_argument("target", nargs="?", default="config/event.local.json")
    args = parser.parse_args()

    if args.command == "new-event":
        new_event((ROOT / args.target).resolve())
        return
    data, path = load_selected()
    if args.command in {"validate", "summary"}:
        print(summary(data, path))
    elif args.command == "init-db":
        engine.init_db()
        print(f"数据库已初始化：{engine.DB_PATH}")


if __name__ == "__main__":
    main()

