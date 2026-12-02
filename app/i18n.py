"""English answers: curated content + the same routing logic as the Chinese engine.

English is a first-class output language for the demo paths (heritage cards,
navigation, crowd, etiquette). Other topics fall back to the Chinese answer
with a short note, so the product never silently invents English.
"""

from __future__ import annotations

import json
from pathlib import Path

from .geo import (bus_minutes, corridor_sites, fmt_distance, haversine,
                  taxi_minutes, walk_minutes)

ROOT = Path(__file__).resolve().parent.parent
_RAW = json.loads((ROOT / "knowledge" / "i18n" / "en.json").read_text(encoding="utf-8"))
SITES = _RAW["sites"]
DEEP = _RAW["deep"]
CUSTOMS = _RAW["customs"]
CROWD = _RAW["crowd"]

# 英文 / 葡文地名别名，用于识别提问中的地点
ALIASES: dict[str, list[str]] = {
    "ruins-st-paul": ["ruins of st. paul", "st. paul", "são paulo", "sao paulo", "ruínas de são paulo"],
    "a-ma-temple": ["a-ma temple", "a ma temple", "templo de a-má", "templo de a-ma", "mazu temple"],
    "senado-square": ["senado square", "largo do senado", "senate square"],
    "mandarins-house": ["mandarin's house", "mandarins house", "casa do mandarim"],
    "guia-fortress": ["guia fortress", "fortaleza da guia", "guia lighthouse"],
    "rua-dos-erwanarios": ["rua de cinco de outubro", "cinco de outubro", "rua dos ervanários"],
    "lou-kau-villa": ["lou kau mansion", "casa de lou kau"],
    "st-dominic": ["st. dominic", "são domingos", "sao domingos"],
    "mount-fortress": ["mount fortress", "fortaleza do monte"],
    "na-tcha-temple": ["na tcha temple", "templo de na tcha"],
    "lilau-square": ["lilau square", "largo do lilau"],
    "st-lawrence": ["st. lawrence", "são lourenço", "sao lourenco"],
    "dom-pedro-v": ["d. pedro v theatre", "dom pedro v", "teatro d. pedro v"],
    "st-joseph": ["st. joseph", "são josé", "sao jose"],
    "st-anthony": ["st. anthony", "santo antónio", "santo antonio"],
    "camoes-garden": ["camoes garden", "camões garden", "jardim de camões"],
    "leal-senado": ["leal senado", "edifício do leal senado"],
    "cathedral": ["cathedral", "sé", "se cathedral"],
    "st-augustine": ["st. augustine", "santo agostinho"],
    "moorish-barracks": ["moorish barracks", "quartel dos mouros"],
}

GATEWAY_EN = {
    "border gate": (22.2135, 113.5460),
    "gongbei": (22.2150, 113.5450),
    "hzm bridge": (22.2050, 113.5730),
    "outer harbour ferry": (22.1960, 113.5560),
    "taipa ferry": (22.1630, 113.5710),
    "airport": (22.1590, 113.5750),
    "venetian": (22.1460, 113.5600),
    "cotai": (22.1480, 113.5620),
}


def find_site_intl(kb, text: str) -> dict | None:
    low = text.lower()
    for sid, names in ALIASES.items():
        if any(n in low for n in names):
            return next((s for s in kb.sites if s["id"] == sid), None)
    return kb.find_site(text)


def _hits(text: str, kb) -> list[dict]:
    low = text.lower()
    out: list[tuple[int, int, dict]] = []
    for sid, names in ALIASES.items():
        for n in names:
            i = low.find(n)
            if i >= 0:
                s = next((x for x in kb.sites if x["id"] == sid), None)
                if s:
                    out.append((i, len(n), {"name": SITES.get(sid, {}).get("name", s["name"]),
                                            "coord": tuple(s["coord"]), "site": s}))
                break
    for gw, coord in GATEWAY_EN.items():
        i = low.find(gw)
        if i >= 0:
            out.append((i, len(gw), {"name": gw.title(), "coord": coord, "site": None}))
    out.sort(key=lambda x: (x[0], -x[1]))
    picked, last = [], -1
    for i, length, obj in out:
        if i < last:
            continue
        picked.append(obj)
        last = i + length
    return picked


