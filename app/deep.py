"""深度讲解与主题回答：把「细节 / 历史 / 传说与史实 / 多声部 / 保护 / 人流」组织成长回答。

回答的目标不是「尽量多」，而是「让读者站在现场也能对上」。
"""

from __future__ import annotations


def compose_deep(kb, site_id: str) -> dict | None:
    d = kb.deep_by_id.get(site_id)
    if not d:
        return None
    site = next((s for s in kb.sites if s["id"] == site_id), {})
    md = [f"### {d['name']}"]
    if d.get("hook"):
        md += [f"> {d['hook']}", ""]

    if d.get("see"):
        md.append("**先看一眼**")
        for s in d["see"][:4]:
            md.append(f"- **{s['spot']}**：{s['detail']}")
        md.append("")

    if d.get("timeline"):
        md.append("**它经历过什么**")
        for t in d["timeline"]:
            md.append(f"- {t['year']}：{t['event']}")
        md.append("")

    if d.get("myths"):
        md.append("**传说、误传与史实**")
        for m in d["myths"][:3]:
            md.append(f"- [{m.get('tag','辨析')}] {m['claim']} —— {m['truth']}")
        md.append("")

    if d.get("voices"):
        md.append("**不同的人怎么说**")
        for v in d["voices"][:3]:
            md.append(f"- **{v['who']}**：{v['text']}（{v.get('source','')}）")
        md.append("")

    p = d.get("pressure", {})
    if p:
        md.append("**保护这件事**")
        if p.get("now"):
            md.append(f"- 现状：{p['now']}")
        if p.get("data"):
            md.append(f"- 数据：{p['data']}")
        if p.get("action"):
            md.append(f"- 你能做的：{p['action']}")
        md.append("")

    c = d.get("crowd", {})
    if c:
        md.append("**人流与时机**")
        md.append(f"- 强度：{c.get('level','')}｜高峰：{c.get('peak','')}｜安静：{c.get('quiet','')}")
        if c.get("advice"):
            md.append(f"- 建议：{c['advice']}")
        md.append("")

    if d.get("quote"):
        md += [f"> {d['quote']}", ""]

    sources = []
    for s in d.get("sources", []):
        sources.append({"title": s.get("label", ""), "section": s.get("type", ""), "url": s.get("url", "")})
    if site.get("source") and not any(x["url"] == site["source"] for x in sources):
        sources.append({"title": site["name"], "section": "知识卡", "url": site["source"]})

    return {
        "intent": "deep",
        "answer": "\n".join(md),
        "sources": sources[:4],
        "followups": [
            f"{d['name']}有什么传说？",
            f"{d['name']}现在保护得怎么样？",
            f"从{d['name']}怎么去附近另一个点？",
        ],
        "site_id": site_id,
    }


def compose_crowd(kb) -> dict:
    hot, cold = [], []
    for s in kb.sites:
        c = (s.get("tourism") or {}).get("crowd", "中")
        (hot if c in ("极高", "高", "中高") else cold).append((s["name"], c))

    md = [
        "### 澳门的人流地图：哪里挤，哪里空",
        "",
        f"**热区（{len(hot)} 处）**：" + "、".join(n for n, _ in hot[:8]),
        f"**冷区（{len(cold)} 处）**：" + "、".join(n for n, _ in cold[:8]),
        "",
        "**为什么会这样**：客流高度集中在大三巴—议事亭—板樟堂一条动线，因为旅行团停靠、攻略只写这几个点、步行距离短。结果是热区超载、冷区失修。",
        "",
        "**怎么冷热交替**",
        "- 上午热区：08:30 前到大三巴，趁人少拍立面，然后立刻撤。",
        "- 中午冷区：郑家大屋、卢家大屋、圣若瑟修院，室内凉快、人少、有讲解。",
        "- 下午热区：议事亭—玫瑰堂一带喝咖啡、看建筑，但别在广场中央停留。",
        "- 傍晚冷区：东望洋看日落（人多但分散）、疯堂斜巷、十月初五日街。",
        "",
        "**温馨提示**：冷点不是「没人的景点」，而是有人住的街区。降低音量、进店消费、不堵门口，比打卡更重要。",
    ]
    return {
        "intent": "crowd",
        "answer": "\n".join(md),
        "sources": [{"title": "澳门历史城区", "section": "空间与承载", "url": "https://www.wh.gov.mo/webcontent/cn/2"}],
        "followups": ["帮我排一条冷热交替的路线", "十月初五日街怎么去？", "大三巴几点人最少？"],
    }


def compose_streets(kb, query: str = "") -> dict:
    hit = None
    for st in kb.streets:
        if st["name"] in query or st["id"] in query:
            hit = st
            break
    if hit:
        md = [
            f"### {hit['name']}",
            f"**{hit.get('type','街道')}**｜{hit.get('era','')}",
            "",
            hit.get("summary", ""),
            "",
            hit.get("detail", ""),
            "",
            f"**人流**：{hit.get('crowd','')}",
            f"**提示**：{hit.get('tip','')}",
        ]
        return {
            "intent": "life",
            "answer": "\n".join(md),
            "sources": [{"title": hit["name"], "section": "街道卡", "url": hit.get("source", "")}],
            "followups": [f"{hit['name']}附近有什么吃的？", f"从{hit['name']}怎么去大三巴？", "澳门的老街怎么逛才不打扰居民？"],
        }

    md = ["### 澳门的街道：三条逛法", ""]
    for st in kb.streets[:6]:
        md.append(f"- **{st['name']}**（{st['type']}，人流{st['crowd']}）：{st['summary']}")
    md += ["", "想看「游客的澳门」走新马路—大三巴街；想看「居民的澳门」走营地大街、十月初五日街；想看「安静的澳门」去疯堂斜巷、风顺堂街。"]
    return {
        "intent": "life",
        "answer": "\n".join(md),
        "sources": [{"title": "澳门历史城区", "section": "街道与缓冲区", "url": "https://www.wh.gov.mo/webcontent/cn/2"}],
        "followups": ["十月初五日街有什么故事？", "澳门人平时去哪吃饭？", "在澳门要注意什么规矩？"],
    }


def compose_customs(kb) -> dict:
    md = ["### 在澳门，这些事最好知道", ""]
    for c in kb.customs:
        md.append(f"- **{c['title']}**：{c['detail']}")
    md += ["", "这些不是「规矩多」，而是本地人每天在用的默契。做到了，很多尴尬就不会发生。"]
    return {
        "intent": "life",
        "answer": "\n".join(md),
        "sources": [{"title": "澳门公共地方总规章、道路交通法、控烟法、噪音法", "section": "法规与守则", "url": "https://www.gov.mo/"}],
        "followups": ["澳门巴士怎么坐？", "澳门靠左还是靠右行驶？", "在澳门遇到紧急情况打什么电话？"],
    }
