"""抓取 4 处遗产的卫星小图，供 PPT 卡片使用。"""

from __future__ import annotations

import io
import math
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "crops"
OUT.mkdir(parents=True, exist_ok=True)

PI = math.pi


def wgs2gcj(lat, lng):
    a, ee = 6378245.0, 0.00669342162296594323

    def tl(x, y):
        r = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        r += (20 * math.sin(6 * x * PI) + 20 * math.sin(2 * x * PI)) * 2 / 3
        r += (20 * math.sin(y * PI) + 40 * math.sin(y / 3 * PI)) * 2 / 3
        r += (160 * math.sin(y / 12 * PI) + 320 * math.sin(y * PI / 30)) * 2 / 3
        return r

    def tg(x, y):
        r = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        r += (20 * math.sin(6 * x * PI) + 20 * math.sin(2 * x * PI)) * 2 / 3
        r += (20 * math.sin(x * PI) + 40 * math.sin(x / 3 * PI)) * 2 / 3
        r += (150 * math.sin(x / 12 * PI) + 300 * math.sin(x / 30 * PI)) * 2 / 3
        return r

    dlat, dlng = tl(lng - 105, lat - 35), tg(lng - 105, lat - 35)
    rad = lat / 180 * PI
    magic = 1 - ee * math.sin(rad) ** 2
    sm = math.sqrt(magic)
    dlat = (dlat * 180) / ((a * (1 - ee)) / (magic * sm) * PI)
    dlng = (dlng * 180) / (a / sm * math.cos(rad) * PI)
    return lat + dlat, lng + dlng


def deg2num(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


SITES = {
    "stpaul": ("大三巴牌坊", 22.19763, 113.54079),
    "ama": ("妈阁庙", 22.18655, 113.53105),
    "senado": ("议事亭前地", 22.1935, 113.5395),
    "guia": ("东望洋炮台", 22.1990, 113.5495),
}
Z = 17

for key, (name, lat, lng) in SITES.items():
    glat, glng = wgs2gcj(lat, lng)
    fx, fy = deg2num(glat, glng, Z)
    tx, ty = int(fx), int(fy)
    canvas = Image.new("RGB", (256 * 3, 256 * 3), (240, 240, 240))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            url = (f"https://webst01.is.autonavi.com/appmaptile?style=6&x={tx + dx}&y={ty + dy}&z={Z}")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "http://127.0.0.1:8848/"})
                im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=20).read())).convert("RGB")
                canvas.paste(im, ((dx + 1) * 256, (dy + 1) * 256))
            except Exception:
                pass
    # 中心 600×460
    cx = int((fx - tx + 1) * 256)
    cy = int((fy - ty + 1) * 256)
    box = (cx - 300, cy - 230, cx + 300, cy + 230)
    crop = canvas.crop(box).resize((900, 690), Image.LANCZOS)
    crop.save(OUT / f"{key}.jpg", quality=88)
    print("saved", key, name)