def _src(title: str, section: str, url: str = "") -> dict:
    return {"title": title, "section": section, "url": url}


def site_answer(kb, site: dict) -> dict | None:
    en = SITES.get(site["id"])
    if not en:
        return None
    t = site.get("tourism") or {}
    md = [
        f"### {en['name']}",
        en["summary"],
        "",
        "**What to look for**",
    ]
    for h in en["highlights"]:
        md.append(f"- {h}")
    md += [
        "",
        f"**Crowd**: {en['crowd']}｜Best time: {t.get('best_time', 'early morning')}｜Suggested stay: {t.get('duration', '40 min')}",
        "",
        f"**Protection note**: {en['tip']}",
    ]
    return {
        "intent": "site",
        "answer": "\n".join(md),
        "sources": [_src(en["name"], "Heritage card", site.get("source", ""))],
        "followups": [f"Tell me more about {en['name']}", f"Is {en['name']} crowded?", "How do I get there from A-Ma Temple?"],
    }


def deep_answer(kb, site: dict) -> dict | None:
    d = DEEP.get(site["id"])
    if not d:
        return None
    en = SITES[site["id"]]
    md = [f"### {en['name']}"]
    if d.get("hook"):
        md += [f"> {d['hook']}", ""]
    if d.get("see"):
        md.append("**Look first**")
        for s in d["see"]:
            md.append(f"- **{s['spot']}**: {s['detail']}")
        md.append("")
    if d.get("timeline"):
        md.append("**What it went through**")
        for t in d["timeline"]:
            md.append(f"- {t['year']}: {t['event']}")
        md.append("")
    if d.get("myths"):
        md.append("**Legend, misconception, fact**")
        for m in d["myths"]:
            md.append(f"- [{m['tag']}] {m['claim']} — {m['truth']}")
        md.append("")
    if d.get("voices"):
        md.append("**Who says what**")
        for v in d["voices"]:
            md.append(f"- **{v['who']}**: {v['text']} ({v.get('source','')})")
        md.append("")
    p = d.get("pressure") or {}
    if p:
        md.append("**Protection**")
        if p.get("now"):
            md.append(f"- Now: {p['now']}")
        if p.get("action"):
            md.append(f"- What you can do: {p['action']}")
        md.append("")
    c = d.get("crowd") or {}
    if c:
        md.append("**Crowd & timing**")
        md.append(f"- {c.get('level','')}｜peak {c.get('peak','')}｜quiet {c.get('quiet','')}")
        if c.get("advice"):
            md.append(f"- {c['advice']}")
        md.append("")
    if d.get("quote"):
        md += [f"> {d['quote']}", ""]
    return {
        "intent": "deep",
        "answer": "\n".join(md),
        "sources": [_src("Macao Cultural Heritage", "Official", "https://www.culturalheritage.mo/gb/detail/101789"),
                    _src("Historic Centre of Macao", "World Heritage", "https://www.wh.gov.mo/webcontent/cn/2")],
        "followups": ["What legends surround this place?", "Is it crowded?", "What else is nearby?"],
    }


def _dist_en(m: float) -> str:
    return f"{m/1000:.1f} km" if m >= 1000 else f"{round(m/10)*10} m"


