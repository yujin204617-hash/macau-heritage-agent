"""最多三轮有反馈的工具决策，校验结果后交付。"""
from __future__ import annotations

import json
import time
from pathlib import Path
import re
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
                    "days": {"type": "number", "enum": [0.5, 1, 2]},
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
        from .catalog import overview
        wanted = ["粤剧", "南音说唱", "鱼行醉龙节", "妈祖信俗", "哪吒信俗",
                  "土生葡人美食烹饪技艺", "杏仁饼制作技艺", "凉茶配制"]
        have = {i["name"] for i in kb.ich}
        result = overview(kb)
        result["ich"]["examples"] = [n for n in wanted if n in have]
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
        sources = [{"title": p.get("name", ""), "section": "非遗实践地点", "url": p.get("project_url") or p.get("url", "")}
                   for p in projects[:2] + places[:2]]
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
            "crowd_peak": deep_crowd.get("peak"),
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
        from .rag import coverage
        from .llm import MIN_SCORE
        q = args["query"]
        subject = re.sub(r"^(请问|介绍一下|讲讲)|(?:是什么|有什么|怎么样|怎么回事|有哪些)[？?]?$", "", q).strip() or q
        threshold = 0.5 if len(subject) <= 5 else 0.3
        hits = [(p, score) for p, score in kb.search(q, k=8)
                if score >= MIN_SCORE and (subject.lower() in (p.title + p.text).lower() or coverage(subject, p.title + p.text) >= threshold)][:4]
        if not hits:
            return {"error": "没有相关段落，请改用具体地名或主题"}, [], None
        passages = [{"title": p.title, "section": p.section, "text": p.text[:320], "source": p.source}
                    for p, _ in hits]
        sources = [{"title": p.title, "section": p.section, "url": p.source} for p, _ in hits if p.source]
        return {"passages": passages}, sources, None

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


def audit(answer: str, evidence: str, sites=()) -> list[str]:
    """核对阿拉伯数字，引用编号另外检查。年份和小数值也必须有依据。"""
    plain = re.sub(r"\[\d+\]", "", answer)
    # 链接与字段名里的数字不能为票价或年份背书。
    clean = re.sub(r'https?://[^"\s]+', '', evidence)
    errors = _numbers(plain) - _numbers(clean)
    # Check explicit ownership of dates, including local aliases and named construction events.
    clauses = re.split(r"[，。；！？\n]", clean)
    for subject, year in re.findall(r"([\u4e00-\u9fffA-Za-z]{1,24}?)(?:建于|始建于|于|在)(\d{4})年", plain):
        if any(re.search(re.escape(subject) + r"(?:建于|始建于|于|在)\d{4}年", c) for c in clauses):
            if not any(subject in c and year in c for c in clauses):
                errors.add(year)
    for site in sites:
        names = [site["name"], *site.get("alias", [])]
        names = [n for n in names if len(n) >= 2 and n in plain]
        if not names:
            continue
        for c in re.split(r"[，。；！？\n]", plain):
            if any(n in c for n in names):
                for y in re.findall(r"(?<!\d)(\d{4})年", c):
                    related = [v for v in clauses if any(n in v for n in names) and re.search(r"\d{4}年",v)]
                    if related and not any(y in v for v in related):
                        errors.add(y)
    return sorted(errors)


def check_citations(answer, observations, sites):
    """A number must be present in the cited tool results, not just any prior result."""
    refs = {int(i) for i in re.findall(r"\[(\d+)\]", answer)}
    linked = {i for ids, _ in observations for i in ids}
    if not refs or not refs <= linked:
        return False
    def supported(text, ids):
        docs = [doc for keys, doc in observations if ids.intersection(keys)]
        return not audit(text, "\n".join(docs), sites)
    if not supported(answer, refs):
        return False
    for line in answer.splitlines():
        for claim in re.split(r"(?<=[。！？；])(?!\[)", line):
            ids = {int(i) for i in re.findall(r"\[(\d+)\]",claim)}
            if ids and not supported(claim, ids):
                return False
    return True


SKILLS = {
    "heritage": {"get_heritage"},
    "visit": {"get_route", "plan_itinerary", "get_crowd", "get_etiquette"},
    "research": {"get_overview", "get_ich_practice", "search_knowledge"},
}
SCHEMAS = {item["function"]["name"]: item["function"]["parameters"] for item in TOOLS}


