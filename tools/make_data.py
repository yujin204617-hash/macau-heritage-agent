"""生成给老师看的数据表：data/澳门文化遗产数据总表.xlsx

包含：遗产清单、人流分级、交通距离矩阵、非遗清单、知识库统计、文献列表、数据来源。
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import geo  # noqa: E402
from app.kb import KnowledgeBase  # noqa: E402

BLUE = "1F4E79"
PAPER = "F2ECDD"
GOLD = "C9A227"
TERRA = "B4552D"

thin = Side(style="thin", color="E2D9C5")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)


def style_sheet(ws, headers, rows, widths, title=None):
    r0 = 1
    if title:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        c = ws.cell(row=1, column=1, value=title)
        c.font = Font(name="微软雅黑", size=14, bold=True, color=BLUE)
        c.alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 28
        r0 = 2

    for j, h in enumerate(headers, 1):
        c = ws.cell(row=r0, column=j, value=h)
        c.font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BLUE)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[r0].height = 24
    ws.freeze_panes = ws.cell(row=r0 + 1, column=1)

    for i, row in enumerate(rows, r0 + 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name="微软雅黑", size=10)
            c.alignment = Alignment(vertical="center", wrap_text=True)
            c.border = BORDER
            if (i - r0) % 2 == 0:
                c.fill = PatternFill("solid", fgColor=PAPER)

    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w


def main():
    kb = KnowledgeBase()
    wb = Workbook()

    # ---------------------------------------------------------------- 01 遗产
    ws = wb.active
    ws.title = "01 遗产清单"
    rows = []
    for i, s in enumerate(kb.sites, 1):
        p = s.get("protection", {})
        t = s.get("tourism", {})
        rows.append([
            i, s["name"], s.get("category", ""), s.get("era", ""), s.get("region", ""),
            t.get("crowd", ""), t.get("best_time", ""), t.get("duration", ""),
            p.get("status", "")[:80], s.get("source", ""),
        ])
    style_sheet(
        ws,
        ["序号", "名称", "类别", "年代", "区域", "人流强度", "最佳时段", "建议停留", "保护现状（摘要）", "官方来源"],
        rows, [6, 22, 12, 26, 10, 10, 16, 14, 60, 46],
        f"澳门历史城区 · {len(kb.sites)} 处遗产知识卡",
    )

    # ---------------------------------------------------------------- 02 人流
    ws = wb.create_sheet("02 人流分级")
    rows = []
    order = {"极高": 1, "高": 2, "中高": 3, "中": 4, "低": 5}
    for s in sorted(kb.sites, key=lambda x: order.get((x.get("tourism") or {}).get("crowd", "中"), 9)):
        d = kb.deep_by_id.get(s["id"], {})
        c = d.get("crowd", {})
        rows.append([
            s["name"], (s.get("tourism") or {}).get("crowd", ""),
            c.get("peak", (s.get("tourism") or {}).get("best_time", "")),
            c.get("quiet", ""), c.get("advice", (s.get("tourism") or {}).get("note", ""))[:60],
            "热区" if (s.get("tourism") or {}).get("crowd") in ("极高", "高", "中高") else "冷区",
        ])
    style_sheet(
        ws, ["名称", "人流强度", "高峰时段", "安静时段", "错峰建议", "分类"],
        rows, [22, 10, 22, 20, 56, 8],
        "人流分级（依据公开报道与现场观察的估算，非官方实时数据）",
    )

    # ---------------------------------------------------------------- 03 距离
    ws = wb.create_sheet("03 交通距离")
    nodes = [("关闸", geo.GATEWAYS["关闸"]), ("外港码头", geo.GATEWAYS["外港码头"]),
             ("澳门机场", geo.GATEWAYS["澳门机场"])]
    for sid in ["a-ma-temple", "senado-square", "ruins-st-paul", "mandarins-house",
                "guia-fortress", "rua-dos-erwanarios", "dom-pedro-v", "camoes-garden"]:
        s = next(x for x in kb.sites if x["id"] == sid)
        nodes.append((s["name"], tuple(s["coord"])))

    rows = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i], nodes[j]
            m = geo.haversine(a[1], b[1])
            rows.append([a[0], b[0], round(m), round(m / 1000, 2), geo.walk_minutes(m),
                         geo.bus_minutes(m), geo.taxi_minutes(m),
                         "步行" if m <= 1200 else ("步行/巴士" if m <= 3000 else "巴士/出租车")])
    style_sheet(
        ws, ["起点", "终点", "直线距离(米)", "距离(公里)", "步行(分钟)", "巴士(分钟)", "出租(分钟)", "建议方式"],
        rows, [20, 20, 14, 12, 12, 12, 12, 14],
        "主要点位距离与时间（直线距离 × 1.3 绕路系数；巴士含候车）",
    )

    # ---------------------------------------------------------------- 04 非遗
    ws = wb.create_sheet("04 非遗清单")
    rows = []
    for i, x in enumerate(kb.ich, 1):
        rows.append([i, x["name"], x.get("level", ""), x.get("year", ""), x.get("category", ""),
                     x.get("summary", "")[:70], x.get("status", "")[:60]])
    style_sheet(
        ws, ["序号", "项目", "级别", "列入年份", "类别", "简介", "传承现状"],
        rows, [6, 24, 34, 10, 16, 60, 50],
        "澳门非物质文化遗产（知识库收录 16 项；官方清单 98 项、名录 24 项、国家级 11 项）",
    )

    # ---------------------------------------------------------------- 05 知识库
    ws = wb.create_sheet("05 知识库统计")
    stats = kb.stats_of()
    rows = [
        ["景点知识卡", stats["sites"], "knowledge/sites.json"],
        ["深度档案", stats["deep"], "knowledge/deep/sites_deep.json"],
        ["美食卡", stats["food"], "knowledge/food.json"],
        ["非遗项目", stats["ich"], "knowledge/ich.json"],
        ["保护议题", stats["policies"], "knowledge/protection.json"],
        ["旅游数据", stats["stats"], "knowledge/tourism.json"],
        ["街道卡", stats["streets"], "knowledge/life/streets.json"],
        ["社会准则", stats["customs"], "knowledge/life/customs.json"],
        ["居民记忆", stats["memory"], "knowledge/life/memory.json"],
        ["主题叙事线", stats["storylines"], "knowledge/deep/storylines.json"],
        ["学术观点卡", stats["scholars"], "knowledge/deep/scholars.json"],
        ["长文解读", stats["docs"], "knowledge/docs/*.md"],
        ["可检索段落", stats["passages"], "启动时自动切分"],
    ]
    style_sheet(ws, ["内容类型", "数量", "文件位置"], rows, [20, 10, 42],
                "知识库结构（截至 2026-11-11）")

    # ---------------------------------------------------------------- 06 文献
    ws = wb.create_sheet("06 文献列表")
    rows = []
    for i, s in enumerate(kb.scholars, 1):
        rows.append([i, s["scholar"], s["work"], s["year"], s["venue"], s["claim"][:90]])
    for extra in [
        ("王晓光等", "文化遗产智能计算的肇始与趋势——欧洲时光机案例分析", "2022", "中国图书馆学报", "文化遗产智能计算的概念与五条经验进路"),
        ("张晋朝等", "具身调节下文化遗产智能交互体验满意度影响机制研究", "2026", "暨南学报", "临场感三维度影响智能交互满意度"),
        ("蒲娇、张丽婷", "中国非遗学自主知识体系的生成基础与建构路径", "2026", "民族艺术研究", "非遗学的学术、学科、话语三体系"),
        ("马盛德", "以典型案例讲好中国故事：非物质文化遗产保护的中国实践", "2026", "云南民族大学学报", "非遗保护对象是传承能力，主体是社区与传承人"),
    ]:
        if not any(x[1] == extra[0] and x[2] == extra[1] for x in rows):
            rows.append([len(rows) + 1, *extra])
    style_sheet(ws, ["序号", "作者", "文献", "年份", "期刊", "核心观点"], rows, [6, 16, 60, 8, 26, 60],
                "参考文献（14 篇，含澳门研究与国际/国内理论）")

    # ---------------------------------------------------------------- 07 来源
    ws = wb.create_sheet("07 数据来源")
    rows = [
        ["澳门历史城区范围、标准、OUV", "澳门特别行政区政府文化遗产网", "https://www.wh.gov.mo/webcontent/cn/2"],
        ["景点与非遗名录", "澳门文化遗产网", "https://www.culturalheritage.mo/gb/detail/101789"],
        ["2024/2025 旅客数据", "澳门新闻局 / 统计暨普查局", "https://www.gcs.gov.mo/"],
        ["第 4/2024 号行政法规", "澳门特别行政区政府", "https://www.gov.mo/zh-hant/news/1067709/"],
        ["监测中心", "澳门新闻局", "https://www.gcs.gov.mo/news/detail/zh-hans/N22KPtNyOA"],
        ["澳门研究文献", "中国知网（CNKI）", "《旅游学刊》《中国文化遗产》《美术学报》等"],
    ]
    style_sheet(ws, ["内容", "来源", "链接"], rows, [34, 34, 60],
                "数据来源（关键数字均来自官方渠道；学术观点单独标注）")

    out = ROOT / "data" / "澳门文化遗产数据总表.xlsx"
    out.parent.mkdir(exist_ok=True)
    wb.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
