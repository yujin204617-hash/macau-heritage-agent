"""中文导览。只从当前会话的用户输入恢复地点与时间，避免把模型举例当作用户要求。"""
import re

from .geo import _name_hits
from .planner import build_route, walk_minutes


def sites_in(kb, text):
    found = {}
    for hit in _name_hits(text, kb.sites):
        s = hit["site"]
        if s:
            found[s["id"]] = s
    return list(found.values())


def duration(text):
    m = re.search(r"(\d+|一|两|二|三|四|五|六)(?:个)?(小时|分钟)", text)
    if not m:
        return None
    n = m[1].translate(str.maketrans("一两二三四五六", "1223456"))
    return int(n[:5]) * (60 if m[2] == "小时" else 1)


PLAN = r"半天|半日|行程|安排|规划|排一|一日游|怎么玩|必去|保留|少走|加入路线"
RELATION = r"关系|联系|对比|区别|挨着|相邻|为什么.*一起|有何不同"


def resolve(kb, messages, memory=None):
    q = messages[-1]["content"].strip()
    previous = [m["content"] for m in messages[:-1] if m["role"] == "user"]
    here = sites_in(kb, q)
    if re.search(r"保留|少走|加入路线|再加|改成\d|缩短", q):
        if isinstance(memory, dict) and isinstance(memory.get("required"), list):
            lookup = {s["id"]: s for s in kb.sites}
            saved = [lookup[i] for i in memory["required"] if isinstance(i, str) and i in lookup]
            minutes = memory.get("minutes")
            start = memory.get("start")
            if saved and type(minutes) is int and 10 <= minutes <= 720:
                if here and "保留" in q:
                    saved = saved[:1]
                names = list(dict.fromkeys(s["name"] for s in saved + here))
                start = start if isinstance(start, str) and re.fullmatch(r"[0-2]?[0-9]:[0-5][0-9]", start) else ""
                return f"规划{duration(q) or minutes}分钟，{'、'.join(names)}，{q}，{start}"
        for old in reversed(previous):
            if re.search(PLAN, old) or duration(old):
                stops = sites_in(kb, old)
                if not stops:
                    continue
                if here and "保留" in q:
                    stops = stops[:1]
                names = list(dict.fromkeys(s["name"] for s in stops + here))
                mins = duration(q) or duration(old) or 240
                return f"规划{mins}分钟，{'、'.join(names)}，{q}"
    if here and not duration(q) and previous and not sites_in(kb, previous[-1]):
        mins = duration(previous[-1])
        if mins and re.search(PLAN + "|只有|想逛", previous[-1]):
            return f"规划{mins}分钟，{q}"
    if not here and re.search(r"它|那里|这里|两者|挨着|几点|门票|人多|怎么走|开放|附近|关门|详细点", q):
        for old in reversed(previous):
            stops = sites_in(kb, old)
            if stops:
                pair = re.search(RELATION, q) or "它们" in q
                return "和".join(s["name"] for s in stops[-2 if pair else -1:]) + "，" + q
    return q


def reply(intent, text, sites, **extra):
    sources = [{"title": s["name"], "section": "导览资料", "url": s["source"]} for s in sites]
    return dict(intent=intent, answer=text, sources=sources, followups=[], **extra)


def itinerary(kb, q, stops):
    from .llm import format_plan
    mins = duration(q)
    if mins is None:
        mins = 480 if re.search("一天|一日", q) else 240
    if not 10 <= mins <= 720 or re.search("两日|两天|2天", q):
        return reply("clarify", "指定地点的路线目前按单日 10–720 分钟计算。你想给这段行程留多少分钟？", [])
    short = "少走" in q
    selected = stops.copy()
    # 只在剩余时间够完整游览时推荐附近一站。必去地点保留用户顺序。
    used = sum(s["tourism"].get("duration_min", 40) for s in selected)
    used += sum(walk_minutes(a["coord"], b["coord"]) for a, b in zip(selected, selected[1:]))
    while not short and len(selected) < 6:
        last = selected[-1]
        candidates = []
        for s in kb.sites:
            if s in selected or s.get("region") != last.get("region"):
                continue
            walk = walk_minutes(last["coord"], s["coord"])
            cost = walk + s["tourism"].get("duration_min", 40)
            if walk <= 10 and used + cost <= mins:
                candidates.append((walk, cost, s))
        if not candidates:
            break
        _, cost, site = min(candidates, key=lambda row: row[:2])
        selected.append(site)
        used += cost
    start = re.search(r"([01]?\d|2[0-3])[:：]([0-5]\d)", q)
    try:
        plan = build_route(kb, days=0.5, stops=[s["id"] for s in selected], budget=mins,
                           start_time=":".join(start.groups()) if start else None)
    except ValueError:
        return reply("clarify", "步行加每站至少 10 分钟已超出预算。可以延长时间，或减少一个地点吗？", stops)
    plan["title"] = f"{mins} 分钟内 · {'少走路' if short else '定制漫步'}"
    plan["memory"] = {"minutes": mins, "required": [s["id"] for s in stops],
                      "start": plan["days"][0]["blocks"][0]["time"]}
    plan["days"][0]["label"] = "建议时段"
    plan["desc"] = "按指定顺序，步行时间为估算。未核实当日开放和排队情况，不含用餐。"
    if short:
        plan["desc"] += "只排指定地点，不额外加站。"
    if len(selected) > len(stops):
        plan["desc"] += "顺路加选了" + "、".join(s["name"] for s in selected[len(stops):]) + "。"
    plan["tips"] = plan["tips"][:3]
    result = format_plan(plan)
    result["sources"] = reply("route", "", selected)["sources"]
    result["followups"] = [f"{stops[-1]['name']}几点关门？"]
    if not short:
        result["followups"].insert(0, "少走一点，只保留指定地点")
    return result


