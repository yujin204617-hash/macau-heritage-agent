"""「我在 A，想去 B」：把定位、距离、交通方式、沿途冷热、到了看什么组织成一段回答。

这是「像人一样思考」的核心：先判断用户在哪、要去哪、有多远、怎么去更合适，
再决定讲什么。不是把知识库条目原样吐出来。
"""

from __future__ import annotations

from .geo import (bus_minutes, corridor_sites, find_destination, fmt_distance,
                  haversine, parse_location, taxi_minutes, walk_minutes)


def _option_rows(m: float) -> list[dict]:
    rows = [{
        "mode": "步行",
        "time": f"{walk_minutes(m)} 分钟",
        "cost": "免费",
        "note": "老城坡多、石板路滑，穿防滑鞋" if m > 800 else "最灵活，顺路可看街景",
        "ok": m <= 2500,
    }]
    rows.append({
        "mode": "巴士",
        "time": f"{bus_minutes(m)} 分钟（含候车）",
        "cost": "约 6 澳门元",
        "note": "需步行到站；用「澳门巴士报站」App 查实时班次",
        "ok": m >= 1200,
    })
    rows.append({
        "mode": "出租车",
        "time": f"{taxi_minutes(m)} 分钟",
        "cost": "起表约 21 澳门元",
        "note": "赶时间、带行李或去路环时更合适",
        "ok": True,
    })
    return rows


def compose_trip(kb, query: str) -> dict | None:
    """返回结构化回答；识别不到出发地或目的地时返回 None，交给其他意图处理。"""
    origin = parse_location(query, kb.sites)
    if not origin:
        return None
    dest = find_destination(query, kb.sites, exclude=origin["name"])
    if not dest:
        return None

    a, b = origin["coord"], tuple(dest["coord"])
    m = haversine(a, b)
    rows = _option_rows(m)
    via = corridor_sites(kb.sites, a, b)
    deep = kb.deep_by_id.get(dest["id"], {})
    hooks = [x["detail"] for x in deep.get("see", [])[:2]]

    if m <= 1200:
        rec = f"走路最合适：{fmt_distance(m)}，约 {walk_minutes(m)} 分钟"
    elif m <= 3000:
        rec = f"走路约 {walk_minutes(m)} 分钟；赶时间就打车（约 {taxi_minutes(m)} 分钟）"
    else:
        rec = f"建议巴士或出租车：步行要 {walk_minutes(m)} 分钟，太远"

    md = [
        f"### 从{origin['name']}到{dest['name']}",
        f"**直线距离 {fmt_distance(m)}**，{rec}。",
        "",
        "**三种走法**",
    ]
    for r in rows:
        if not r["ok"]:
            continue
        md.append(f"- **{r['mode']}**：{r['time']}，{r['cost']}。{r['note']}")
    if m <= 1200:
        md.append("- 注：这个距离打车通常不划算，司机也可能不愿载短途。")

    if via:
        names = " → ".join(s["name"] for s in via)
        md += ["", f"**顺路可以看**：{names}。不必全进，挑一个进去 15 分钟，整段路就有了节奏。"]

    md += ["", f"**到了{dest['name']}先看什么**"]
    for h in hooks:
        md.append(f"- {h}")
    if not hooks:
        md.append(f"- {dest.get('summary', '')[:80]}")

    crowd = (deep.get("crowd") or dest.get("tourism", {}))
    level = crowd.get("level") or crowd.get("crowd", "")
    quiet = crowd.get("quiet", "")
    peak = crowd.get("peak") or crowd.get("best_time", "")
    if level:
        md += ["", f"**人流**：{level}。高峰 {peak}；想安静，{quiet}。"]
    advice = crowd.get("advice")
    if advice:
        md.append(f"{advice}")

    tip = (deep.get("pressure") or {}).get("action") or dest.get("protection", {}).get("tip", "")
    if tip:
        md += ["", f"**温馨提示**：{tip}"]

    return {
        "intent": "navigate",
        "answer": "\n".join(md),
        "sources": _sources(origin, dest, deep),
        "followups": [
            f"{dest['name']}有什么看点？",
            f"{dest['name']}附近还有什么值得走？",
            f"从{dest['name']}怎么去郑家大屋？",
        ],
        "map": {
            "origin": {"name": origin["name"], "coord": list(a)},
            "dest": {"name": dest["name"], "coord": list(b)},
            "via": [{"name": s["name"], "coord": s["coord"]} for s in via],
            "distance_m": round(m),
            "walk_min": walk_minutes(m),
        },
    }


def _sources(origin, dest, deep) -> list[dict]:
    out = [{"title": dest["name"], "section": "遗产知识卡", "url": dest.get("source", "")}]
    for s in deep.get("sources", [])[:2]:
        out.append({"title": s.get("label", ""), "section": s.get("type", ""), "url": s.get("url", "")})
    if origin.get("site"):
        out.append({"title": origin["site"]["name"], "section": "出发点", "url": origin["site"].get("source", "")})
    return out
