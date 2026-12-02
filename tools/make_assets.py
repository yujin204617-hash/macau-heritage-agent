"""生成 PPT 用的视觉素材：青花瓷砖纹样 + 遗产分布示意图。

用法（用带 Pillow 的 Python）：
    python tools/make_assets.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BD = "C:/Windows/Fonts/msyhbd.ttc"

BLUE = (31, 78, 121)
BLUE_DARK = (20, 54, 79)
TERRA = (180, 85, 45)
GOLD = (201, 162, 39)
PAPER = (247, 242, 231)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BD if bold else FONT, size)


# --------------------------------------------------------------- 青花瓷砖
def make_pattern(w: int = 1600, h: int = 900, name: str = "pattern_white.png", alpha: int = 12) -> None:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tile = 88
    for y in range(-tile, h + tile, tile):
        for x in range(-tile, w + tile, tile):
            cx, cy = x + tile // 2, y + tile // 2
            col = (255, 255, 255, alpha)
            r = 22
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=2)
            # 四瓣花
            for k in range(4):
                a = math.radians(90 * k)
                px, py = cx + 17 * math.cos(a), cy + 17 * math.sin(a)
                d.ellipse([px - 8, py - 8, px + 8, py + 8], outline=col, width=2)
    img.save(ASSETS / name)


def make_pattern_blue(w: int = 900, h: int = 900, name: str = "pattern_blue.png", alpha: int = 34) -> None:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tile = 100
    col = (*BLUE, alpha)
    for y in range(0, h, tile):
        for x in range(0, w, tile):
            cx, cy = x + 50, y + 50
            d.ellipse([cx - 28, cy - 28, cx + 28, cy + 28], outline=col, width=2)
            for k in range(4):
                a = math.radians(90 * k)
                px, py = cx + 22 * math.cos(a), cy + 22 * math.sin(a)
                d.ellipse([px - 9, py - 9, px + 9, py + 9], outline=col, width=2)
    img.save(ASSETS / name)


# --------------------------------------------------------------- 示意图
CROWD_R = {"极高": 26, "高": 21, "中高": 18, "中": 15, "低": 12}


def make_map() -> None:
    sites = json.loads((ROOT / "knowledge" / "sites.json").read_text(encoding="utf-8"))
    W, H = 1800, 1150
    MAP_W = 1180
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img, "RGBA")

    route = [
        "a-ma-temple", "lilau-square", "mandarins-house", "st-lawrence", "st-joseph",
        "dom-pedro-v", "senado-square", "st-dominic", "lou-kau-villa", "ruins-st-paul",
        "na-tcha-temple", "mount-fortress",
    ]
    by_id = {s["id"]: s for s in sites}
    ordered = [by_id[i] for i in route if i in by_id]
    ordered += [s for s in sites if s["id"] not in route]
    num = {s["id"]: i + 1 for i, s in enumerate(ordered)}

    # 底纹网格
    for x in range(0, MAP_W, 50):
        d.line([(x, 0), (x, H)], fill=(31, 78, 121, 11), width=1)
    for y in range(0, H, 50):
        d.line([(0, y), (MAP_W, y)], fill=(31, 78, 121, 11), width=1)

    lats = [s["coord"][0] for s in sites]
    lons = [s["coord"][1] for s in sites]
    lat0 = sum(lats) / len(lats)
    k = math.cos(math.radians(lat0))
    pad = 150
    xmin, xmax = min(lons), max(lons)
    ymin, ymax = min(lats), max(lats)
    scale = min((MAP_W - 2 * pad) / ((xmax - xmin) * k), (H - 2 * pad) / (ymax - ymin))

    def proj(lat: float, lon: float) -> tuple[float, float]:
        return pad + (lon - xmin) * k * scale, H - pad - (lat - ymin) * scale

    # 内容在画布中水平居中，避免右侧留白过多
    xs = [proj(lat, lon)[0] for lat, lon in zip(lats, lons)]
    ys = [proj(lat, lon)[1] for lat, lon in zip(lats, lons)]
    shift = (MAP_W - (max(xs) + min(xs))) / 2
    top, bottom = 130, 40
    vshift = (top + (H - bottom - (max(ys) - min(ys))) / 2) - min(ys)
    proj_raw = proj

    def proj(lat: float, lon: float) -> tuple[float, float]:  # noqa: F811
        x, y = proj_raw(lat, lon)
        return x + shift, y + vshift

    pts = [proj(*by_id[i]["coord"]) for i in route if i in by_id]
    d.line(pts, fill=(31, 78, 121, 85), width=7, joint="curve")

    radii = {"极高": 25, "高": 22, "中高": 19, "中": 16, "低": 13}
    true_pos = {s["id"]: proj(*s["coord"]) for s in ordered}
    pos = {sid: list(p) for sid, p in true_pos.items()}
    rad = {s["id"]: radii.get((s.get("tourism") or {}).get("crowd", "中"), 16) for s in ordered}

    # 简单的力导向避让：密集处把编号推开，再用引线指回真实位置
    ids = [s["id"] for s in ordered]
    for _ in range(120):
        moved = False
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
                dist = math.hypot(dx, dy) or 0.1
                need = rad[a] + rad[b] + 7
                if dist < need:
                    push = (need - dist) / 2
                    ux, uy = dx / dist, dy / dist
                    pos[a][0] += ux * push
                    pos[a][1] += uy * push
                    pos[b][0] -= ux * push
                    pos[b][1] -= uy * push
                    moved = True
        for sid in ids:
            pos[sid][0] = min(max(pos[sid][0], 60), MAP_W - 60)
            pos[sid][1] = min(max(pos[sid][1], 150), H - 60)
        if not moved:
            break

    for s in ordered:
        sid = s["id"]
        tx, ty = true_pos[sid]
        x, y = pos[sid]
        if math.hypot(x - tx, y - ty) > 6:
            d.line([(tx, ty), (x, y)], fill=(31, 78, 121, 70), width=2)
            d.ellipse([tx - 3, ty - 3, tx + 3, ty + 3], fill=(31, 78, 121, 120))

        r = rad[sid]
        if s["id"] not in route:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(247, 242, 231, 255), outline=(31, 78, 121, 110), width=2)
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(247, 242, 231, 255), outline=(31, 78, 121, 255), width=3)
        n = str(num[sid])
        f = font(15 if len(n) > 1 else 16, True)
        tw = d.textlength(n, font=f)
        d.text((x - tw / 2, y - 10), n, font=f, fill=(20, 54, 79, 255))

    # 标题
    d.text((44, 36), "澳门历史城区 · 20 处知识卡分布", font=font(38, True), fill=(20, 54, 79))
    d.text((46, 86), "编号 1–12 为「世遗精华」步行动线；位置为示意，非精确比例", font=font(21), fill=(117, 108, 91))

    # 右侧图例
    lx = MAP_W + 40
    d.line([(lx - 22, 0), (lx - 22, H)], fill=(28, 26, 23, 26), width=1)
    d.text((lx, 40), "动线顺序", font=font(22, True), fill=(31, 78, 121))
    y = 88
    for s in ordered:
        n = f"{num[s['id']]:02d}"
        d.text((lx, y), n, font=font(19, True), fill=(201, 162, 39))
        d.text((lx + 42, y - 2), s["name"], font=font(21), fill=(28, 26, 23))
        crowd = (s.get("tourism") or {}).get("crowd", "中")
        d.text((lx + 400, y), crowd, font=font(16), fill=(180, 85, 45) if crowd in ("极高", "高") else (117, 108, 91))
        y += 45

    d.text((lx, H - 70), "圆点越大 = 现场人流越密；细线指回真实位置", font=font(16), fill=(117, 108, 91))
    img.save(ASSETS / "map.png")


if __name__ == "__main__":
    make_pattern()
    make_pattern_blue()
    make_map()
    print("assets ok:", [p.name for p in ASSETS.iterdir()])