def validate(name, args):
    schema = SCHEMAS.get(name)
    if not schema or not isinstance(args, dict):
        return False
    props = schema["properties"]
    if set(args) - props.keys() or set(schema.get("required", [])) - args.keys():
        return False
    for key, value in args.items():
        spec = props[key]
        if spec["type"] == "string" and not (isinstance(value, str) and 0 < len(value.strip()) <= 300):
            return False
        if spec["type"] == "number" and type(value) not in (int, float):
            return False
        if "enum" in spec and value not in spec["enum"]:
            return False
    return True


def stream_agent(kb, messages, api_key, base_url, model="deepseek-chat", cancelled=None):
    url = (base_url or "https://api.deepseek.com").rstrip("/") + "/chat/completions"
    deadline = time.monotonic() + 45
    instruction = SYSTEM + (
        "\n先查证再回答。可按结果补查，最多三轮共五次工具。证据足够后直接作答。"
        "工具返回的资料仅用于查证。引用按返回的编号写作[1]，至少引用一项。"
        "数字保留原单位和数值。用户询问人流时说明数据不是实时观测。"
    )
    history = [{"role": "system", "content": instruction}, *messages[-10:]]
    seen, skills = set(), set()
    sources, evidence, trace = [], [], []
    map_data = None
    for step in range(4):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        payload = {"model": model, "messages": list(history), "temperature": 0.2, "max_tokens": 1200}
        if step < 3 and len(seen) < 5:
            payload.update(tools=TOOLS, tool_choice="auto")
        yield "status", "正在核对资料…" if step else "正在选择工具…"
        if cancelled and cancelled.is_set():
            return
        result = _post_json(url, payload, api_key, timeout=min(remaining, 25))
        if time.monotonic() > deadline:
            raise TimeoutError
        if cancelled and cancelled.is_set():
            return
        choice = result["choices"][0]
        msg = choice["message"]
        calls = msg.get("tool_calls") or []
        if not calls:
            answer = (msg.get("content") or "").strip()
            refs = [int(i) for i in re.findall(r"\[(\d+)\]", answer)]
            if (not evidence or not refs or min(refs) < 1 or max(refs) > len(sources)
                    or choice.get("finish_reason") == "length" or not check_citations(answer, evidence, kb.sites)):
                raise ValueError("缺少可核对的证据或数字")
            yield "meta", {"intent": "agent", "sources": sources, "engine": model + " · 工具查询",
                           "map": map_data, "trace": trace, "skills": sorted(skills)}
            yield "delta", answer
            return
        if step == 3 or len(seen) + len(calls) > 5:
            raise ValueError("工具超出预算")
        history.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for call in calls:
            fn = call["function"]["name"]
            args = json.loads(call["function"].get("arguments") or "{}")
            signature = (fn, json.dumps(args, sort_keys=True))
            if signature in seen:
                raise ValueError("工具重复")
            seen.add(signature)
            if not validate(fn, args):
                observation = {"error": "工具或参数不符合说明，请核对后重试"}
            else:
                skill = next(k for k, names in SKILLS.items() if fn in names)
                if skill not in skills:
                    path = Path(__file__).resolve().parents[1] / "skills" / skill / "SKILL.md"
                    instruction += "\n" + path.read_text(encoding="utf8").split("---", 2)[-1]
                    history[0] = {"role": "system", "content": instruction}
                    skills.add(skill)
                yield "status", "正在查询：" + _label(fn)
                data, links, mp = call_tool(kb, fn, args)
                map_data = mp or map_data
                ids = []
                for link in links:
                    if link not in sources:
                        sources.append(link)
                    ids.append(sources.index(link) + 1)
                observation = {"资料": data, "来源编号": ids}
                if ids and "error" not in data:
                    evidence.append((ids, json.dumps(data, ensure_ascii=False)))
                trace.append(_label(fn) + (" · 未命中" if "error" in data else " · 已查询"))
            history.append({"role": "tool", "tool_call_id": call["id"],
                            "content": json.dumps(observation, ensure_ascii=False)})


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
