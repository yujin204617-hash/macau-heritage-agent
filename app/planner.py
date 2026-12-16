"""路线规划：确定性算法，不依赖大模型，现场演示 100% 可用。

思路
----
1. 每个主题预置一条「站点序列」（人工策展，保证叙事顺序合理）；
2. 用经纬度算步行距离与时间（haversine × 1.3 绕路系数 ÷ 75m/min）；
3. 按节奏（轻松/标准/紧凑）调整停留时长，并自动插入用餐与休息；
4. 输出带时间轴、步行提示、保护提示的行程，可打印。
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

# 主题 -> 站点顺序。id 与 knowledge/sites.json 对应。
THEMES: dict[str, dict] = {
    "世遗精华": {
        "desc": "沿澳门历史城区的南线与中轴线步行，把广场前地、教堂、庙宇与民居串成一条连续的叙事。",
        "half": ["senado-square", "st-dominic", "lou-kau-villa", "ruins-st-paul", "na-tcha-temple", "mount-fortress"],
        "day1": [
            "a-ma-temple", "lilau-square", "mandarins-house", "st-lawrence",
            "st-joseph", "dom-pedro-v", "senado-square", "st-dominic",
            "lou-kau-villa", "ruins-st-paul", "na-tcha-temple", "mount-fortress",
        ],
        "day2": [
            "guia-fortress", "st-anthony", "camoes-garden", "leal-senado",
            "cathedral", "st-augustine", "moorish-barracks",
        ],
    },
    "美食寻味": {
        "desc": "从早餐到宵夜，沿世遗街区吃一条线：葡挞、猪扒包、竹升面、土生菜。",
        "half": ["senado-square", "st-dominic", "ruins-st-paul", "rua-dos-erwanarios", "st-anthony"],
        "day1": ["senado-square", "cathedral", "st-dominic", "ruins-st-paul", "mount-fortress", "st-anthony"],
        "day2": ["a-ma-temple", "mandarins-house", "lilau-square", "camoes-garden"],
    },
    "非遗体验": {
        "desc": "看粤剧、喝凉茶、找神像木雕、吃一顿土生葡菜，理解「活着的遗产」。",
        "half": ["a-ma-temple", "na-tcha-temple", "senado-square", "ruins-st-paul"],
        "day1": ["a-ma-temple", "na-tcha-temple", "senado-square", "ruins-st-paul", "mount-fortress"],
        "day2": ["st-joseph", "dom-pedro-v", "camoes-garden", "st-anthony"],
    },
    "摄影漫步": {
        "desc": "避开正午硬光，追早晚两侧的斜光：灯塔、牌坊、葡式碎石路。",
        "half": ["guia-fortress", "ruins-st-paul", "lou-kau-villa", "senado-square"],
        "day1": ["guia-fortress", "ruins-st-paul", "lou-kau-villa", "senado-square", "st-dominic"],
        "day2": ["a-ma-temple", "mandarins-house", "lilau-square", "moorish-barracks", "camoes-garden"],
    },
    "亲子半日": {
        "desc": "路程短、台阶少、有故事可讲，适合 6-12 岁孩子的半日线路。",
        "half": ["senado-square", "st-dominic", "ruins-st-paul", "mount-fortress"],
        "day1": ["senado-square", "st-dominic", "ruins-st-paul", "mount-fortress"],
        "day2": [],
    },
}

PACE = {
    "轻松": {"dwell": 1.35, "start": "10:00", "note": "每站留足拍照与休息时间"},
    "标准": {"dwell": 1.0, "start": "09:30", "note": "博物馆型站点约 40 分钟"},
    "紧凑": {"dwell": 0.72, "start": "09:00", "note": "适合一日打卡，步行强度较高"},
}

# 用餐与休息点（挂靠在某个站点之后）
MEALS = {
    "lunch": {"time": "12:30", "title": "午餐 · 世遗街区里的本地味道", "duration": 60,
              "note": "推荐黄枝记竹升面、义顺双皮奶，或营地街市熟食档；避开 12:30 后的大三巴人流。"},
    "dinner": {"time": "18:00", "title": "晚餐 · 土生葡菜", "duration": 75,
               "note": "土生葡菜是澳门「活态遗产」，建议点葡国鸡、马介休球、木糠布丁。"},
    "tea": {"time": "15:30", "title": "下午茶 · 葡挞与咖啡", "duration": 30,
            "note": "葡挞趁热吃；澳门茶餐厅的「飞沙走奶」是本地暗号。"},
}


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """两点球面距离（米）。"""
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def walk_minutes(a: tuple[float, float], b: tuple[float, float]) -> int:
    """步行时间，含 30% 绕路与等灯，按 75m/min。"""
    return max(2, round(haversine_m(a, b) * 1.3 / 75))


def _hm(base: datetime, minutes: int) -> str:
    return (base + timedelta(minutes=minutes)).strftime("%H:%M")


def build_route(kb, theme: str = "世遗精华", days: float = 1, pace: str = "标准", start_time: str | None = None, *, stops=None, budget=None) -> dict:
    theme = theme if theme in THEMES else "世遗精华"
    pace_cfg = PACE.get(pace, PACE["标准"])
    tpl = THEMES[theme]
    site_map = {s["id"]: s for s in kb.sites}

    # 半天只取第一天前半段，保证不赶
    day_plans: list[list[str]] = []
    if stops:
        day_plans = [stops]
    elif days <= 0.5:
        day_plans = [tpl.get("half") or tpl["day1"][:5]]
    elif days <= 1:
        day_plans = [tpl["day1"]]
    else:
        day_plans = [tpl["day1"], tpl["day2"] or tpl["day1"][:4]]

    clock = datetime.strptime(start_time or pace_cfg["start"], "%H:%M")
    out_days = []
    for di, ids in enumerate(day_plans):
        if di > 0:
            clock = datetime.strptime(pace_cfg["start"], "%H:%M")
        begin = clock
        blocks = []
        prev_coord = None
        walked_total = 0
        for si, sid in enumerate(ids):
            site = site_map.get(sid)
            if not site:
                continue
            coord = tuple(site.get("coord", [22.19, 113.54]))
            walk = walk_minutes(prev_coord, coord) if prev_coord else 0
            if walk:
                blocks.append({
                    "time": _hm(clock, 0),
                    "type": "walk",
                    "title": f"步行 {walk} 分钟",
                    "note": "沿途留意葡式碎石路与骑楼立面，它们也是遗产的一部分。",
                    "duration": walk,
                })
                clock += timedelta(minutes=walk)
                walked_total += walk
            dwell = round(int(site.get("tourism", {}).get("duration_min", 40)) * pace_cfg["dwell"])
            if budget:
                remaining = budget - int((clock - begin).total_seconds() / 60)
                reserve = sum(walk_minutes(site_map[a]["coord"], site_map[b]["coord"]) + 10
                              for a, b in zip(ids[si:], ids[si+1:]))
                if remaining < reserve + 10:
                    raise ValueError("时间不足")
                dwell = min(dwell, remaining - reserve)
            blocks.append({
                "time": clock.strftime("%H:%M"),
                "type": "site",
                "title": site["name"],
                "subtitle": site.get("category", ""),
                "duration": dwell,
                "site_id": sid,
                "note": (site.get("tourism", {}).get("note") or "")[:90],
                "protection": site.get("protection", {}).get("tip", ""),
            })
            clock += timedelta(minutes=dwell)
            prev_coord = coord

            # 午餐：一日以上，走到 11:20–13:40 之间时插入（半日行程不建议排午餐）
            minutes = clock.hour * 60 + clock.minute
            if (
                days > 0.5
                and not any(b["type"] == "meal" for b in blocks)
                and 11 * 60 + 20 <= minutes <= 14 * 60
            ):
                m = MEALS["lunch"]
                blocks.append({"time": clock.strftime("%H:%M"), "type": "meal", "title": m["title"],
                               "duration": m["duration"], "note": m["note"]})
                clock += timedelta(minutes=m["duration"])

        # 每天独立安排午餐。白天结束过早时直接结束，避免强行等到傍晚。
        if days > 0.5 and blocks:
            if not any(b["type"] == "meal" for b in blocks) and clock.hour < 14:
                lunch = max(clock, datetime.strptime("11:30", "%H:%M"))
                if lunch > clock:
                    blocks.append({"time": clock.strftime("%H:%M"), "type": "free",
                                   "title": "自由活动 · 午餐前休息",
                                   "duration": int((lunch - clock).total_seconds() / 60)})
                blocks.append({"time": lunch.strftime("%H:%M"), "type": "meal",
                               "title": "午餐 · 就近自选", "duration": 60})
                clock = lunch + timedelta(minutes=60)
            evening = datetime.strptime("17:30", "%H:%M")
            if evening - clock < timedelta(hours=2):
                if clock < evening:
                    blocks.append({"time": clock.strftime("%H:%M"), "type": "free",
                                   "title": "自由活动 · 休息或自行探索",
                                   "duration": int((evening - clock).total_seconds() / 60),
                                   "note": "当天的推荐参观已结束，可提前返程，傍晚活动自选。"})
                    clock = evening
                if theme == "美食寻味":
                    m = MEALS["dinner"]
                    blocks.append({"time": clock.strftime("%H:%M"), "type": "meal", "title": m["title"],
                                   "duration": m["duration"], "note": m["note"]})
                    clock += timedelta(minutes=m["duration"])
                else:
                    blocks.append({
                        "time": clock.strftime("%H:%M"),
                        "type": "evening",
                        "title": "老城夜色 · 自由活动",
                        "duration": 90,
                        "note": "亮灯后议事亭前地—岗顶一带人少很多；可回看白天没进的教堂，或找一家本地茶餐厅吃晚饭。",
                    })
                    clock += timedelta(minutes=90)

        out_days.append({
            "label": f"第 {di + 1} 天" if days > 1 else ("半日" if days <= 0.5 else "一日"),
            "blocks": blocks,
            "walk_minutes": walked_total,
            "end_time": clock.strftime("%H:%M"),
        })
    return {
        "title": f"{theme} · {('半日' if days <= 0.5 else ('两日' if days > 1 else '一日'))}路线",
        "theme": theme,
        "desc": tpl["desc"],
        "pace": pace,
        "pace_note": pace_cfg["note"],
        "days": out_days,
        "tips": [
            "澳门历史城区是「活着的街区」，参观时请降低音量，不进入居民楼道与私人骑楼。",
            "大三巴、议事亭前地 11:00-16:00 人流最密集，拍照建议 08:30 前或 18:00 后。",
            "进入庙宇、教堂请勿穿背心短裤；拍摄神像、仪式前先征得同意。",
            "步行是打开老城最好的方式：本路线全程以步行为主，建议穿防滑鞋。",
        ]
        + (
            ["半日行程不含正餐，建议出发前在议事亭前地一带吃早餐，结束后在附近午餐。"]
            if days <= 0.5
            else []
        ),
    }