def trip_answer(kb, query: str) -> dict | None:
    hits = _hits(query, kb)
    if len(hits) < 2:
        return None
    origin, dest = hits[0], hits[1]
    a, b = origin["coord"], dest["coord"]
    m = haversine(a, b)
    via = corridor_sites(kb.sites, a, b)
    en = SITES.get(dest["site"]["id"], {}) if dest.get("site") else {}
    dest_name = en.get("name", dest["name"])

    if m <= 1200:
        rec = f"Walking is best: {_dist_en(m)}, about {walk_minutes(m)} minutes."
    elif m <= 3000:
        rec = f"About {walk_minutes(m)} minutes on foot, or {taxi_minutes(m)} minutes by taxi."
    else:
        rec = f"Take a bus or taxi — walking would take {walk_minutes(m)} minutes."

    md = [f"### From {origin['name']} to {dest_name}",
          f"**{_dist_en(m)} as the crow flies.** {rec}", "",
          "**Three ways**",
          f"- **Walk**: {walk_minutes(m)} min, free. Cobblestones and slopes — wear grippy shoes.",
          f"- **Bus**: about {bus_minutes(m)} min including waiting, ~MOP 6.",
          f"- **Taxi**: about {taxi_minutes(m)} min, flagfall ~MOP 21."]
    if m <= 1200:
        md.append("- A taxi for this distance is usually not worth it.")
    if via:
        via_names = [SITES.get(s["id"], {}).get("name", s["name"]) for s in via]
        md += ["", "**On the way**: " + " → ".join(via_names) + ". Pick one, spend 15 minutes, and the walk gains a rhythm."]
    if en.get("highlights"):
        md += ["", "**When you arrive, look for**", f"- {en['highlights'][0]}", f"- {en['highlights'][1]}"]
    if en.get("crowd"):
        md += ["", f"**Crowd**: {en['crowd']}.", f"**Protection note**: {en.get('tip','')}"]
    return {
        "intent": "navigate",
        "answer": "\n".join(md),
        "sources": [_src(dest_name, "Heritage card",
                         dest["site"].get("source", "") if dest.get("site") else "")],
        "followups": [f"Tell me more about {dest_name}", "Where is it quieter?", "Plan a half-day route"],
        "map": {
            "origin": {"name": origin["name"], "coord": list(a)},
            "dest": {"name": dest_name, "coord": list(b)},
            "via": [{"name": SITES.get(s["id"], {}).get("name", s["name"]), "coord": s["coord"]} for s in via],
            "distance_m": round(m), "walk_min": walk_minutes(m),
        },
    }


def customs_answer() -> dict:
    md = ["### In Macau, a few things are worth knowing", ""]
    for c in CUSTOMS:
        md.append(f"- **{c['title']}**: {c['detail']}")
    md += ["", "These are not arbitrary rules — they are the everyday courtesies that keep a very dense city working."]
    return {
        "intent": "life",
        "answer": "\n".join(md),
        "sources": [_src("Public Places Regulation, Road Traffic Law, Tobacco Control Law, Noise Law", "Legislation", "https://www.gov.mo/")],
        "followups": ["How do I use the buses?", "Where is it quieter?", "Plan a half-day route"],
    }


def crowd_answer() -> dict:
    md = [f"### {CROWD['title']}", "", CROWD["why"], "", "**How to alternate hot and cool**"]
    for p in CROWD["plan"]:
        md.append(f"- {p}")
    md += ["", f"**Protection note**: {CROWD['note']}"]
    return {
        "intent": "crowd",
        "answer": "\n".join(md),
        "sources": [_src("Historic Centre of Macao", "Space and carrying capacity", "https://www.wh.gov.mo/webcontent/cn/2")],
        "followups": ["Plan a hot-and-cool route", "How do I get to Rua de Cinco de Outubro?", "What is the quietest time at the Ruins?"],
    }


def answer_en(kb, query: str) -> dict | None:
    """Return an English answer for the covered intents, else None."""
    trip = trip_answer(kb, query)
    if trip:
        return trip

    lower = query.lower()
    if any(k in lower for k in ["rule", "law", "etiquette", "manners", "smok", "fine", "tip", "custom"]):
        return customs_answer()
    if any(k in lower for k in ["crowd", "busy", "quiet", "empty", "fewer people", "peak"]):
        return crowd_answer()

    site = find_site_intl(kb, query)
    if site:
        if any(k in lower for k in ["more", "detail", "story", "history", "legend", "myth", "why", "deep"]):
            return deep_answer(kb, site) or site_answer(kb, site)
        return site_answer(kb, site)
    return None
