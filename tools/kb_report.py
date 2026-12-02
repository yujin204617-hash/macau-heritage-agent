"""知识库体检：统计规模、检查重复、缺来源、可疑数字。

    python tools/kb_report.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.kb import KnowledgeBase  # noqa: E402


def chars(obj) -> int:
    return len(re.sub(r"\s", "", json.dumps(obj, ensure_ascii=False)))


def main() -> None:
    kb = KnowledgeBase()
    groups = {
        "遗产": kb.sites,
        "深度档案": kb.deep,
        "非遗": kb.ich,
        "美食": kb.food,
        "保护议题": kb.policies,
        "街道": kb.streets,
        "社会准则": kb.customs,
        "居民记忆": kb.memory,
        "叙事线": kb.storylines,
        "学术卡": kb.scholars,
        "FAQ": kb.faq,
    }
    total = 0
    print("=" * 62)
    print(f"{'类别':<10}{'条目':>6}{'字符':>10}{'缺来源':>8}")
    print("-" * 62)
    for name, items in groups.items():
        n = len(items)
        c = chars(items)
        total += c
        miss = sum(1 for x in items if not (x.get("source") or x.get("sources")))
        print(f"{name:<10}{n:>6}{c:>10}{miss:>8}")

    docs_chars = sum(len(re.sub(r"\s", "", d["body"])) for d in kb.docs)
    total += docs_chars
    print(f"{'长文':<10}{len(kb.docs):>6}{docs_chars:>10}{'':>8}")
    print("-" * 62)
    print(f"合计字符（去空白）：{total:,}　≈ {total/10000:.1f} 万字")
    print(f"可检索段落：{kb.index.size}")
    print(f"重复 id：{_dups(kb)}")
    print("=" * 62)


def _dups(kb) -> int:
    total = 0
    for group in (kb.sites, kb.deep, kb.ich, kb.food, kb.policies, kb.streets, kb.storylines, kb.scholars, kb.faq):
        ids = [x.get("id") for x in group]
        total += len(ids) - len(set(ids))
    return total


if __name__ == "__main__":
    main()
