"""冒烟测试：不启服务，直接验证知识库、应答与路线。

    python tools/smoke_test.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import llm  # noqa: E402
from app.kb import KnowledgeBase  # noqa: E402
from app.planner import THEMES, build_route  # noqa: E402

FAIL = []


def check(cond: bool, msg: str) -> None:
    print(("  ✔ " if cond else "  ✘ ") + msg)
    if not cond:
        FAIL.append(msg)


def main() -> None:
    print("1. 知识库装载")
    kb = KnowledgeBase()
    stats = kb.stats_of()
    print("   ", stats)
    check(stats["sites"] >= 20, "景点卡 ≥ 20")
    check(stats["ich"] >= 16, "非遗 ≥ 16")
    check(stats["passages"] >= 140, "检索段落 ≥ 140")
    check(all(s.get("source") for s in kb.sites), "每处景点都有来源")
    check(all(s.get("coord") for s in kb.sites), "每处景点都有坐标（路线需要）")

    print("2. 检索与意图")
    cases = [
        ("大三巴有什么看点", "site", "大三巴牌坊"),
        ("葡挞怎么来的", "food", "葡式蛋挞"),
        ("澳门有多少非遗", "ich", None),
        ("游客太多怎么办", "protection", None),
        ("2025 年有多少游客", "stats", None),
        ("帮我排半日路线", "route", None),
        ("量子力学是什么", "unknown", None),
    ]
    for q, expect, name in cases:
        hits = kb.search(q, k=3)
        ans = llm.offline_answer(kb, q)
        ok = ans["intent"] == expect and bool(ans["answer"])
        if name:
            ok = ok and hits and hits[0][0].title == name
        print(f"    [{q}] → {ans['intent']} / {hits[0][0].title if hits else '无'}")
        check(ok, f"意图与召回正确：{q}")

    print("3. 路线规划")
    for theme in THEMES:
        for days in (0.5, 1, 2):
            plan = build_route(kb, theme=theme, days=days, pace="标准")
            ok = bool(plan["days"]) and all(d["blocks"] for d in plan["days"])
            check(ok, f"{theme} / {days} 天 生成成功（{plan['days'][0]['end_time']} 结束）")

    print("4. 答案均带来源或明确拒答")
    for q in ["大三巴要门票吗", "澳门美食有哪些", "保护与开发怎么平衡"]:
        ans = llm.offline_answer(kb, q)
        check(bool(ans["sources"]) or ans["intent"] == "unknown", f"来源检查：{q}")

    print()
    if FAIL:
        print(f"失败 {len(FAIL)} 项：")
        for f in FAIL:
            print(" -", f)
        sys.exit(1)
    print("全部通过。")


if __name__ == "__main__":
    main()
