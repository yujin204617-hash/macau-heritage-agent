"""应答引擎：三层策略。

第 1 层  结构化知识卡：识别到具体景点/美食/非遗，直接用策展过的字段作答。
第 2 层  检索增强（RAG）：BM25 召回段落，抽取式组织答案，并强制附来源。
第 3 层  大模型生成：用户配置了 DeepSeek API Key 时，用检索结果做上下文让模型
         组织语言；模型不可用时自动退回第 1、2 层，演示不中断。

这个「降级链」是本项目的核心工程取舍：文化遗产讲解最怕编造，宁可答得朴素，
也不能给出没有出处的「史实」。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

MIN_SCORE = 2.2  # 低于此分数视为「知识库没有把握」

SYSTEM_PROMPT = """你是「小澳」，澳门文化遗产智能体，服务对象是来澳门的游客、教师与学生。
规则：
1. 只依据【参考资料】回答；资料没有的，直接说「现有资料没有覆盖这一点」，不要编造年代、数字、人名。
2. 每个关键结论后用 [1][2] 标注资料编号。
3. 回答用简体中文，结构清晰：先给一句结论，再分点展开，最后用「温馨提示：」给一条负责任游览的建议。
4. 语气像一位懂行的本地向导：具体、克制、不堆形容词。
5. 全文不超过 450 字。涉及数字必须与资料一致。"""


def build_context(passages) -> str:
    lines = []
    for i, (p, _score) in enumerate(passages, 1):
        lines.append(f"[{i}] 《{p.title}》· {p.section}\n{p.text}")
    return "\n\n".join(lines)


# --------------------------------------------------------------------- 意图
INTENTS = [
    ("greeting", ["你好", "您好", "hi", "hello", "在吗", "嗨"]),
    ("capability", ["你能做什么", "能干什么", "介绍一下你", "你是谁", "有什么功能", "怎么用"]),
    ("navigate", ["怎么去", "怎么走", "多远", "距离", "我在", "前往", "打车", "坐巴士", "走过去",
                  "點去", "點樣去", "點行", "喺邊", "邊度", "幾遠", "幾耐",
                  "como chegar", "onde fica", "quanto tempo", "a que distância"]),
    ("deep", ["详细", "深入", "多讲", "展开", "讲讲", "故事", "传说", "争议", "为什么", "背景", "历史",
              "講多啲", "詳細啲", "咩故事", "história", "lenda", "detalhes"]),
    ("route", ["路线", "行程", "一日", "半日", "两天", "规划", "怎么玩", "安排", "带父母", "带孩子"]),
    ("ich", ["非遗", "非物质文化遗产", "粤剧", "凉茶", "木雕", "舞狮", "舞龙", "习俗", "信仰", "手艺", "传承"]),
    ("protection", ["保护", "风险", "破坏", "过度", "承载", "修复", "政策", "申遗", "监测", "活化", "保育",
                    "拥挤", "人太多", "游客太多", "限流", "影响"]),
    ("crowd", ["人多", "人少", "少人", "人流", "冷门", "安静", "清静", "错峰", "排队", "不挤", "避开人",
               "好多人", "muita gente", "multidão", "sossegado"]),
    ("life", ["生活", "居民", "街坊", "街道", "交通", "轻轨", "的士", "出租车", "规矩", "法律", "法规",
              "注意什么", "习俗", "忌讳", "小费", "吸烟", "罚款", "过马路", "逛街", "日常", "本地人",
              "茶餐厅", "街市", "买菜", "regras", "leis", "etiqueta", "costumes"]),
    ("stats", ["游客", "旅客", "入境", "客量", "过夜", "人次", "占比", "统计", "数据", "增长", "多少万"]),
    ("food", ["吃", "美食", "餐厅", "蛋挞", "猪扒包", "手信", "土生菜", "葡国鸡", "甜品", "咖啡", "comer", "comida"]),
]

DEEP_KEYS = ["详细", "深入", "多讲", "展开", "讲讲", "故事", "传说", "争议", "辨析", "误传", "为什么", "背景"]


def detect_intent(text: str) -> str:
    low = text.lower()
    for name, keys in INTENTS:
        if any(k in low for k in keys):
            return name
    return "general"


# --------------------------------------------------------------- 输出工具
def _src_list(passages, extra: list[dict] | None = None) -> list[dict]:
    out, seen = [], set()
    for p, score in passages:
        if not p.source:
            continue
        if p.source in seen:
            continue
        seen.add(p.source)
        snippet = re.sub(r"\s+", " ", p.text)[:110]
        out.append({"title": p.title, "section": p.section, "url": p.source, "score": score, "snippet": snippet})
    for e in extra or []:
        if e.get("url") and e["url"] not in seen:
            seen.add(e["url"])
            out.append(e)
    return out[:4]


def _followups(intent: str, name: str = "") -> list[str]:
    table = {
        "site": [f"详细讲讲{name}", f"{name}现在保护得怎么样？", "帮我排一条半日世遗路线"],
        "food": ["土生葡菜是怎么形成的？", "哪家老店最值得去？", "边吃边走的路线怎么排？"],
        "ich": ["澳门有多少项非遗？", "哪里能看到粤剧演出？", "非遗传承面临什么问题？"],
        "protection": ["游客太多对老城有什么影响？", "澳门怎么给世遗做监测？", "普通游客能做什么？"],
        "stats": ["这些游客主要来自哪里？", "澳门怎么应对旅游承载力？", "过夜旅客为什么重要？"],
        "route": ["这条路线怎么避开人流？", "换成美食主题呢？", "带孩子走要注意什么？"],
        "deep": ["还有哪些传说？", "居民怎么看这里？", "附近还有什么值得走？"],
        "navigate": ["附近有什么安静的角落？", "这条路上有什么好吃的？", "帮我排一条冷热交替的路线"],
        "crowd": ["哪里人最少？", "帮我排一条冷热交替的路线", "十月初五日街怎么去？"],
        "life": ["澳门巴士怎么坐？", "在澳门要注意什么规矩？", "本地人平时去哪吃饭？"],
        "general": ["大三巴牌坊有什么看点？", "澳门非遗有哪些？", "保护与开发怎么平衡？"],
    }
    return table.get(intent, table["general"])


def _bullets(items, prefix="• ") -> str:
    return "\n".join(f"{prefix}{x}" for x in items if x)


# ------------------------------------------------------------ 结构化回答
def answer_site(site: dict, passages) -> dict:
    p = site.get("protection", {})
    t = site.get("tourism", {})
    md = [
        f"### {site['name']}",
        f"**一句话**：{site.get('summary', '')}",
        "",
        "**看点**",
        _bullets(site.get("highlights", [])[:4], "- "),
        "",
        f"**它为什么重要**：{site.get('heritage_value', '')}",
        "",
        f"**开放与时间**：{t.get('hours', '见现场公告')}｜建议停留 {t.get('duration', '40 分钟')}｜人流 {t.get('crowd', '中等')}",
        "",
        f"**温馨提示**：{p.get('tip', '请勿触摸建筑构件，拍摄前留意现场指引。')}",
    ]
    if p.get("risks"):
        md += ["", f"**当前主要风险**：{'；'.join(p['risks'][:3])}"]
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages, [{"title": site["name"], "section": "知识卡", "url": site.get("source", "")}]),
        "followups": _followups("site", site["name"]),
        "intent": "site",
    }


def answer_food(food: dict, passages) -> dict:
    md = [
        f"### {food['name']}",
        f"**来路**：{food.get('story', '')}",
        "",
        f"**文化意义**：{food.get('culture', '')}",
        "",
        "**去哪儿吃**",
        _bullets(food.get("where", [])[:4], "- "),
        "",
        f"**参考价格**：{food.get('price', '丰俭由人')}",
    ]
    if food.get("tip"):
        md += ["", f"**本地人提示**：{food['tip']}"]
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages, [{"title": food["name"], "section": "知识卡", "url": food.get("source", "")}]),
        "followups": _followups("food"),
        "intent": "food",
    }


def answer_ich(ich: dict, passages) -> dict:
    md = [
        f"### {ich['name']}",
        f"**是什么**：{ich.get('summary', '')}",
        "",
        f"**级别与列入**：{ich.get('level', '')}｜{ich.get('year', '')}",
        "",
        f"**传承现状**：{ich.get('status', '')}",
        "",
        f"**你可以怎么体验**：{ich.get('experience', '')}",
    ]
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages, [{"title": ich["name"], "section": "非遗名录", "url": ich.get("source", "")}]),
        "followups": _followups("ich"),
        "intent": "ich",
    }


def answer_route(kb, query: str) -> dict:
    from .planner import build_route

    days = 0.5 if ("半日" in query or "半天" in query) else (2 if ("两日" in query or "两天" in query or "2天" in query) else 1)
    theme = "世遗精华"
    for key in ["美食", "非遗", "摄影", "亲子"]:
        if key in query:
            theme = {"美食": "美食寻味", "非遗": "非遗体验", "摄影": "摄影漫步", "亲子": "亲子半日"}[key]
    plan = build_route(kb, theme=theme, days=days, pace="标准")

    return format_plan(plan)


def format_plan(plan):
    md = [
        f"### {plan['title']}",
        f"{plan['desc']}",
        "",
    ]
    for day in plan["days"]:
        md.append(f"**{day['label']}**（{day['blocks'][0]['time']}–{day['end_time']}，步行约 {day['walk_minutes']} 分钟）")
        for b in day["blocks"]:
            if b["type"] == "walk":
                md.append(f"- {b['time']}　🚶 {b['title']}")
            elif b["type"] == "meal":
                md.append(f"- {b['time']}　🍜 {b['title']}（{b['duration']} 分钟）")
            else:
                md.append(f"- {b['time']}　📍 {b['title']}（{b['duration']} 分钟）")
        md.append("")
    total_walk = sum(d["walk_minutes"] for d in plan["days"])
    md.append(f"全程步行约 {total_walk} 分钟（估算），穿一双好走的鞋。")
    md.append("")
    md.append("**温馨提示**：老城是有人住的街区，请勿大声喧哗、勿擅入私宅；庙宇教堂内先询问再拍摄。")
    return {
        "answer": "\n".join(md),
        "sources": [{"title": "澳门历史城区", "section": "路线依据", "url": "https://www.wh.gov.mo/webcontent/cn/2"}],
        "followups": _followups("route"),
        "intent": "route",
        "plan": plan,
    }


def answer_stats(kb, passages, query="") -> dict:
    year = re.search(r"20\d{2}", query)
    rows = [s for s in kb.stats if not year or year[0] in s.get("period", "")]
    if not rows:
        return answer_unknown()
    md = ["### 澳门旅游的几个关键数字", ""]
    for s in rows[:5]:
        md.append(f"- **{s['label']}**：{s['value']}（{s.get('period','')}）")
        if s.get("note"):
            md.append(f"  - {s['note']}")
    md += ["", "全澳入境人次不代表历史城区某个点位的实时人流。"]
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages, [{"title": s["label"], "section": s.get("period", ""), "url": s.get("source", "")} for s in rows[:5]]),
        "followups": _followups("stats"),
        "intent": "stats",
    }


def answer_protection(kb, passages, query: str) -> dict:
    if not passages:
        return answer_unknown()
    md = ["### 保护这件事，卡在哪里", ""]
    for p, _ in passages[:3]:
        text = re.sub(r"\s+", " ", p.text)
        md.append(f"**{p.title}·{p.section}**：{text[:220]}…")
        md.append("")
    md.append("**可以怎么做**：把「保护」从口号变成可操作的规则——限流与预约、业态负面清单、社区共治、把监测数据公开。")
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages),
        "followups": _followups("protection"),
        "intent": "protection",
    }


def answer_unknown() -> dict:
    return {
        "answer": (
            "这个问题我手上的资料没有覆盖，我不想编一个答案给你。\n\n"
            "目前我比较有把握的是：澳门的 38 处导览点与 20 份深度档案、66 项非遗、"
            "35 道美食、35 条街道与民生规矩、旅游与人流数据，以及「我在 A，想去 B」的交通方案。\n\n"
            "你可以换个问法，或者直接问我「澳门文化遗产有哪些」「详细讲讲大三巴」"
            "「我在妈阁庙，怎么去大三巴」「哪里人少一点」。"
        ),
        "sources": [],
        "followups": ["澳门文化遗产有哪些", "详细讲讲大三巴", "我在妈阁庙，怎么去大三巴"],
        "intent": "unknown",
    }


def _is_overview(query: str) -> bool:
    """「澳门文化遗产有哪些」这类总览问题，不该走检索拼贴。"""
    q = query.strip()
    if any(k in q for k in ("非遗", "美食", "小吃", "餐厅", "路线", "怎么去", "门票", "开放时间")):
        return False
    plural = any(k in q for k in ("有哪些", "有什么", "都有什么", "都有哪些", "清单", "名录", "列表", "包括哪些", "介绍一下"))
    topic = any(k in q for k in ("文化遗产", "世界遗产", "世遗", "历史城区", "文物", "景点", "遗产"))
    return plural and topic


def answer_overview(kb) -> dict:
    """把「澳门文化遗产」讲成三层，而不是把检索片段倒出来。"""
    from .catalog import overview
    data = overview(kb)
    bnames = "、".join(data["world_heritage"]["buildings"])
    snames = "、".join(data["world_heritage"]["squares"])
    onames = "、".join(data["outer_heritage"])
    wanted = ["粤剧", "南音说唱", "鱼行醉龙节", "妈祖信俗", "哪吒信俗",
              "土生葡人美食烹饪技艺", "杏仁饼制作技艺", "凉茶配制"]
    have = {i["name"] for i in kb.ich}
    ich_names = "、".join(n for n in wanted if n in have)

    md = [
        "澳门文化遗产可以分三层看。",
        "",
        "**一、世界遗产：澳门历史城区**",
        "",
        "2005 年列入《世界遗产名录》，由 22 幢建筑和 8 个前地组成，是澳门最核心的一层。",
        f"- 建筑：{bnames}。",
        f"- 8 个前地：{snames}。",
        "",
        "**二、其他导览点**",
        "",
        f"{onames}。可结合游览时间另行安排。",
        "",
        "**三、非物质文化遗产**",
        "",
        f"官方清单 {data['ich']['count']} 项，我重点整理了 {len(kb.ich)} 项：{ich_names}，"
        "还有神像雕刻、搭棚、戏棚搭建、凉茶、饼食等手艺与节庆。",
        "",
        "想细看哪一层？我可以按建筑、前地、非遗或路线继续讲。",
    ]
    return {
        "answer": "\n".join(md),
        "sources": [
            {"title": "澳门历史城区", "section": "世界遗产", "url": "https://www.wh.gov.mo/webcontent/cn/2"},
            {"title": "澳门非物质文化遗产清单", "section": "非遗", "url": "https://www.culturalheritage.mo/gb/detail/102318"},
        ],
        "followups": ["详细讲讲大三巴", "澳门有哪些非遗", "帮我排一条半日路线"],
        "intent": "overview",
    }


def answer_general(kb, query: str, passages) -> dict:
    # 实用问答只在「交通/钱/门票/电话」这类问题里优先，避免总览问题被 FAQ 带偏
    practical = any(k in query for k in ("怎么走", "交通", "巴士", "的士", "轻轨", "钱", "支付", "换汇",
                                        "门票", "开放时间", "电话", "上网", "签证", "行李", "厕所"))
    if not practical:
        filtered = [p for p in passages if p[0].kind != "faq"]
        if filtered:
            passages = filtered

    if not passages or passages[0][1] < MIN_SCORE:
        return answer_unknown()
    # 二次校验：查询的核心词至少要有三成出现在段落里，否则视为「资料没覆盖」
    from .rag import coverage

    if coverage(query, passages[0][0].text) < 0.3:
        return answer_unknown()
    md = [f"关于「{query.strip()[:24]}」，我手上这几段比较相关：", ""]
    for p, _ in passages[:3]:
        text = re.sub(r"\s+", " ", p.text)
        md.append(f"**{p.title}·{p.section}**")
        md.append(text[:260] + ("…" if len(text) > 260 else ""))
        md.append("")
    md.append("如果你想要更具体的，可以点名一个地点或一道菜，我会讲得更细。")
    return {
        "answer": "\n".join(md),
        "sources": _src_list(passages),
        "followups": _followups("general"),
        "intent": "general",
    }


def answer_greeting() -> dict:
    return {
        "answer": (
            "你好，我是**小澳**，一个只讲澳门文化遗产的智能体。\n\n"
            "我可以带你做四件事：\n"
            "- **看懂**一处遗产：大三巴立面为什么刻着汉字、妈阁庙和葡人登陆的传说\n"
            "- **吃明白**一顿饭：葡挞、猪扒包、土生葡菜各自的来路\n"
            "- **走对**一条线：半日到两日，按脚力和人流帮你排\n"
            "- **聊透**保护：游客、居民、政府、商户各自的两难\n\n"
            "想从哪儿开始？"
        ),
        "sources": [],
        "followups": ["大三巴牌坊有什么看点？", "澳门有哪些非遗？", "帮我排一条半日路线"],
        "intent": "greeting",
    }


def answer_capability() -> dict:
    return {
        "answer": (
            "我是「澳遗智游」里的对话智能体，背后是一个**本地知识库 + 检索 + 可选大模型**的三层结构。\n\n"
            "- **能定位**：你说「我在妈阁庙，想去大三巴」，我会算距离、给步行/巴士/打车三种走法，并标出顺路的点\n"
            "- **能深讲**：每处遗产有现场细节、历史脉络、传说与史实之辨、官方/学者/居民的不同说法\n"
            "- **能避挤**：告诉你哪里人多、几点人少，帮你把热区和冷区串起来\n"
            "- **能落地**：直接生成可打印的半日/一日/两日路线\n"
            "- **可溯源**：每个回答都标出来源，资料没有的就直说没有\n\n"
            "你可以把我当成一个不会乱编、还知道你现在站在哪的澳门地陪。"
        ),
        "sources": [{"title": "项目说明", "section": "技术架构", "url": ""}],
        "followups": ["你和其他 AI 导游有什么不同？", "知识库收了哪些资料？", "帮我排一条路线"],
        "intent": "capability",
    }


# ------------------------------------------------------------------ 主入口
def offline_answer(kb, query: str, lang: str = "zh") -> dict:
    """语言分发：中文走完整引擎；英/葡走英文策展内容，未覆盖的诚实回退。"""
    if lang in ("en", "pt"):
        from . import i18n

        res = i18n.answer_en(kb, query)
        if res:
            return res
        zh = _answer_zh(kb, query)
        zh["answer"] += (
            "\n\n> An English version of this topic is still being expanded, "
            "so the Chinese answer is shown above."
        )
        zh["fallback"] = True
        return zh
    return _answer_zh(kb, query)


def _answer_zh(kb, query: str) -> dict:
    from . import deep as deepmod
    from .trip import compose_trip

    from .guide import direct
    result = direct(kb, query)
    if result:
        return result

    # 0) 先看是不是「我在 A，想去 B」——这类问题优先级最高
    trip = compose_trip(kb, query) if re.search(r"去|到|走|从|距离|多远|导航|交通|打车|前往|步行|路线|巴士", query) else None
    if trip:
        return trip

    intent = detect_intent(query)
    if intent == "greeting" and len(query) <= 8:
        return answer_greeting()
    if intent == "capability":
        return answer_capability()

    # 总览问题：先给三层结构，别用检索片段拼
    if _is_overview(query) and not kb.find_site(query):
        return answer_overview(kb)

    site = kb.find_site(query)

    # 只知道目的地、不知道出发地：先问一句，别瞎猜
    if intent == "navigate" and site and not trip:
        from .geo import haversine, parse_location, walk_minutes

        origin = parse_location(query, kb.sites)
        if origin:
            near = sorted(
                ((haversine(origin["coord"], tuple(s["coord"])), s) for s in kb.sites if s["id"] != site["id"]),
                key=lambda x: x[0],
            )[:3]
            lines = [f"你现在在**{origin['name']}**。想去哪儿？", "", "附近走着就能到的："]
            for dist, s in near:
                if dist <= 1500:
                    lines.append(f"- **{s['name']}**：约 {walk_minutes(dist)} 分钟（{round(dist)} 米）")
            lines += ["", f"如果想去 **{site['name']}**，直接说「从{origin['name']}到{site['name']}怎么走」，我给你算路线。"]
            return {
                "intent": "navigate",
                "answer": "\n".join(lines),
                "sources": [{"title": origin["name"], "section": "当前位置", "url": (origin.get("site") or {}).get("source", "")}],
                "followups": [f"从{origin['name']}到{site['name']}怎么走", f"{site['name']}有什么看点？", "哪里人少一点？"],
            }
        return {
            "intent": "navigate",
            "answer": (
                f"想去**{site['name']}**可以，不过我得先知道你现在在哪——"
                "是在关闸、外港码头、机场，还是老城里的某个点？\n\n"
                "告诉我一句「我在___」，我就能算出距离，给你步行、巴士、打车三种走法，"
                "顺便标出路上可以顺道看的点。"
            ),
            "sources": [{"title": site["name"], "section": "位置与交通", "url": site.get("source", "")}],
            "followups": [f"我在妈阁庙，怎么去{site['name']}", f"{site['name']}有什么看点？", "哪里人少一点？"],
        }

    # 1) 深度讲解：识别到具体对象 + 深度信号
    if site and (intent == "deep" or any(k in query for k in DEEP_KEYS)):
        res = deepmod.compose_deep(kb, site["id"])
        if res:
            return res

    # 2) 人流 / 民生 / 规矩
    if intent == "crowd":
        return deepmod.compose_crowd(kb)
    if intent == "life":
        if any(k in query for k in ["规矩", "法律", "法规", "注意", "吸烟", "罚款", "排队", "过马路", "小费", "忌讳", "礼仪", "习俗"]):
            return deepmod.compose_customs(kb)
        return deepmod.compose_streets(kb, query)

    passages = kb.search(query, k=5)

    if site:
        return answer_site(site, passages)
    food = kb.find_food(query)
    if food:
        return answer_food(food, passages)
    ich = kb.find_ich(query)
    if ich:
        return answer_ich(ich, passages)

    if intent == "route":
        return answer_route(kb, query)
    if intent == "stats":
        return answer_stats(kb, passages, query)
    if intent == "protection":
        return answer_protection(kb, passages, query)
    if intent == "food":
        # 泛指美食：给出总览
        md = ["### 澳门美食的三条线索", ""]
        for f in kb.food[:4]:
            md.append(f"- **{f['name']}**：{f.get('summary') or f.get('story','')[:60]}")
        md += ["", "想看某一道菜的来路，直接报名字，比如「葡挞」「非洲鸡」「猪扒包」。"]
        return {"answer": "\n".join(md), "sources": _src_list(passages), "followups": _followups("food"), "intent": "food"}
    if intent == "ich":
        md = [
            "### 澳门的非物质文化遗产",
            "",
            f"截至 2026 年 8 月，澳门非遗**清单 {len(kb.ich_practice['projects'])} 项、名录 24 项、国家级 11 项**；"
            f"我重点整理了其中 {len(kb.ich)} 项，先看几项：",
            "",
        ]
        for i in kb.ich[:8]:
            md.append(f"- **{i['name']}**（{i.get('level','')}）：{i.get('summary','')[:50]}")
        md += ["", "其中不少可以「现场体验」，比如凉茶、杏仁饼制作、粤剧折子戏。想细聊哪一项，直接报名字。"]
        return {"answer": "\n".join(md), "sources": [
            {"title": "澳门非遗清单", "section": "清单", "url": "https://www.culturalheritage.mo/gb/detail/102318"},
            *_src_list(passages)], "followups": _followups("ich"), "intent": "ich"}

    return answer_general(kb, query, passages)


# ------------------------------------------------------------------ 大模型
def _post_stream(url: str, payload: dict, api_key: str, timeout: int = 60):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=timeout)


def stream_llm(messages: list[dict], query: str, passages, api_key: str, base_url: str, model: str):
    """逐块产出模型输出；异常向上抛，由调用方降级。"""
    context = build_context(passages) if passages else "（无检索结果）"
    sys = SYSTEM_PROMPT + "\n\n【参考资料】\n" + context
    payload = {
        "model": model or "deepseek-chat",
        "messages": [{"role": "system", "content": sys}, *messages[-6:]],
        "stream": True,
        "temperature": 0.3,
        "max_tokens": 900,
    }
    yield from _stream_chat(payload, api_key, base_url)


LANG_NAMES = {"en": "English", "pt": "Portuguese"}


def stream_translate(text: str, target: str, api_key: str, base_url: str, model: str):
    """把已经策展好的回答翻译为目标语言；只翻译，不增删事实。"""
    sys = (
        f"You are a professional translator. Translate the following Markdown into {target}. "
        "Keep headings, bullet structure, numbers, proper nouns, URLs and citation markers such as [1] unchanged. "
        "Do not add or remove facts. Output only the translation, no commentary."
    )
    payload = {
        "model": model or "deepseek-chat",
        "messages": [{"role": "system", "content": sys}, {"role": "user", "content": text}],
        "stream": True,
        "temperature": 0.2,
        "max_tokens": 2000,
    }
    yield from _stream_chat(payload, api_key, base_url)


def _stream_chat(payload: dict, api_key: str, base_url: str):
    url = (base_url or "https://api.deepseek.com").rstrip("/") + "/chat/completions"
    resp = _post_stream(url, payload, api_key)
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
                yield delta
    finally:
        resp.close()