def direct(kb, q):
    def clean(text):
        return re.sub(r"[\s，,。！？?!“”]", "", text)

    key = clean(q)
    faq = next((f for f in kb.faq if clean(f["q"]) == key), None)
    sites = sites_in(kb, q)
    if not faq and len(sites) == 1 and re.search("门票|收费|免费吗", q):
        faq = next((f for f in kb.faq if sites[0]["name"] in f["q"] and "门票" in f["q"]), None)
    if faq:
        return reply("faq", faq["a"], [{"name": faq["q"], "source": faq["source"]}])
    if not sites:
        if duration(q) is not None and re.search(PLAN + "|只有|想逛", q):
            return reply("clarify", "你打算从哪处景点出发？告诉我起点和想看的地方，我会按这段时间安排。", [])
        if "三街会馆" in q or "关帝庙" in q:
            return reply("site", "三街会馆又称关帝庙，是澳门历史城区的 22 处历史建筑之一。"
                         "当前还没有独立地点卡，无法据此核实步行路线和当日开放时间。",
                         [{"name": "澳门文化局 · 历史城区概述",
                           "source": "https://edocs.icm.gov.mo/survey/manage2014/consultaC.pdf#page=8"}])
        return None
    s = sites[-1]
    name, info = s["name"], s["tourism"]
    if len(sites) >= 2 and re.search(RELATION, q):
        if {a["id"] for a in sites} == {"ruins-st-paul", "na-tcha-temple"}:
            text = ("大三巴是天主教教堂留下的立面，旁边的哪吒庙承载着华人社区的民间信仰。"
                    "两者紧邻，能在同一街角看到两种信仰如何共享城市空间。"
                    "从牌坊右侧走到庙旁，还能看到旧城墙。关于建庙镇疫的说法属于传说。")
        else:
            text = "\n\n".join(f"**{a['name']}**　{a['summary']}" for a in sites)
            text += "\n\n以上是各自的档案，尚不能确认两者有直接历史关联。"
        return reply("compare", text, sites)
    if (re.search(PLAN, q) or (duration(q) is not None and re.search("只有|想去|想看|游览|出发|分钟内", q))
            or ("路线" in q and not re.search("从|到|怎么走", q))):
        return itinerary(kb, q, sites)
    if re.search("附近|周边|周圍", q) and re.search("吃|餐|美食|小食|小吃", q):
        keys = [v for v in [name, *s.get("alias", [])] if len(v) >= 2]
        pairs = [(f, w) for f in kb.food for w in f.get("where", []) if any(v in w for v in keys)][:4]
        if not pairs:
            return reply("food", f"暂时没有能确认在{name}附近的餐饮记录。可以告诉我附近的街名，或问问澳门有哪些特色小吃。", [s])
        return reply("food", f"{name}附近的美食线索（营业情况请现场确认）\n\n" +
                     "\n".join(f"- **{f['name']}**　{w}" for f, w in pairs), [f for f, _ in pairs])
    if re.search("人多|人少|人流|挤吗|错峰|拥挤吗", q):
        return reply("crowd", f"没有实时客流数据。{name}平常的人流等级为**{info.get('crowd', '未知')}**（估算）。\n\n"
                     f"建议时段或走法：{info.get('best_time') or '暂无记录'}。", [s])
    if re.search("几点|开放|关门|营业|门票|收费", q) and not re.search("怎么走|怎么去|前往", q):
        prefix = "票价暂未核实。" if re.search("门票|收费", q) else ""
        return reply("hours", f"{prefix}{name}常规开放情况为 **{info.get('hours') or '暂无记录'}**。"
                     "没有当日临时调整信息，请以现场公告为准。", [s])
    return None
