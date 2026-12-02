"""知识库装载：把 JSON 结构卡 + Markdown 长文统一切成 Passage。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .rag import BM25Index, Passage

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "knowledge"


def _load_json(name: str) -> list[dict]:
    path = KB_DIR / name
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _load_json_any(name: str, default):
    path = KB_DIR / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _merge(*groups) -> list[dict]:
    """按 id 合并多组条目，先出现的优先（基础库优先，扩展库补充）。"""
    out, seen = [], set()
    for group in groups:
        for item in group:
            key = item.get("id") or item.get("name")
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
    return out


def _join(items) -> str:
    if not items:
        return ""
    return "；".join(str(x) for x in items)


class KnowledgeBase:
    def __init__(self) -> None:
        self.sites: list[dict] = _merge(
            _load_json("sites.json"),
            _load_json("expand/sites_extra.json"),
            _load_json("expand/sites_extra2.json"),
        )
        self.food: list[dict] = _merge(
            _load_json("food.json"),
            _load_json("expand/food_extra.json"),
            _load_json("expand/food_extra2.json"),
        )
        self.ich: list[dict] = _merge(
            _load_json("ich.json"),
            _load_json("expand/ich_extra.json"),
            _load_json("expand/ich_extra2.json"),
        )
        self.ich_practice: dict = _load_json_any("ich_practice.json", {"projects": [], "places": []})
        self.policies: list[dict] = _merge(
            _load_json("protection.json"),
            _load_json("expand/policies_extra.json"),
        )
        self.stats: list[dict] = _load_json("tourism.json")
        self.docs: list[dict] = self._load_docs()
        self.faq: list[dict] = _load_json("expand/faq.json")

        # 深度档案与民生内容
        self.deep: list[dict] = _merge(
            _load_json("deep/sites_deep.json"),
            _load_json("expand/deep_extra.json"),
        )
        self.storylines: list[dict] = _merge(
            _load_json("deep/storylines.json"),
            _load_json("expand/storylines_extra.json"),
        )
        self.scholars: list[dict] = _merge(
            _load_json("deep/scholars.json"),
            _load_json("expand/scholars_extra.json"),
        )
        self.streets: list[dict] = _merge(
            _load_json("life/streets.json"),
            _load_json("expand/streets_extra.json"),
            _load_json("expand/streets_extra2.json"),
        )
        self.customs: list[dict] = _load_json("life/customs.json")
        self.memory: list[dict] = _load_json("life/memory.json")
        self.transport: dict = _load_json_any("life/transport.json", {})
        self.deep_by_id: dict[str, dict] = {d["id"]: d for d in self.deep}

        self.index = BM25Index()
        self.index.add(self._passages())
        self.by_name: dict[str, dict] = {}
        for s in self.sites:
            for key in [s["name"], *s.get("alias", [])]:
                self.by_name[key] = s

    # ------------------------------------------------------------------ 文档
    def _load_docs(self) -> list[dict]:
        docs = []
        for path in sorted((KB_DIR / "docs").glob("*.md")):
            raw = path.read_text(encoding="utf-8")
            meta, body = self._split_front_matter(raw)
            docs.append(
                {
                    "id": path.stem,
                    "title": meta.get("title", path.stem),
                    "source": meta.get("source", ""),
                    "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
                    "body": body,
                }
            )
        return docs

    @staticmethod
    def _split_front_matter(raw: str) -> tuple[dict, str]:
        if not raw.startswith("---"):
            return {}, raw
        end = raw.find("\n---", 3)
        if end == -1:
            return {}, raw
        head, body = raw[3:end], raw[end + 4 :]
        meta = {}
        for line in head.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        return meta, body.strip()

    # ---------------------------------------------------------------- Passage
    def _passages(self) -> list[Passage]:
        out: list[Passage] = []

        for s in self.sites:
            base = f"site:{s['id']}"
            out.append(
                Passage(
                    pid=f"{base}:intro",
                    title=s["name"],
                    section="概况与看点",
                    text=f"{s['name']}，{s.get('era','')}。{s.get('summary','')} 看点：{_join(s.get('highlights'))}",
                    source=s.get("source", ""),
                    tags=[s.get("category", ""), s.get("region", "")],
                    kind="site",
                )
            )
            out.append(
                Passage(
                    pid=f"{base}:heritage",
                    title=s["name"],
                    section="遗产价值",
                    text=f"{s['name']}的文化遗产价值：{s.get('heritage_value','')}",
                    source=s.get("source", ""),
                    tags=["遗产价值", s.get("category", "")],
                    kind="site",
                )
            )
            p = s.get("protection", {})
            out.append(
                Passage(
                    pid=f"{base}:protection",
                    title=s["name"],
                    section="保护现状与风险",
                    text=(
                        f"{s['name']}的保护现状：{p.get('status','')} "
                        f"管理措施：{_join(p.get('measures'))} "
                        f"主要风险：{_join(p.get('risks'))} "
                        f"游客提示：{p.get('tip','')}"
                    ),
                    source=p.get("source", s.get("source", "")),
                    tags=["保护", "风险", "管理"],
                    kind="site",
                )
            )
            t = s.get("tourism", {})
            out.append(
                Passage(
                    pid=f"{base}:visit",
                    title=s["name"],
                    section="参观实用信息",
                    text=(
                        f"{s['name']}参观信息：建议停留{t.get('duration','')}，"
                        f"最佳时段{t.get('best_time','')}，人流强度{t.get('crowd','')}。"
                        f"{t.get('note','')}"
                    ),
                    source=s.get("source", ""),
                    tags=["开放时间", "门票", "交通", "人流"],
                    kind="site",
                )
            )

        for f in self.food:
            out.append(
                Passage(
                    pid=f"food:{f['id']}",
                    title=f["name"],
                    section="美食与文化",
                    text=(
                        f"{f['name']}：{f.get('story','')} 文化意义：{f.get('culture','')} "
                        f"去哪吃：{_join(f.get('where'))} 价格参考：{f.get('price','')}"
                    ),
                    source=f.get("source", ""),
                    tags=["美食", *f.get("tags", [])],
                    kind="food",
                )
            )

        for i in self.ich:
            out.append(
                Passage(
                    pid=f"ich:{i['id']}",
                    title=i["name"],
                    section="非物质文化遗产",
                    text=(
                        f"{i['name']}（{i.get('level','')}，{i.get('year','')}）："
                        f"{i.get('summary','')} 传承现状：{i.get('status','')} "
                        f"游客如何体验：{i.get('experience','')}"
                    ),
                    source=i.get("source", ""),
                    tags=["非遗", i.get("category", "")],
                    kind="ich",
                )
            )

        for p in self.ich_practice.get("projects", []):
            out.append(
                Passage(
                    pid=f"ichp:{p.get('no')}",
                    title=p.get("name", ""),
                    section="非遗实践地点",
                    text=(
                        f"{p.get('name','')}（{p.get('batch','')} 年，{p.get('scope','')}）："
                        f"官方实践地点：{p.get('official_place','')} "
                        f"地址类型：{p.get('address_type','')}；可核实地址：{p.get('address','')} "
                        f"说明：{p.get('address_note','')} 现状：{p.get('open_status','')}"
                    ),
                    source=p.get("project_url") or p.get("address_url", ""),
                    tags=["非遗", "实践地点", "地址"],
                    kind="ich",
                )
            )
        for place in self.ich_practice.get("places", []):
            out.append(
                Passage(
                    pid=f"ichplace:{place.get('no')}",
                    title=place.get("name", ""),
                    section="非遗实践场所",
                    text=(
                        f"{place.get('name','')}，地址：{place.get('address','')}。"
                        f"对应非遗项目：{place.get('projects','')}。备注：{place.get('note','')}"
                    ),
                    source=place.get("url", ""),
                    tags=["非遗", "场所", "地址"],
                    kind="ich",
                )
            )

        for p in self.policies:
            out.append(
                Passage(
                    pid=f"policy:{p['id']}",
                    title=p["title"],
                    section=p.get("type", "保护议题"),
                    text=f"{p.get('summary','')} 争议与讨论：{p.get('debate','')} 可行建议：{_join(p.get('suggestions'))}",
                    source=p.get("source", ""),
                    tags=["保护", "政策", *p.get("tags", [])],
                    kind="policy",
                )
            )

        for d in self.docs:
            for idx, (section, text) in enumerate(self._split_markdown(d["body"])):
                if len(text) < 40:
                    continue
                out.append(
                    Passage(
                        pid=f"doc:{d['id']}:{idx}",
                        title=d["title"],
                        section=section,
                        text=text,
                        source=d["source"],
                        tags=d["tags"],
                        kind="doc",
                    )
                )

        # ---------------- 深度档案（细节 / 历史 / 辨析 / 多声部 / 保护 / 人流）
        for d in self.deep:
            base = f"deep:{d['id']}"
            if d.get("see"):
                out.append(Passage(
                    pid=f"{base}:see", title=d["name"], section="现场细节",
                    text=f"{d['name']}现场看什么：" + "；".join(f"{x['spot']}——{x['detail']}" for x in d["see"]),
                    source=(d.get("sources") or [{}])[0].get("url", ""), tags=["细节", "看点", "现场"], kind="deep",
                ))
            if d.get("timeline"):
                out.append(Passage(
                    pid=f"{base}:history", title=d["name"], section="历史脉络",
                    text=f"{d['name']}的历史：" + "；".join(f"{t['year']} {t['event']}" for t in d["timeline"]),
                    source=(d.get("sources") or [{}])[0].get("url", ""), tags=["历史", "年代"], kind="deep",
                ))
            if d.get("myths"):
                out.append(Passage(
                    pid=f"{base}:myth", title=d["name"], section="传说与史实辨析",
                    text=f"关于{d['name']}的传说与误传：" + "；".join(
                        f"有人以为「{m['claim']}」，其实是：{m['truth']}（{m.get('tag','')}）" for m in d["myths"]),
                    source=(d.get("sources") or [{}])[0].get("url", ""), tags=["传说", "误传", "史实", "辨析"], kind="deep",
                ))
            if d.get("voices"):
                out.append(Passage(
                    pid=f"{base}:voices", title=d["name"], section="多声部：官方、学者、居民",
                    text=f"不同的人怎么看{d['name']}：" + "；".join(
                        f"{v['who']}认为：{v['text']}" for v in d["voices"]),
                    source=(d.get("sources") or [{}])[0].get("url", ""), tags=["居民", "学者", "官方", "多声部"], kind="deep",
                ))
            p = d.get("pressure") or {}
            if p:
                out.append(Passage(
                    pid=f"{base}:pressure", title=d["name"], section="保护压力与游客行为",
                    text=f"{d['name']}的保护：{p.get('now','')} 数据：{p.get('data','')} 游客可以：{p.get('action','')}",
                    source=(d.get("sources") or [{}])[0].get("url", ""), tags=["保护", "风险", "人流", "承载"], kind="deep",
                ))
            c = d.get("crowd") or {}
            if c:
                out.append(Passage(
                    pid=f"{base}:crowd", title=d["name"], section="人流与时段",
                    text=f"{d['name']}人流：强度{c.get('level','')}，高峰{c.get('peak','')}，安静时段{c.get('quiet','')}。建议：{c.get('advice','')}",
                    source="", tags=["人流", "错峰", "冷门"], kind="deep",
                ))

        # ---------------- 街道与民生
        for st in self.streets:
            out.append(Passage(
                pid=f"street:{st['id']}", title=st["name"], section=f"街道 · {st.get('type','')}",
                text=f"{st['name']}：{st.get('summary','')} {st.get('detail','')} 人流：{st.get('crowd','')}。提示：{st.get('tip','')}",
                source=st.get("source", ""), tags=["街道", "民生", "社区"], kind="life",
            ))

        for c in self.customs:
            out.append(Passage(
                pid=f"custom:{c['id']}", title=c["title"], section="社会准则与法规",
                text=f"{c['title']}：{c['detail']} 为什么：{c['why']}",
                source="https://www.gov.mo/", tags=["规矩", "法规", "礼仪", "本地"], kind="life",
            ))

        for m in self.memory:
            out.append(Passage(
                pid=f"memory:{m['id']}", title=f"居民记忆 · {m['place']}", section=m["who"],
                text=f"{m['place']}的居民记忆：{m['memory']}（来源：{m['source']}）",
                source="", tags=["居民", "记忆", "社区", "口述"], kind="life",
            ))

        for f in self.faq:
            out.append(Passage(
                pid=f"faq:{f['id']}", title=f.get("q", "实用问答"), section="实用问答",
                text=f"问：{f.get('q','')} 答：{f.get('a','')}",
                source=f.get("source", ""), tags=["FAQ", *f.get("tags", [])], kind="faq",
            ))

        for line in self.storylines:
            out.append(Passage(
                pid=f"line:{line['id']}", title=line["title"], section=f"主题叙事 · {line.get('theme','')}",
                text=f"{line['title']}（{line.get('subtitle','')}）：{line['narrative']}",
                source=line.get("source", ""), tags=["叙事线", "路线", "主题", line.get("theme", "")], kind="story",
            ))

        for s in self.scholars:
            out.append(Passage(
                pid=f"scholar:{s['id']}", title=f"学术观点 · {s['scholar']}", section=s["work"],
                text=f"{s['scholar']}（{s['year']}）认为：{s['claim']} 对本项目的启示：{s['implication']}",
                source="", tags=["学术", "研究", "观点", s["venue"]], kind="scholar",
            ))
        return out

    @staticmethod
    def _split_markdown(body: str) -> list[tuple[str, str]]:
        """按二级标题切段；过长再按段落切。"""
        chunks: list[tuple[str, str]] = []
        current = "正文"
        buf: list[str] = []
        for line in body.splitlines():
            if line.startswith("## "):
                if buf:
                    chunks.append((current, "\n".join(buf).strip()))
                current = line[3:].strip()
                buf = []
            else:
                buf.append(line)
        if buf:
            chunks.append((current, "\n".join(buf).strip()))

        out: list[tuple[str, str]] = []
        for section, text in chunks:
            text = re.sub(r"\n{2,}", "\n", text).strip()
            if len(text) <= 420:
                out.append((section, text))
                continue
            paras = [p.strip() for p in text.split("\n") if p.strip()]
            buf = ""
            for para in paras:
                if len(buf) + len(para) > 420 and buf:
                    out.append((section, buf.strip()))
                    buf = para
                else:
                    buf += "\n" + para
            if buf.strip():
                out.append((section, buf.strip()))
        return out

    # ------------------------------------------------------------------ 查询
    def search(self, query: str, k: int = 5, kind: str | None = None):
        return self.index.search(query, k=k, kind=kind)

    def find_site(self, text: str) -> dict | None:
        """从提问里识别景点名，做结构化回答。"""
        best, best_len = None, 0
        for name in self.by_name:
            if name and name in text and len(name) > best_len:
                best, best_len = self.by_name[name], len(name)
        return best

    def find_food(self, text: str) -> dict | None:
        for f in self.food:
            for key in [f["name"], *f.get("alias", [])]:
                if key and key in text:
                    return f
        return None

    def find_ich(self, text: str) -> dict | None:
        for i in self.ich:
            for key in [i["name"], *i.get("alias", [])]:
                if key and key in text:
                    return i
        return None

    def stats_of(self) -> dict:
        return {
            "sites": len(self.sites),
            "food": len(self.food),
            "ich": len(self.ich),
            "policies": len(self.policies),
            "stats": len(self.stats),
            "docs": len(self.docs),
            "deep": len(self.deep),
            "streets": len(self.streets),
            "customs": len(self.customs),
            "memory": len(self.memory),
            "storylines": len(self.storylines),
            "scholars": len(self.scholars),
            "faq": len(self.faq),
            "ich_places": len(self.ich_practice.get("places", [])),
            "ich_projects": len(self.ich_practice.get("projects", [])),
            "passages": self.index.size,
        }
