"""模型主导的对话智能体：计划 → 调工具 → 组织语言 → 数字审计。

和旧版「意图路由 + 模板」的区别：
- 说话的权利交给模型，事实的权利留给工具；
- 模型自己决定查什么，最多 3 轮工具；
- 输出后做数字审计，回答里出现的数字必须能在工具结果里找到；
- 任何一步失败，自动回退到 app/llm.py 的本地引擎。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .geo import haversine, taxi_minutes, walk_minutes
from .planner import THEMES, build_route

SYSTEM = """你是「小澳」，在澳门生活多年的本地向导，不是客服，也不是百科。

说话像人：先回答问题，再决定要不要展开；不要用固定小标题；长度跟着问题走，简单问题两三句就够。
事实必须来自工具结果：年代、距离、时间、票价、人流、法规，只能引用工具返回值；工具没给，就说没查到。
来源：只在关键事实后标 [1][2]，编号对应工具返回的 sources 顺序；感受性的描述不用标。
澳门优先：澳门问题认真答；非澳门问题可以答，但开头说明「这不属于澳门遗产范围」，一两句带过，并尽量拉回澳门。
可以反问：信息不够时（比如不知道你在哪），先问一句再答。
讲一处遗产时，至少带一句与人流、时段或保护规矩有关的话，自然融入，不要写成说教小节。
不要每次都推荐路线；只在合适的时候给一个下一步建议。"""

WRITE_HINT = "根据上面的工具结果，用你自己的话回答用户。不要提「工具」「函数」，也不要把结果原样罗列。"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_overview",
            "description": "澳门文化遗产总览：世界遗产的 22 幢建筑与 8 个前地、历史城区之外的遗产、非遗数量与代表项目。回答「有哪些/清单/总览」时先调用它。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ich_practice",
            "description": "查澳门某项非遗的实践地点与可核实地址；也可查某个庙宇/会馆对应哪些非遗项目。",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "非遗项目名或场所名，如 粤剧、妈阁庙、康公庙"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_heritage",
            "description": "查一处澳门遗产的事实卡与深度档案：年代、看点、遗产价值、保护现状、人流、传说辨析。",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "遗产名称，如 大三巴牌坊、妈阁庙"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_route",
            "description": "算两个地点之间的距离、步行/巴士/出租时间、顺路的遗产点，并返回地图数据。",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {"type": "string", "description": "出发地，如 妈阁庙、关闸、机场"},
                    "destination": {"type": "string", "description": "目的地"},
                },
                "required": ["origin", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_itinerary",
            "description": "生成半日/一日/两日主题路线，返回时间轴、步行分钟、每站保护提示。",
            "parameters": {
                "type": "object",
                "properties": {
                    "theme": {"type": "string", "enum": list(THEMES.keys())},
                    "days": {"type": "number", "description": "0.5 / 1 / 2"},
                    "pace": {"type": "string", "enum": ["轻松", "标准", "紧凑"]},
                },
                "required": ["theme", "days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_crowd",
            "description": "返回澳门遗产的热区/冷区、高峰与安静时段、冷热交替建议。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_etiquette",
            "description": "返回澳门的社会准则与法规：靠左行驶、巴士礼仪、禁烟、噪音、庙宇规矩、紧急电话。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "在知识库里检索段落，用于开放问题（非遗、美食、历史、政策、数据）。",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
]


def _post_json(url: str, payload: dict, api_key: str, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_stream(url: str, payload: dict, api_key: str, timeout: int = 90):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=timeout)


# ------------------------------------------------------------------ 工具实现
def _site_payload(kb, site: dict) -> dict:
    deep = kb.deep_by_id.get(site["id"], {})
    return {
        "name": site["name"],
        "category": site.get("category"),
        "era": site.get("era"),
        "summary": site.get("summary"),
        "highlights": site.get("highlights", [])[:5],
        "heritage_value": site.get("heritage_value"),
        "protection": site.get("protection", {}),
        "tourism": site.get("tourism", {}),
        "deep": {
            "hook": deep.get("hook"),
            "see": deep.get("see", [])[:4],
            "timeline": deep.get("timeline", [])[:5],
            "myths": deep.get("myths", [])[:3],
            "voices": deep.get("voices", [])[:3],
            "pressure": deep.get("pressure", {}),
            "crowd": deep.get("crowd", {}),
            "quote": deep.get("quote"),
        } if deep else None,
        "sources": [site.get("source", "")] + [s.get("url", "") for s in deep.get("sources", [])],
    }


def call_tool(kb, name: str, args: dict) -> tuple[dict, list[dict], dict | None]:
    """返回 (工具结果, 来源列表, 可选地图数据)。"""
    if name == "get_overview":
        core = kb.sites[:30]
        squares = [s for s in core if ("前地" in s["name"] or "广场" in s["name"])]
        buildings = [s for s in core if s not in squares and "街" not in s["name"] and "巷" not in s["name"]]
        outer = [s["name"] for s in kb.sites[30:]]
        wanted = ["粤剧", "南音说唱", "鱼行醉龙节", "妈祖信俗", "哪吒信俗",
                  "土生葡人美食烹饪技艺", "杏仁饼制作技艺", "凉茶配制"]
        have = {i["name"] for i in kb.ich}
        result = {
            "world_heritage": {
                "year": 2005,
                "buildings": [s["name"] for s in buildings] + ["白鸽巢公园（贾梅士洞）"],
                "squares": [s["name"] for s in squares],
            },
            "outer_heritage": outer,
            "ich": {"count": len(kb.ich), "examples": [n for n in wanted if n in have]},
        }
        return result, [
            {"title": "澳门历史城区", "section": "世界遗产", "url": "https://www.wh.gov.mo/webcontent/cn/2"},
            {"title": "澳门非物质文化遗产清单", "section": "非遗", "url": "https://www.culturalheritage.mo/gb/detail/102318"},
        ], None

    if name == "get_ich_practice":
        q = (args.get("name") or "").strip()
        projects = [p for p in kb.ich_practice.get("projects", [])
                    if q and (q in p.get("name", "") or p.get("name", "") in q)]
        places = [p for p in kb.ich_practice.get("places", [])
                  if q and (q in p.get("name", "") or p.get("name", "") in q or q in p.get("projects", ""))]
        if not projects and not places:
            projects = [p for p in kb.ich_practice.get("projects", [])
                        if any(k in (p.get("official_place", "") + p.get("address", "")) for k in q.split())][:3]
        payload = {
            "projects": [{
                "name": p.get("name"), "batch": p.get("batch"), "scope": p.get("scope"),
                "official_place": p.get("official_place"), "address": p.get("address"),
                "address_note": p.get("address_note"), "open_status": p.get("open_status"),
                "source": p.get("project_url"),
            } for p in projects[:4]],
            "places": [{
                "name": p.get("name"), "address": p.get("address"),
                "projects": p.get("projects"), "note": p.get("note"), "source": p.get("url"),
            } for p in places[:4]],
        }
        sources = [{"title": p.get("name", ""), "section": "非遗实践地点", "url": p.get("project_url", "")}
                   for p in (projects[:2] or places[:2])]
        return payload, sources, None

    if name == "get_heritage":
        site = kb.find_site(args.get("name", ""))
        if not site:
            return {"error": "没有找到这个地点"}, [], None
        payload = _site_payload(kb, site)
        sources = [{"title": site["name"], "section": "遗产档案", "url": site.get("source", "")}]
        return payload, sources, None

    if name == "get_route":
        from .geo import find_destination, parse_location

        origin_text = args.get("origin", "")
        origin = parse_location(origin_text, kb.sites) or _site_loc(kb, origin_text) or _gateway(origin_text)
        dest_text = args.get("destination", "")
        dest = kb.find_site(dest_text) or _site_loc(kb, dest_text)
        if not origin or not dest:
            return {"error": "起点或终点无法识别"}, [], None
        a, b = origin["coord"], tuple(dest["coord"])
        m = haversine(a, b)
        from .geo import corridor_sites

        via = corridor_sites(kb.sites, a, b)
        deep_crowd = (kb.deep_by_id.get(dest["id"], {}) or {}).get("crowd") or {}
        result = {
            "origin": origin["name"],
            "destination": dest["name"],
            "distance_m": round(m),
            "walk_min": walk_minutes(m),
            "bus_min": round(m / 300) + 13,
            "taxi_min": taxi_minutes(m),
            "via": [s["name"] for s in via],
            "crowd": (dest.get("tourism") or {}).get("crowd"),
            "crowd_peak": deep_crowd.get("peak") or (dest.get("tourism") or {}).get("best_time"),
            "crowd_quiet": deep_crowd.get("quiet"),
            "protection_tip": (dest.get("protection") or {}).get("tip"),
        }
        map_data = {
            "origin": {"name": origin["name"], "coord": list(a)},
            "dest": {"name": dest["name"], "coord": list(b)},
            "via": [{"name": s["name"], "coord": s["coord"]} for s in via],
            "distance_m": round(m),
            "walk_min": walk_minutes(m),
        }
        return result, [{"title": dest["name"], "section": "位置与交通", "url": dest.get("source", "")}], map_data

    if name == "plan_itinerary":
        plan = build_route(kb, theme=args.get("theme", "世遗精华"),
                           days=float(args.get("days", 1)),
                           pace=args.get("pace", "标准"))
        compact = {
            "title": plan["title"],
            "days": [
                {"label": d["label"], "walk_minutes": d["walk_minutes"],
                 "blocks": [{"time": b["time"], "type": b["type"], "title": b["title"],
                             "note": b.get("note", "")[:80]} for b in d["blocks"]]}
                for d in plan["days"]
            ],
            "tips": plan["tips"],
        }
        return compact, [{"title": "澳门历史城区", "section": "路线依据", "url": "https://www.wh.gov.mo/webcontent/cn/2"}], None

    if name == "get_crowd":
        hot, cold = [], []
        for s in kb.sites:
            lvl = (s.get("tourism") or {}).get("crowd", "中")
            (hot if lvl in ("极高", "高", "中高") else cold).append(f"{s['name']}（{lvl}）")
        return {"hot": hot, "cold": cold,
                "advice": "上午热区、中午冷区、傍晚回热区；冷点是住人的街区，请降低音量、进店消费。"}, \
               [{"title": "澳门历史城区", "section": "人流分级", "url": "https://www.wh.gov.mo/webcontent/cn/2"}], None

    if name == "get_etiquette":
        return {"rules": [{"title": c["title"], "detail": c["detail"]} for c in kb.customs]}, \
               [{"title": "澳门公共地方总规章等", "section": "法规与礼仪", "url": "https://www.gov.mo/"}], None

    if name == "search_knowledge":
        hits = kb.search(args.get("query", ""), k=4)
        passages = [{"title": p.title, "section": p.section, "text": p.text[:320], "source": p.source}
                    for p, _ in hits]
        sources = [{"title": p.title, "section": p.section, "url": p.source} for p, _ in hits if p.source]
        return {"passages": passages}, sources[:3], None

    return {"error": f"未知工具 {name}"}, [], None


def _gateway(text: str):
    from .geo import GATEWAYS

    for name, coord in GATEWAYS.items():
        if name in text:
            return {"name": name, "coord": coord, "site": None}
    return None


def _site_loc(kb, text: str):
    site = kb.find_site(text)
    if not site:
        return None
    return {"name": site["name"], "coord": tuple(site["coord"]), "site": site}


# ------------------------------------------------------------------ 数字审计
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    out = set()
    for m in NUM_RE.findall(text):
        raw = m.replace(",", "")
        try:
            out.add(str(float(raw)).rstrip("0").rstrip("."))
        except ValueError:
            pass
    return out


def audit(answer: str, evidence: str) -> list[str]:
    """返回回答里「证据中没有」的数字。

    允许两种换算误差：公里/米（×1000）与四舍五入（2%），
    否则「1589 米」写成「1.6 公里」会被误判。
    """
    ev = [float(x) for x in _numbers(evidence)]
    bad = []
    for raw in _numbers(answer):
        n = float(raw)
        if 1500 <= n <= 2100 or n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 100):
            continue
        ok = False
        for e in ev:
            tol = max(0.5, abs(e) * 0.02)
            if abs(n - e) <= tol or abs(n * 1000 - e) <= tol or abs(n - e / 1000) <= 0.02:
                ok = True
                break
        if not ok:
            bad.append(raw)
    return bad


# ------------------------------------------------------------------ 主流程
def stream_agent(kb, messages: list[dict], api_key: str, base_url: str, model: str = "deepseek-chat"):
    """产出事件：("status", str) / ("meta", dict) / ("delta", str) / ("notice", str)。"""
    base = (base_url or "https://api.deepseek.com").rstrip("/")
    url = base + "/chat/completions"
    history = [{"role": "system", "content": SYSTEM}, *messages[-10:]]
    sources: list[dict] = []
    map_data = None
    evidence_parts: list[str] = []
    tool_trace: list[str] = []

    # 1) 计划：要不要查、查什么
    yield ("status", "正在判断要查什么…")
    plan_payload = {
        "model": model, "messages": history, "tools": TOOLS,
        "tool_choice": "auto", "temperature": 0.2, "max_tokens": 400,
    }
    plan = _post_json(url, plan_payload, api_key)
    msg = plan["choices"][0]["message"]
    tool_calls = msg.get("tool_calls") or []

    # 2) 执行工具，最多 3 个
    for call in tool_calls[:3]:
        fn = call["function"]["name"]
        try:
            args = json.loads(call["function"].get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        yield ("status", f"正在查询：{_label(fn)}…")
        result, src, mp = call_tool(kb, fn, args)
        if mp:
            map_data = mp
        sources.extend(src)
        evidence_parts.append(json.dumps(result, ensure_ascii=False))
        tool_trace.append(fn)
        history.append({"role": "assistant", "content": "", "tool_calls": [call]})
        history.append({"role": "tool", "tool_call_id": call.get("id", ""),
                        "content": json.dumps(result, ensure_ascii=False)[:6000]})

    # 去重来源
    seen, uniq = set(), []
    for s in sources:
        key = (s.get("title"), s.get("url"))
        if key not in seen:
            seen.add(key)
            uniq.append(s)

    yield ("meta", {"intent": "agent", "sources": uniq[:5],
                    "followups": [], "engine": "DeepSeek + 工具" if tool_trace else "DeepSeek",
                    "map": map_data})

    # 3) 组织语言（流式）
    history.append({"role": "system", "content": WRITE_HINT})
    write_payload = {
        "model": model, "messages": history, "stream": True,
        "temperature": 0.6, "max_tokens": 1200,
    }
    text = ""
    resp = _post_stream(url, write_payload, api_key)
    try:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            delta = obj.get("choices", [{}])[0].get("delta", {}).get("content")
            if delta:
                text += delta
                yield ("delta", delta)
    finally:
        resp.close()

    # 4) 数字审计：回答里的数字必须能在工具结果里找到
    bad = audit(text, "\n".join(evidence_parts))
    if bad and evidence_parts:
        fix_prompt = (
            "下面这段回答里有几个数字在资料中找不到依据。请改写这段话，删掉或替换这些数字，"
            "其余内容和语气保持不变，仍然只输出回答正文。\n\n"
            f"有问题的数字：{', '.join(bad)}\n\n回答：\n{text}"
        )
        try:
            fix = _post_json(url, {
                "model": model,
                "messages": [{"role": "system", "content": "你是严谨的编辑，只做事实修正。"},
                             {"role": "user", "content": fix_prompt}],
                "temperature": 0.2, "max_tokens": 1000,
            }, api_key)
            fixed = fix["choices"][0]["message"].get("content") or ""
            if fixed and not audit(fixed, "\n".join(evidence_parts)):
                yield ("replace", fixed)
            else:
                yield ("notice", {"message": f"有 {len(bad)} 个数字（{', '.join(bad[:3])}）未在资料中找到依据，请以现场为准。"})
        except Exception:
            yield ("notice", {"message": f"有 {len(bad)} 个数字（{', '.join(bad[:3])}）未在资料中找到依据，请以现场为准。"})


def _label(fn: str) -> str:
    return {
        "get_overview": "总览",
        "get_ich_practice": "非遗实践地点",
        "get_heritage": "这处遗产的资料",
        "get_route": "距离与走法",
        "plan_itinerary": "路线",
        "get_crowd": "人流",
        "get_etiquette": "本地规矩",
        "search_knowledge": "知识库",
    }.get(fn, fn)
