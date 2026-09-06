#!/usr/bin/env python3
"""Generate printable start/finish cards from the active event profile."""

from __future__ import annotations

import argparse
import ipaddress
import sys
from pathlib import Path
from urllib.parse import urlparse

import qrcode
from PIL import Image, ImageDraw, ImageFont
from qrcode.constants import ERROR_CORRECT_Q

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from orientation.config import load_settings, public_design
from orientation.security import sign_value


CANVAS = (1800, 2400)
FONT_CANDIDATES = (
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/System/Library/Fonts/PingFang.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("C:/Windows/Fonts/msyh.ttc"),
)


def find_font(explicit: Path | None) -> Path:
    if explicit:
        path = explicit.expanduser().resolve()
        if path.is_file():
            return path
        raise SystemExit(f"字体文件不存在：{path}")
    for path in FONT_CANDIDATES:
        if path.is_file():
            return path
    raise SystemExit("没有找到可用中文字体；请通过 --font 指定 TTF/TTC 文件。")


def rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[index:index + 2], 16) for index in (1, 3, 5))


def centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    typeface: ImageFont.FreeTypeFont,
    fill: str,
) -> None:
    left, top, right, _bottom = draw.textbbox((0, 0), text, font=typeface)
    draw.text(((CANVAS[0] - (right - left)) / 2, y - top), text, font=typeface, fill=fill)


def qr_image(url: str, foreground: str) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_Q,
        box_size=24,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color=foreground, back_color="#FFFFFF").convert("RGB")


def render_card(
    *,
    kind: str,
    url: str,
    output: Path,
    base_url: str,
    badge: str,
    event_title: str,
    testing: bool,
    theme: dict[str, str],
    font_path: Path,
) -> None:
    is_start = kind == "start"
    prefix = "测试" if testing else ""
    title = f"{prefix}{'起点码' if is_start else '终点码'}"
    action = "扫描后记录服务器起跑时间" if is_start else "扫描后检查条件并停止计时"
    guidance = (
        "登录并完成规则阅读后，扫描此码开始游戏"
        if is_start
        else "满足全部完赛条件后，扫描此码完成比赛"
    )
    primary = theme["primary"]
    deep = theme["primary_deep"]
    accent = theme["accent"]
    ink = theme["text"]
    soft = theme["text_soft"]
    paper = theme["background"]
    primary_soft = theme["primary_soft"]
    line = theme["line"]

    def font(size: int) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(str(font_path), size=size)

    card = Image.new("RGB", CANVAS, rgb(paper))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((95, 85, 1705, 2315), radius=58, fill="#FFFFFF", outline=line, width=5)
    draw.rounded_rectangle((95, 85, 125, 2315), radius=15, fill=primary if is_start else accent)

    centered(draw, event_title, 180, font(54), primary)
    centered(draw, title, 300, font(118), deep)
    centered(draw, action, 465, font(48), soft)

    qr = qr_image(url, deep)
    card.paste(qr, ((CANVAS[0] - qr.width) // 2, 610))

    centered(draw, guidance, 1940, font(45), ink)
    draw.rounded_rectangle((390, 2055, 1410, 2155), radius=50, fill=primary_soft)
    centered(draw, badge, 2074, font(42), deep)
    centered(draw, base_url, 2215, font(34), soft)

    output.parent.mkdir(parents=True, exist_ok=True)
    card.save(output, "PNG", optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="按活动视觉配置生成可打印的起点与终点二维码卡片")
    parser.add_argument("base_url", help="玩家手机可访问的完整 http(s) 地址")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--font", type=Path, help="中文 TTF/TTC 字体文件")
    parser.add_argument("--testing", action="store_true", help="在卡片上标注为测试二维码")
    parser.add_argument("--badge", help="卡片底部提示，例如“仅限活动现场使用”")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise SystemExit("base_url 必须是完整的 http(s) 地址。")
    try:
        local_target = ipaddress.ip_address(parsed.hostname or "").is_private
    except ValueError:
        local_target = (parsed.hostname or "") == "localhost"
    badge = args.badge or (
        "仅供同一网络下测试" if local_target else "请在活动现场扫码"
    )

    settings = load_settings()
    theme = public_design(settings)["theme"]
    font_path = find_font(args.font)
    for kind, filename in (("start", "起点码.png"), ("finish", "终点码.png")):
        token = sign_value(settings, kind, settings.event["id"])
        target = f"{base_url}/scan/{kind}?token={token}"
        output = args.output_dir.expanduser().resolve() / filename
        render_card(
            kind=kind,
            url=target,
            output=output,
            base_url=base_url,
            badge=badge,
            event_title=settings.event["title"],
            testing=args.testing,
            theme=theme,
            font_path=font_path,
        )
        print(output)


if __name__ == "__main__":
    main()
