from __future__ import annotations

import argparse
import csv
import json
import os
import re
import secrets
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from orientation.config import ROOT, load_settings, validate_config_data
from orientation.db import audit, init_db, transaction
from orientation.privacy import RetentionWindowOpen, cleanup_photos
from orientation.security import normalize_digits, sign_value


TEAM_CODE_RE = re.compile(r"^[A-Z0-9_-]{1,16}$")
BACKUP_DIR_RE = re.compile(r"^\d{8}-\d{6}$")


def parse_roster(path: Path) -> list[tuple[str, str, str, str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"team_code", "team_name", "captain_student_id", "members"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise SystemExit("CSV 缺少 team_code、team_name、captain_student_id 或 members 列。")
        result = []
        seen_codes: set[str] = set()
        seen_students: set[str] = set()
        for line, item in enumerate(reader, 2):
            members = [part.strip() for part in str(item.get("members") or "").split("|") if part.strip()]
            row = (
                str(item.get("team_code") or "").strip().upper(),
                str(item.get("team_name") or "").strip(),
                normalize_digits(item.get("captain_student_id")),
                "",
                json.dumps(members, ensure_ascii=False),
            )
            if not all(row[:3]) or not members:
                raise SystemExit(f"CSV 第 {line} 行存在空字段。")
            if not TEAM_CODE_RE.fullmatch(row[0]):
                raise SystemExit(f"CSV 第 {line} 行队伍码只能包含大写字母、数字、横线或下划线。")
            if len(row[1]) > 40 or any(len(member) > 32 for member in members):
                raise SystemExit(f"CSV 第 {line} 行队名或成员姓名过长。")
            if row[0] in seen_codes or row[2] in seen_students:
                raise SystemExit(f"CSV 第 {line} 行存在重复队伍码或队长学号。")
            if not 1 <= len(members) <= 8:
                raise SystemExit(f"CSV 第 {line} 行成员数量异常。")
            seen_codes.add(row[0])
            seen_students.add(row[2])
            result.append(row)
        return result


def import_roster(path: Path) -> None:
    settings = load_settings()
    init_db(settings)
    rows = parse_roster(path)
    with transaction(settings, immediate=True) as con:
        started = con.execute("SELECT COUNT(*) AS count FROM team_runs WHERE started_at IS NOT NULL").fetchone()["count"]
        if started:
            raise SystemExit("已有队伍开始比赛，不能导入报名表。")
        now = time.time()
        con.execute("DELETE FROM sessions WHERE actor_type = 'team'")
        con.execute("DELETE FROM teams")
        for row in rows:
            con.execute(
                """
                INSERT INTO teams(team_code, name, captain_student_id, captain_phone, members_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (*row, now, now),
            )
        audit(con, "system", "manage.py", "teams_import", "event", settings.event["id"], {"count": len(rows), "source": str(path)})
    print(f"已导入 {len(rows)} 支队伍。")


def prune_backup_snapshots(backups_root: Path, keep_count: int) -> list[Path]:
    """Remove only old snapshots created by this command, keeping the newest N."""
    if keep_count < 1:
        raise ValueError("BACKUP_KEEP_COUNT 必须至少为 1。")
    root = backups_root.resolve()
    snapshots = sorted(
        (
            item
            for item in backups_root.iterdir()
            if item.is_dir()
            and not item.is_symlink()
            and BACKUP_DIR_RE.fullmatch(item.name)
        ),
        key=lambda item: item.name,
        reverse=True,
    )
    removed: list[Path] = []
    for item in snapshots[keep_count:]:
        resolved = item.resolve()
        resolved.relative_to(root)
        shutil.rmtree(resolved)
        removed.append(resolved)
    return removed


def backup() -> None:
    settings = load_settings()
    init_db(settings)
    try:
        keep_count = int(os.environ.get("BACKUP_KEEP_COUNT", "8"))
    except ValueError as error:
        raise SystemExit("BACKUP_KEEP_COUNT 必须是整数。") from error
    if keep_count < 1:
        raise SystemExit("BACKUP_KEEP_COUNT 必须至少为 1。")
    backups_root = settings.root / "data" / "backups"
    target_dir = backups_root / datetime.now().strftime("%Y%m%d-%H%M%S")
    target_dir.mkdir(parents=True, exist_ok=False, mode=0o700)
    target_dir.chmod(0o700)
    target_db = target_dir / settings.db_path.name
    source = sqlite3.connect(str(settings.db_path))
    destination = sqlite3.connect(str(target_db))
    try:
        source.backup(destination)
    finally:
        source.close()
        destination.close()
    target_db.chmod(0o600)
    if settings.upload_dir.exists():
        shutil.copytree(settings.upload_dir, target_dir / "uploads", dirs_exist_ok=True)
        for item in (target_dir / "uploads").rglob("*"):
            item.chmod(0o700 if item.is_dir() else 0o600)
    config_copy = target_dir / "event.local.json"
    shutil.copy2(settings.config_path, config_copy)
    config_copy.chmod(0o600)
    removed = prune_backup_snapshots(backups_root, keep_count)
    print(target_dir)
    if removed:
        print(f"已清理 {len(removed)} 份旧备份，仅保留最近 {keep_count} 份。")


def print_qr_urls(base_url: str) -> None:
    settings = load_settings()
    base = base_url.rstrip("/")
    for kind in ("start", "finish"):
        token = sign_value(settings, kind, settings.event["id"])
        print(f"{kind}: {base}/scan/{kind}?token={token}")


def scheduled_photo_cleanup(force: bool = False) -> None:
    settings = load_settings()
    init_db(settings)
    try:
        with transaction(settings, immediate=True) as con:
            result = cleanup_photos(
                con,
                settings,
                actor_type="system",
                actor_id="manage.py",
                force=force,
            )
    except RetentionWindowOpen as error:
        print(error)
        return
    print(f"已删除 {result['deleted']} 张，保留 {result['kept']} 张。")


def new_event_config(target: Path) -> None:
    target = target.expanduser().resolve()
    if target.exists():
        raise SystemExit(f"目标已存在，不会覆盖：{target}")
    template = json.loads((ROOT / "config" / "event.example.json").read_text(encoding="utf-8"))
    template["security"]["qr_secret"] = secrets.token_urlsafe(36)
    template["security"]["admin_password"] = secrets.token_urlsafe(20)
    template["testing"]["access_code"] = secrets.token_urlsafe(12)
    for role in template["staff_roles"]:
        role["code"] = secrets.token_urlsafe(12)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    target.chmod(0o600)
    print(target)
    print("已生成随机密钥。接下来请修改活动、视觉、点位、答案与 NPC 配置。")


def validate_config(path: Path) -> None:
    path = path.expanduser().resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        summary = validate_config_data(data)
    except (OSError, json.JSONDecodeError, RuntimeError) as error:
        raise SystemExit(f"配置校验失败：{error}") from error
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="定向越野网页模板管理工具")
    sub = parser.add_subparsers(dest="command", required=True)
    new_event = sub.add_parser("new-event", help="从模板生成一份带随机密钥的私有活动配置")
    new_event.add_argument("output", type=Path)
    validate = sub.add_parser("validate-config", help="校验活动机制、分值、资源和视觉配置")
    validate.add_argument("config", type=Path)
    sub.add_parser("init-db")
    roster = sub.add_parser("import-roster")
    roster.add_argument("csv", type=Path)
    sub.add_parser("backup")
    qr = sub.add_parser("print-qr-urls")
    qr.add_argument("base_url")
    cleanup = sub.add_parser("cleanup-photos")
    cleanup.add_argument("--force", action="store_true", help="忽略配置的追认窗口，仅用于演练库")
    args = parser.parse_args()
    if args.command == "new-event":
        new_event_config(args.output)
    elif args.command == "validate-config":
        validate_config(args.config)
    elif args.command == "init-db":
        settings = load_settings()
        init_db(settings)
        print(settings.db_path)
    elif args.command == "import-roster":
        import_roster(args.csv.resolve())
    elif args.command == "backup":
        backup()
    elif args.command == "print-qr-urls":
        print_qr_urls(args.base_url)
    elif args.command == "cleanup-photos":
        scheduled_photo_cleanup(args.force)


if __name__ == "__main__":
    main()
