"""地理计算：距离、步行/打车时间、沿线站点、位置识别。

不依赖任何地图 API：坐标来自知识卡，路径用「 corridor（走廊）」算法从已知遗产点
里挑出顺路的点，既真实又可解释。需要更精确的导航时，可在这里换成高德/腾讯的
路径规划接口（见 docs/04-技术架构说明.md 的扩展点）。
"""

from __future__ import annotations

import math
import re

WALK_SPEED = 75.0      # 米/分钟，含等灯与老城坡道
WALK_DETOUR = 1.3      # 绕路系数
TAXI_SPEED = 420.0     # 米/分钟，约 25km/h，含红灯
TAXI_WAIT = 5          # 叫车与上落客时间
BUS_WAIT = 8           # 候车时间

# 口岸与常见出发点（没有知识卡坐标的，单独给坐标）
GATEWAYS = {
    "关闸": (22.2135, 113.5460),
    "关闸口岸": (22.2135, 113.5460),
    "拱北": (22.2150, 113.5450),
    "青茂口岸": (22.2160, 113.5390),
    "港珠澳大桥": (22.2050, 113.5730),
    "港珠澳大桥口岸": (22.2050, 113.5730),
    "外港码头": (22.1960, 113.5560),
    "港澳码头": (22.1960, 113.5560),
    "氹仔码头": (22.1630, 113.5710),
    "澳门机场": (22.1590, 113.5750),
    "机场": (22.1590, 113.5750),
    "横琴口岸": (22.1400, 113.5350),
    "威尼斯人": (22.1460, 113.5600),
    "路氹": (22.1480, 113.5620),
}


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def walk_minutes(m: float) -> int:
    return max(2, round(m * WALK_DETOUR / WALK_SPEED))


def taxi_minutes(m: float) -> int:
    return max(5, round(m / TAXI_SPEED) + TAXI_WAIT)


def bus_minutes(m: float) -> int:
    # 巴士平均 18km/h，加上候车与两端步行
    return max(10, round(m / 300) + BUS_WAIT + 5)


def money_range(m: float) -> tuple[int, int]:
    if m <= 1200:
        return (0, 0)
    if m <= 3500:
        return (6, 6)
    return (6, 40)


def fmt_distance(m: float) -> str:
    return f"{m/1000:.1f} 公里" if m >= 1000 else f"{round(m/10)*10} 米"


def _project(p, a, b):
    """把点 p 投影到线段 ab，返回 (t, 偏离距离)。"""
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom == 0:
        return 0.0, haversine(p, a)
    t = ((px - ax) * dx + (py - ay) * dy) / denom
    proj = (ax + t * dx, ay + t * dy)
    return t, haversine(p, proj)


def corridor_sites(sites: list[dict], origin: tuple[float, float], dest: tuple[float, float],
                   max_dev: float = 260) -> list[dict]:
    """挑出大致在起点—终点连线上、且不绕远的遗产点，作为「途经」。

    排除起终点附近的点：它们不是「顺路」，而是「到了再看」。
    """
    out = []
    for s in sites:
        coord = tuple(s.get("coord", (0, 0)))
        if not coord[0]:
            continue
        if haversine(coord, origin) < 200 or haversine(coord, dest) < 700:
            continue
        t, dev = _project(coord, origin, dest)
        if 0.08 < t < 0.92 and dev < max_dev:
            out.append((t, dev, s))
    out.sort(key=lambda x: x[0])
    return [s for _, _, s in out][:4]


def parse_location(text: str, sites: list[dict]) -> dict | None:
    """从一句话里识别「我在哪」。

    做法：先把句子里所有已知地名按出现位置排好，再判断语义。
    「我在 A，想去 B」→ A；「从 A 到 B」→ A；只说「A 怎么去」→ 没有出发地。
    """
    hits = _name_hits(text, sites)
    if not hits:
        return None
    has_origin_marker = bool(re.search(r"我在|我现在|我目前|人在|身在|从|位于|到了|刚到", text))
    if len(hits) >= 2:
        return hits[0]
    if len(hits) == 1 and has_origin_marker and not re.search(r"(?:怎么去|怎么走|如何去|怎样去)", text):
        return hits[0]
    if len(hits) == 1 and has_origin_marker and re.search(r"从", text):
        return hits[0]
    return None


def _name_hits(text: str, sites: list[dict]) -> list[dict]:
    """按出现顺序返回句中的地名（去掉被更长地名包含的重复项）。"""
    raw: list[tuple[int, int, dict]] = []
    for s in sites:
        for key in [s["name"], *s.get("alias", [])]:
            idx = text.find(key)
            if idx >= 0:
                raw.append((idx, len(key), {"name": s["name"], "coord": tuple(s["coord"]), "site": s}))
    for gw, coord in GATEWAYS.items():
        idx = text.find(gw)
        if idx >= 0:
            raw.append((idx, len(gw), {"name": gw, "coord": coord, "site": None}))

    raw.sort(key=lambda x: (x[0], -x[1]))
    picked: list[dict] = []
    last_end = -1
    for idx, length, obj in raw:
        if idx < last_end:
            continue
        picked.append(obj)
        last_end = idx + length
    return picked


def _match_site(text: str, sites: list[dict]) -> dict | None:
    best, best_len = None, 0
    for s in sites:
        for key in [s["name"], *s.get("alias", [])]:
            if key and key in text and len(key) > best_len:
                best, best_len = s, len(key)
    return best


def find_destination(text: str, sites: list[dict], exclude: str | None = None) -> dict | None:
    """识别「想去哪」。"""
    best, best_len = None, 0
    for s in sites:
        if exclude and s["name"] == exclude:
            continue
        for key in [s["name"], *s.get("alias", [])]:
            if key and key in text and len(key) > best_len:
                best, best_len = s, len(key)
    return best
