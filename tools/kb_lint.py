"""知识库静态检查：JSON 可解析、id/名称重复、必需字段、空正文。

    python tools/kb_lint.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FILES = {
    "sites": ["knowledge/sites.json", "knowledge/expand/sites_extra.json", "knowledge/expand/sites_extra2.json"],
    "ich": ["knowledge/ich.json", "knowledge/expand/ich_extra.json", "knowledge/expand/ich_extra2.json"],
    "food": ["knowledge/food.json", "knowledge/expand/food_extra.json", "knowledge/expand/food_extra2.json"],
    "policies": ["knowledge/protection.json", "knowledge/expand/policies_extra.json"],
    "streets": ["knowledge/life/streets.json", "knowledge/expand/streets_extra.json", "knowledge/expand/streets_extra2.json"],
    "deep": ["knowledge/deep/sites_deep.json", "knowledge/expand/deep_extra.json"],
    "storylines": ["knowledge/deep/storylines.json", "knowledge/expand/storylines_extra.json"],
    "scholars": ["knowledge/deep/scholars.json", "knowledge/expand/scholars_extra.json"],
    "faq": ["knowledge/expand/faq.json"],
}

problems = 0
for kind, files in FILES.items():
    ids, names, texts = [], [], []
    for f in files:
        p = ROOT / f
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✘ {f}: JSON 解析失败 {e}")
            problems += 1
            continue
        if not isinstance(data, list):
            print(f"✘ {f}: 不是数组")
            problems += 1
            continue
        for item in data:
            ids.append(item.get("id"))
            names.append(item.get("name") or item.get("title") or item.get("q") or item.get("scholar"))
            body = "".join(str(v) for v in item.values() if isinstance(v, str))
            if len(body) < 60:
                print(f"△ {f}: {item.get('id')} 正文过短")
                problems += 1

    dup_id = [k for k, v in Counter(ids).items() if v > 1]
    dup_name = [k for k, v in Counter(names).items() if v > 1]
    if dup_id:
        print(f"✘ {kind} 重复 id: {dup_id[:8]}")
        problems += 1
    if dup_name and kind != "scholars":
        print(f"✘ {kind} 重复名称: {dup_name[:8]}")
        problems += 1
    print(f"{kind:<10} {len(ids):>4} 条  id 重复 {len(dup_id)}  名称重复 {len(dup_name)}")

print("\n问题数：", problems)
