"""轻量中文检索：BM25 + 字符二元组（bigram）。

设计目标
--------
1. 零第三方依赖：只用 Python 标准库，课堂任何机器 `python run.py` 即可跑。
2. 面向中文：中文没有空格分词，用「字符二元组」代替词，召回稳定且无需词典。
3. 可解释：每个段落都带 doc / section / source，回答里能标注来源，抑制幻觉。

为什么不用向量库？
----------------
课程演示场景下，知识库规模约 10 万字，BM25 的召回已经足够；向量模型要么依赖
网络下载，要么拖慢启动，反而增加现场风险。我们选择「先能跑、再能扩」。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterable

CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
LATIN_RE = re.compile(r"[a-zA-Z0-9]+")

# 高频虚词：单独出现时不提供信息量
STOP_CHARS = set("的了是在和与及或就都而也很不有为对从到把被这那哪什么怎么如何吗呢吧啊呀嘛我你他她它们个之其以于着过又还但只更最")

# 口语 -> 书面语/别名，解决"游客怎么问"和"资料怎么写"之间的词差
SYNONYMS: dict[str, list[str]] = {
    "大三巴": ["圣保禄", "牌坊", "三巴"],
    "世遗": ["世界遗产", "历史城区"],
    "葡挞": ["葡式蛋挞", "蛋挞"],
    "蛋塔": ["蛋挞"],
    "非遗": ["非物质文化遗产"],
    "土生菜": ["土生葡人美食", "土生葡菜"],
    "妈阁": ["妈祖", "天后"],
    "灯塔": ["东望洋", "松山"],
    "炮台": ["大炮台", "东望洋炮台"],
    "手信": ["杏仁饼", "伴手礼"],
    "保护": ["保育", "修复", "监测"],
    "人多": ["拥挤", "客流", "承载力"],
    "游客太多": ["承载力", "拥挤", "人流", "分流"],
    "人太多": ["承载力", "拥挤", "人流", "分流"],
    "太挤": ["拥挤", "承载力", "人流"],
    "怎么玩": ["路线", "行程"],
    "一日游": ["路线", "行程"],
}


def normalize(text: str) -> str:
    text = text.lower()
    # 全角转半角（数字、字母）
    out = []
    for ch in text:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif ch == "\u3000":
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def tokenize(text: str) -> list[str]:
    """中文取 bigram + 单字，英文/数字取整词。"""
    text = normalize(text)
    tokens: list[str] = []

    for chunk in CJK_RE.findall(text):
        # 单字：保留实词，去掉纯虚词
        for ch in chunk:
            if ch not in STOP_CHARS:
                tokens.append(ch)
        # 二元组：中文检索的主力特征
        for i in range(len(chunk) - 1):
            tokens.append(chunk[i : i + 2])

    for word in LATIN_RE.findall(text):
        if len(word) > 1:
            tokens.append(word)

    return tokens


def expand_query(query: str) -> str:
    """把口语别名补进查询串，提高召回。"""
    q = normalize(query)
    extra: list[str] = []
    for key, alts in SYNONYMS.items():
        if key in q:
            extra.extend(alts)
    if extra:
        q = q + " " + " ".join(extra)
    return q


@dataclass
class Passage:
    """知识库的最小检索单元。"""

    pid: str
    title: str          # 文档标题，如「大三巴牌坊」
    section: str        # 小节，如「保护现状」
    text: str
    source: str = ""    # 可点击的来源 URL
    tags: list[str] = field(default_factory=list)
    kind: str = "doc"   # site / food / ich / policy / doc

    def to_dict(self) -> dict:
        return {
            "id": self.pid,
            "title": self.title,
            "section": self.section,
            "text": self.text,
            "source": self.source,
            "tags": self.tags,
            "kind": self.kind,
        }


class BM25Index:
    """BM25（Okapi）实现，约 60 行，便于课堂讲解。"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.passages: list[Passage] = []
        self.tf: list[dict[str, int]] = []
        self.lengths: list[int] = []
        self.avgdl: float = 0.0
        self.idf: dict[str, float] = {}
        self.titles: list[list[str]] = []

    def add(self, passages: Iterable[Passage]) -> None:
        for p in passages:
            # 标题与小节加权：重复加入，等价于提高其词频
            body = tokenize(p.text)
            head = tokenize(p.title + " " + p.section + " " + " ".join(p.tags))
            tokens = body + head * 3
            counts: dict[str, int] = {}
            for t in tokens:
                counts[t] = counts.get(t, 0) + 1
            self.passages.append(p)
            self.tf.append(counts)
            self.lengths.append(len(tokens))
            self.titles.append(head)
        self._build()

    def _build(self) -> None:
        n = len(self.passages)
        df: dict[str, int] = {}
        for counts in self.tf:
            for t in counts:
                df[t] = df.get(t, 0) + 1
        self.avgdl = sum(self.lengths) / max(n, 1)
        # BM25 的 idf，加 1 保证非负
        self.idf = {
            t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()
        }

    def search(self, query: str, k: int = 5, kind: str | None = None) -> list[tuple[Passage, float]]:
        q_tokens = tokenize(expand_query(query))
        if not q_tokens:
            return []
        q_set = set(q_tokens)
        scores: list[float] = []
        for i, counts in enumerate(self.tf):
            score = 0.0
            dl = self.lengths[i] or 1
            for t in q_set:
                f = counts.get(t)
                if not f:
                    continue
                idf = self.idf.get(t, 0.0)
                denom = f + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                score += idf * f * (self.k1 + 1) / denom
            # 标题命中额外加成，避免"正文顺带提到"压过"专门讲这个的段落"
            head_hits = len(q_set & set(self.titles[i][:40]))
            score += 0.35 * head_hits
            scores.append(score)

        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        out: list[tuple[Passage, float]] = []
        for i in order:
            if scores[i] <= 0:
                break
            p = self.passages[i]
            if kind and p.kind != kind:
                continue
            out.append((p, round(scores[i], 3)))
            if len(out) >= k:
                break
        return out

    def best_score(self, query: str) -> float:
        res = self.search(query, k=1)
        return res[0][1] if res else 0.0

    @property
    def size(self) -> int:
        return len(self.passages)


def coverage(query: str, text: str) -> float:
    """查询的核心二元组有多大比例出现在文本里。

    BM25 分数会被「什么」「怎么」这类高频词抬高，单看分数容易把无关问题
    误判成「有答案」。用一个覆盖率做二次校验，低于阈值就老实说不知道。
    """
    q = [t for t in tokenize(expand_query(query)) if len(t) == 2 and CJK_RE.fullmatch(t)]
    if not q:
        return 0.0
    q_set = set(q)
    body = set(tokenize(text))
    hit = len(q_set & body)
    return hit / len(q_set)
