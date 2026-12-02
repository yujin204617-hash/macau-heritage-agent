"""生成《澳遗智游》课程汇报 PPT（16:9，16 页，含讲稿备注）。

叙事线：选题由来（澳门历史）→ 遗产多样性 → 保护矛盾 → 保护框架 → 作品演进
        → 产品总览 → 三个演示 → 民生 → 技术 → 数据 → 评估 → 立场

运行：python tools/build_ppt.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT = ROOT / "澳门文化遗产智能体_澳遗智游_汇报.pptx"

sys.path.insert(0, str(ROOT))
from app.kb import KnowledgeBase  # noqa: E402

KB = KnowledgeBase()
S = KB.stats_of()
HOT = sum(1 for x in KB.sites if (x.get("tourism") or {}).get("crowd") in ("极高", "高", "中高"))
COLD = len(KB.sites) - HOT


def _kb_chars() -> int:
    """按内容统计（不含 JSON 键名与临时文件），与 tools/kb_report.py 口径一致。"""
    import json as _json

    total = 0
    groups = [KB.sites, KB.deep, KB.ich, KB.food, KB.policies, KB.streets,
              KB.customs, KB.memory, KB.storylines, KB.scholars, KB.faq]
    for g in groups:
        total += len(re.sub(r"\s", "", _json.dumps(g, ensure_ascii=False)))
    total += sum(len(re.sub(r"\s", "", d["body"])) for d in KB.docs)
    return total


KB_CHARS = _kb_chars()
KB_WAN = KB_CHARS / 10000

INK = RGBColor(0x1C, 0x1A, 0x17)
INK_SOFT = RGBColor(0x3D, 0x39, 0x31)
PAPER = RGBColor(0xFA, 0xF6, 0xEC)
PAPER2 = RGBColor(0xF0, 0xE9, 0xDA)
PAPER3 = RGBColor(0xE2, 0xD9, 0xC5)
BLUE = RGBColor(0x1F, 0x4E, 0x79)
BLUE_D = RGBColor(0x14, 0x36, 0x4F)
TERRA = RGBColor(0xB4, 0x55, 0x2D)
GOLD = RGBColor(0xC9, 0xA2, 0x27)
MUTED = RGBColor(0x75, 0x6C, 0x5B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

SERIF = "Noto Serif SC"
BODY = "Microsoft YaHei"

W, H = 13.333, 7.5
M = 0.72
CW = W - 2 * M

prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]


def slide_new(bg=PAPER):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = bg
    return s


def _apply(run, size, color, bold, font, spacing):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", font)
    if spacing:
        rPr.set("spc", str(int(spacing * 100)))


def text(s, x, y, w, h, content, size=14, color=INK, bold=False, font=BODY,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line=1.3, after=0, spacing=0):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, ln in enumerate(str(content).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line
        p.space_after = Pt(after)
        r = p.add_run()
        r.text = ln
        _apply(r, size, color, bold, font, spacing)
    return box


def rect(s, x, y, w, h, fill=None, line=None, lw=1, shape=MSO_SHAPE.RECTANGLE, radius=None):
    shp = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.shadow.inherit = False
    style = shp._element.find(qn("p:style"))
    if style is not None:
        shp._element.remove(style)
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(lw)
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = radius
    shp.text_frame.word_wrap = True
    return shp


def shape_text(shp, content, size=13, color=INK, bold=False, font=BODY,
               align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line=1.25):
    tf = shp.text_frame
    tf.margin_left = Inches(0.16)
    tf.margin_right = Inches(0.12)
    tf.margin_top = Inches(0.10)
    tf.margin_bottom = Inches(0.06)
    tf.vertical_anchor = anchor
    for i, ln in enumerate(str(content).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line
        r = p.add_run()
        r.text = ln
        _apply(r, size, color, bold, font, 0)


def header(s, num, kicker, title, sub=None):
    text(s, M, 0.44, 0.5, 0.25, num, 10.5, GOLD, True, BODY, spacing=1.5)
    text(s, M + 0.42, 0.44, 6.8, 0.25, kicker, 10.5, MUTED, False, BODY, spacing=1.8)
    rect(s, M, 0.80, 0.62, 0.035, GOLD)
    text(s, M, 0.96, CW, 0.62, title, 28, BLUE_D, True, SERIF, line=1.18)
    if sub:
        text(s, M, 1.47, CW - 0.5, 0.38, sub, 12.0, MUTED, False, BODY, line=1.35)


def page_no(s, n):
    text(s, W - 1.15, H - 0.40, 0.55, 0.22, f"{n:02d}", 9, MUTED, False, BODY,
         align=PP_ALIGN.RIGHT, spacing=1.2)


def notes(s, content):
    s.notes_slide.notes_text_frame.text = content


def pic(s, name, x, y, w, border=True):
    p = s.shapes.add_picture(str(ASSETS / name), Inches(x), Inches(y), width=Inches(w))
    style = p._element.find(qn("p:style"))
    if style is not None:
        p._element.remove(style)
    if border:
        p.line.color.rgb = RGBColor(0xDE, 0xD5, 0xC2)
        p.line.width = Pt(1)
    else:
        p.line.fill.background()
    return p


# ================================================================ 01 封面
s = slide_new(BLUE_D)
pic(s, "pattern_white.png", 0, 0, W, border=False)
text(s, M, 0.95, 8, 0.3, "案例展示 · 文化遗产保护与旅游开发运营", 11, GOLD, False, BODY, spacing=2.2)
rect(s, M, 1.48, 0.9, 0.04, GOLD)

text(s, M - 0.04, 1.95, 8, 1.15, "澳遗智游", 62, WHITE, True, SERIF, spacing=2)
text(s, M, 3.46, 8, 0.35, "M A C A U   H E R I T A G E   A I", 10.5, RGBColor(0xB9, 0xC6, 0xD2), False, BODY, spacing=2.6)
text(s, M, 3.92, 9.2, 0.55, "一座城的记忆，一位懂它的向导。", 23, WHITE, False, SERIF, spacing=1)
text(s, M, 4.68, 8.6, 0.7, "从一座城的历史，到一个知道你站在哪的智能体", 13.5, RGBColor(0xD8, 0xE0, 0xE8), False, BODY)

text(s, M, H - 0.92, 6.6, 0.3, "汇报人：〔姓名〕　｜　2026 年 11 月 13 日", 11.5, RGBColor(0xD8, 0xE0, 0xE8), False, BODY, spacing=0.8)
text(s, W - 4.0, H - 0.92, 3.28, 0.3, "课程作业 · 案例展示", 11.5, GOLD, False, BODY, align=PP_ALIGN.RIGHT, spacing=0.8)
notes(s, "开场（约 40 秒）：各位老师、同学下午好。我们的题目是「澳遗智游」。"
         "先说清楚我们想解决什么：澳门有一座被世界记住的旧城，但游客看到的往往只有大三巴和一个上午。"
         "我们想做的，是一个知道你站在哪、也讲得清这座城为什么值得保护的智能体。")

# ================================================================ 02A 1557-1887
s = slide_new()
header(s, "01", "选题由来", "1557–1887：葡人在这片土地上建了什么",
       "从居留到管治固化，三百年留下的不是一段叙述，而是今天还能走进去的建筑。")

ty = 2.40
rect(s, 0.90, ty, 11.55, 0.02, RGBColor(0xD8, 0xCF, 0xBB))
nodes_a = [
    ("1557", "获准居留", "贸易季节上岸，逐渐形成居留地"),
    ("1583", "议事会", "葡人自治机构成立，城市开始自我管理"),
    ("1602", "大三巴奠基", "圣保禄学院与教堂动工"),
    ("1622", "击退荷兰", "澳门成为东亚少有的筑城据点"),
    ("1784", "议事亭重建", "今天看到的议事亭大楼前身"),
    ("1849", "亚马留事件", "管治扩张与冲突的转折点"),
    ("1887", "条约体系", "《中葡和好通商条约》固化管治"),
]
for i, (year, label, desc) in enumerate(nodes_a):
    x = 0.92 + i * 1.68
    rect(s, x, ty - 0.055, 0.13, 0.13, GOLD if year in ("1602", "1887") else BLUE, shape=MSO_SHAPE.OVAL)
    text(s, x - 0.05, ty - 0.50, 1.2, 0.28, year, 13.5, BLUE_D, True, SERIF)
    text(s, x - 0.05, ty + 0.20, 1.55, 0.24, label, 10, INK, True, BODY)
    text(s, x - 0.05, ty + 0.46, 1.58, 0.55, desc, 7.8, MUTED, False, BODY, line=1.4)

imgs_a = [
    ("crops/stpaul.jpg", "1602–1637", "大三巴牌坊", "圣保禄学院天主之母教堂前壁"),
    ("crops/ama.jpg", "16 世纪", "妈阁庙", "葡人上岸前的海神信仰中心"),
    ("crops/senado.jpg", "1784", "议事亭前地", "葡人自治与公共生活的舞台"),
    ("crops/guia.jpg", "1622 / 1637", "东望洋炮台", "城市防御与灯塔的起点"),
]
for i, (img, year, name, desc) in enumerate(imgs_a):
    x = 1.02 + i * 2.98
    pic(s, img, x, 3.45, 2.55)
    text(s, x, 5.40, 2.55, 0.24, year, 8.5, GOLD, True, BODY, spacing=1.4)
    text(s, x, 5.64, 2.55, 0.26, name, 10.5, BLUE_D, True, BODY)
    text(s, x, 5.90, 2.55, 0.22, desc, 7.6, MUTED, False, BODY)

band = rect(s, M, 6.18, CW, 0.62, PAPER2)
rect(s, M, 6.18, 0.05, 0.62, GOLD)
text(s, M + 0.30, 6.28, CW - 0.5, 0.52,
     "这些建筑不是装饰，是条约之前就存在的证据：谁在这里生活、贸易、信仰，都写进了石头里。",
     12.5, BLUE_D, False, SERIF, line=1.4)
page_no(s, 2)
notes(s, "这一页回答「葡人到底做了什么」。不是讲殖民史结论，而是看他们留下了什么：1583 年议事会、1602 年大三巴、1622 年击退荷兰、1784 年议事亭、1887 年条约。"
         "今天历史城区里最核心的几处建筑，几乎都在这条线上。建筑比条约更早存在，这也是后面讲遗产价值的起点。")

# ================================================================ 02B 1999-2023
s = slide_new()
header(s, "02", "选题由来", "1999–2023：回归之后，遗产怎么变成一座城的资产",
       "从「赌城」到「世遗城市」，关键不是多了一个景点，而是多了一套统计、保护和分流的方法。")

ty = 2.40
rect(s, 0.90, ty, 11.55, 0.02, RGBColor(0xD8, 0xCF, 0xBB))
nodes_b = [
    ("1999", "回归祖国", "特别行政区成立，文化遗产进入新框架"),
    ("2005", "列入世遗", "澳门历史城区成为世界文化遗产"),
    ("2013", "文遗法", "第 11/2013 号法律确立保护制度"),
    ("2022", "监测中心", "22 幢建筑 + 8 个前地接入监测"),
    ("2023", "适度多元", "「1+4」规划，文旅成为支柱之一"),
]
for i, (year, label, desc) in enumerate(nodes_b):
    x = 1.05 + i * 2.42
    rect(s, x, ty - 0.055, 0.13, 0.13, GOLD if year in ("2005", "2022") else BLUE, shape=MSO_SHAPE.OVAL)
    text(s, x - 0.05, ty - 0.50, 1.4, 0.28, year, 15, BLUE_D, True, SERIF)
    text(s, x - 0.05, ty + 0.20, 2.0, 0.24, label, 11, INK, True, BODY)
    text(s, x - 0.05, ty + 0.46, 2.1, 0.6, desc, 8.2, MUTED, False, BODY, line=1.4)

nums_b = [
    ("22 + 8", "历史城区", "22 幢建筑 + 8 个前地"),
    ("98", "非遗清单", "2026 年增至 98 项"),
    ("4,007 万", "旅客（2025）", "不过夜占 58.7%"),
    ("0.16 km²", "核心区", "所有客流压在这片街区"),
]
for i, (num, label, desc) in enumerate(nums_b):
    x = M + i * 3.02
    card = rect(s, x, 3.40, 2.78, 1.24, WHITE, RGBColor(0xE6, 0xDE, 0xCC))
    text(s, x + 0.18, 3.50, 2.4, 0.42, num, 20, BLUE, True, SERIF)
    text(s, x + 0.18, 3.94, 2.4, 0.24, label, 9.5, TERRA, True, BODY)
    text(s, x + 0.18, 4.18, 2.45, 0.34, desc, 8.0, MUTED, False, BODY)

blocks_b = [
    ("怎么统计", "22 幢建筑 + 8 个前地逐处建档；2022 年监测中心接入温湿度、客流与结构数据；2024 年管理计划要求定期评估。"),
    ("怎么保护", "第 11/2013 号法律 + 缓冲区限高 + 景观视廊；世遗不是一块牌子，而是一套日常审批与监测。"),
    ("怎么发展", "六大片区分流、文旅融合、世遗品牌；目标不是把游客挡在外面，而是把流量从一条街分到一座城。"),
]
for i, (head, body) in enumerate(blocks_b):
    x = M + i * 4.02
    rect(s, x, 4.95, 0.05, 0.95, GOLD)
    text(s, x + 0.20, 4.90, 3.6, 0.28, head, 11.5, BLUE_D, True, BODY)
    text(s, x + 0.20, 5.22, 3.6, 0.72, body, 8.8, INK_SOFT, False, BODY, line=1.5)

band = rect(s, M, 6.18, CW, 0.62, PAPER2)
rect(s, M, 6.18, 0.05, 0.62, GOLD)
text(s, M + 0.30, 6.28, CW - 0.5, 0.52,
     "世遗不是一块牌子，是一套每天都要做的选择题：保护优先，还是流量优先。",
     12.5, BLUE_D, False, SERIF, line=1.4)
page_no(s, 3)
notes(s, "这一页讲回归之后。1999 回归，2005 列入世遗，2013 年文遗法，2022 年监测中心，2023 年适度多元。"
         "四个数字要记住：22+8、98 项非遗、4007 万旅客、0.16 平方公里。"
         "澳门真正做的，是把「保护」变成统计、法规和分流三件事；这也是我们产品设计的背景。")


# ================================================================ 03 多样性
s = slide_new()
header(s, "03", "遗产的多样性", "遗产不只是房子：还有吃、做、拜、唱",
       "澳门的遗产是一个「复合体」：建筑、饮食、节庆、手艺，彼此咬合。")

cols = [
    ("22 + 8", "建筑遗产", "22 处被评定的不动产、8 个广场前地，由街道连成一片 0.16 平方公里的核心区。",
     ["大三巴：巴洛克立面嵌汉字", "郑家大屋：岭南大屋 + 西式细节", "东望洋：中国海岸第一座现代灯塔"]),
    ("10+", "饮食文化", "土生葡菜是国家级非遗；葡挞、猪扒包、杏仁饼则是被重新发明的「澳门味道」。",
     ["葡国鸡：澳门独创，非葡国本土菜", "葡挞：1989 年后在路环定型", "杏仁饼：手信，也是非遗技艺"]),
    ("98 / 24 / 11", "非遗与节庆", "清单 98 项、名录 24 项、国家级 11 项；从粤剧、凉茶到哪吒诞、醉龙节。",
     ["粤剧、南音、道教科仪音乐", "妈祖信俗、哪吒信俗、土地信俗", "土生葡语话剧：语言本身濒危"]),
]
for i, (num, title, desc, items) in enumerate(cols):
    x = M + i * 4.02
    card = rect(s, x, 1.98, 3.76, 3.95, WHITE, RGBColor(0xE6, 0xDE, 0xCC))
    rect(s, x, 1.98, 3.76, 0.045, BLUE if i < 2 else GOLD)
    text(s, x + 0.26, 2.16, 3.2, 0.55, num, 26, BLUE, True, SERIF)
    text(s, x + 0.26, 2.78, 3.2, 0.3, title, 14, BLUE_D, True, BODY)
    text(s, x + 0.26, 3.12, 3.3, 0.95, desc, 9.8, INK_SOFT, False, BODY, line=1.55)
    yy = 4.18
    for it in items:
        text(s, x + 0.26, yy, 3.3, 0.3, "· " + it, 9, MUTED, False, BODY)
        yy += 0.42

text(s, M, 6.18, CW, 0.55,
     "所以「保护」不能只保护建筑：一道菜的配方、一场诞会的组织、一门手艺的师徒关系，都是保护对象。",
     13, MUTED, False, SERIF, align=PP_ALIGN.CENTER, line=1.5)
page_no(s, 4)
notes(s, "第二页讲多样性。很多人以为文化遗产就是老建筑，但澳门不是：建筑是骨架，饮食是日常，节庆和非遗是它还在呼吸的证据。"
         "98 项非遗清单、11 项国家级，从粤剧到哪吒诞，从凉茶到土生葡语话剧。保护对象因此是复合的。")

# ================================================================ 04 三重矛盾
s = slide_new()
header(s, "04", "问题", "保护的三重矛盾",
       "把三个数字放在一起，就能看出澳门为什么难：空间极小、客流极大、分布极不均。")

cards = [
    ("0.16", "km²", "空间矛盾", "核心区只有 0.16 平方公里，却要承接每年 4,007 万人次的旅客。大三巴—议事亭一线是最集中的瓶颈。"),
    ("58.7", "%", "结构矛盾", "不过夜旅客占 58.7%，平均逗留 1.1 天。人来了，但没有留下来；量在涨，质在降。"),
    (f"{HOT} : {COLD}", "热 : 冷", "分布矛盾", f"{len(KB.sites)} 处遗产里，{HOT} 处承担了绝大部分人流，{COLD} 处长期冷清。冷点不是没价值，是没被讲出来。"),
]
for i, (num, unit, title, desc) in enumerate(cards):
    x = M + i * 4.02
    card = rect(s, x, 1.98, 3.76, 2.60, WHITE, RGBColor(0xE6, 0xDE, 0xCC))
    text(s, x + 0.26, 2.16, 3.2, 0.6, num, 30, BLUE, True, SERIF)
    text(s, x + 0.26 + len(num) * 0.24, 2.38, 0.9, 0.3, unit, 10, MUTED, False, BODY)
    text(s, x + 0.26, 2.86, 3.2, 0.3, title, 13, TERRA, True, BODY)
    text(s, x + 0.26, 3.20, 3.3, 1.2, desc, 9.8, INK_SOFT, False, BODY, line=1.6)

band = rect(s, M, 4.92, CW, 1.10, BLUE)
text(s, M + 0.36, 5.10, CW - 0.7, 0.75,
     "保护不是把门关上，而是重新分配注意力：把人从一条街，分到一座城。",
     16, WHITE, False, SERIF, line=1.5)
text(s, M, 6.30, CW, 0.3,
     f"数据来源：澳门统计暨普查局 2025 年旅客统计；澳门历史城区范围见 wh.gov.mo；冷热分布依据 {len(KB.sites)} 处知识卡的人流分级。",
     8.5, MUTED, False, BODY)
page_no(s, 5)
notes(s, "第三页是问题。空间上，0.16 平方公里对上四千万人次；结构上，58.7% 不过夜、1.1 天；分布上，20 处遗产里 6 处承担绝大部分人流。"
         "最关键的判断是最后一句：保护不是把门关上，而是重新分配注意力。这句话是整个作品的设计原点。")

# ================================================================ 05 保护框架
s = slide_new()
header(s, "05", "保护怎么做", "四层保护，我们只做最靠近游客的那一层",
       "保护不是一句口号，它至少有四个作用层；一个学生作品不可能全覆盖，但可以选一层做深。")

layers = [
    ("制度", "法律 · 规划 · 监测", "第 11/2013 号法律、第 4/2024 号行政法规（11 处视廊、19 条街道、24 处肌理）、世界遗产监测中心。", False),
    ("空间", "限流 · 分流 · 修复", "节假日人潮管制、预约与分时、22 处建筑修复准则、缓冲区限高。", False),
    ("社区", "获益 · 记忆 · 参与", "居民通过文化依恋与角色认同形成亲旅游行为；关前荟带动 41 间商户，也带来租金争议。", False),
    ("游客", "认知 · 行为 · 选择", "游客在「做决定的那一刻」需要三样东西：这处遗产是什么、现在挤不挤、我该守什么规矩。", True),
]
for i, (name, sub, desc, mine) in enumerate(layers):
    y = 1.96 + i * 1.12
    fill = RGBColor(0xFB, 0xF4, 0xE2) if mine else WHITE
    line = GOLD if mine else RGBColor(0xE6, 0xDE, 0xCC)
    card = rect(s, M, y, 8.55, 0.98, fill, line, lw=1.2 if mine else 1)
    rect(s, M, y, 0.05, 0.98, GOLD if mine else BLUE)
    text(s, M + 0.24, y + 0.04, 0.9, 0.90, name, 15, BLUE_D, True, SERIF, anchor=MSO_ANCHOR.MIDDLE)
    text(s, M + 1.10, y + 0.04, 2.0, 0.90, sub, 9.5, TERRA if mine else MUTED, True, BODY, anchor=MSO_ANCHOR.MIDDLE)
    text(s, M + 3.05, y + 0.04, 5.3, 0.90, desc, 9.3, INK_SOFT, False, BODY, line=1.45, anchor=MSO_ANCHOR.MIDDLE)
    if mine:
        text(s, M + 8.72, y + 0.28, 1.0, 0.3, "← 我们", 11, GOLD, True, BODY)

text(s, M, 6.55, 8.55, 0.55,
     "选第四层，不是因为它最重要，而是因为它是唯一「一个网页就能改变」的一层。",
     11.5, MUTED, False, SERIF, line=1.4)
page_no(s, 6)
notes(s, "第四页回答「保护到底怎么做」。我把它拆成四层：制度、空间、社区、游客。"
         "前三层是政府、专家、居民的事，一个学生作品做不了；但第四层——游客做决定的那一刻——恰恰是空白的。"
         "所以我们选这一层：把「这是什么、挤不挤、该守什么规矩」在游客需要的时候递到他手边。")

# ================================================================ 05B 游客规矩
s = slide_new()
header(s, "06", "保护怎么做", "到了澳门，先学会这六件事",
       "保护不是口号，是游客每天都能做到的小动作；规矩讲清楚，比喊口号有用。")

rules = [
    ("01", "不乱穿马路", "澳门靠左行驶，过街先看右。走斑马线、天桥或行人隧道；违例可被检控。"),
    ("02", "不乱丢垃圾", "公共地方总规章：乱丢垃圾可罚款 600 澳门元。垃圾桶在老城并不密集，随身带走最稳。"),
    ("03", "巴士站不吸烟", "巴士站属禁烟区，违例罚款 1,500 澳门元（第 5/2011 号法律）。排队时也别点烟。"),
    ("04", "过马路不看手机", "低头过街在澳门同样危险：街道窄、车速不低。先停、再看、再过。"),
    ("05", "夜间不喧哗", "第 8/2014 号噪音法：老城住宅密集，深夜在巷子里大声聊天会被投诉。"),
    ("06", "庙宇教堂守规矩", "脱帽、不触摸神像与石材、不开闪光灯；拍人先问，仪式进行时不穿越队伍。"),
]
for i, (num, title, body) in enumerate(rules):
    x = M + (i % 3) * 4.02
    y = 1.95 + (i // 3) * 2.02
    card = rect(s, x, y, 3.76, 1.80, WHITE, RGBColor(0xE6, 0xDE, 0xCC))
    text(s, x + 0.20, y + 0.12, 0.5, 0.34, num, 13, GOLD, True, SERIF)
    text(s, x + 0.66, y + 0.14, 2.9, 0.30, title, 12, BLUE_D, True, BODY)
    text(s, x + 0.20, y + 0.58, 3.35, 1.10, body, 9.0, INK_SOFT, False, BODY, line=1.5)

text(s, M, 5.98, CW - 0.3, 0.55,
     "一句话：把「我要看什么」换成「我这样做，会不会打扰在这里生活的人和这座城」。",
     12.5, BLUE_D, False, SERIF, line=1.4)
text(s, M, 6.72, CW - 0.3, 0.30,
     "依据：第 11/2013 号文化遗产法、第 5/2011 号控烟法、第 8/2014 号噪音法、公共地方总规章。",
     8.2, MUTED, False, BODY)
page_no(s, 7)
notes(s, "这一页讲游客能做什么。六条：不乱穿马路、不乱丢垃圾、巴士站不吸烟、过马路不看手机、夜间不喧哗、庙宇教堂守规矩。"
         "每条都尽量给依据和后果，不说空话。最后落到一句话：把「我要看什么」换成「我会不会打扰」。")

# ================================================================ 06 作品演进

# ================================================================ 06 作品演进
s = slide_new()
header(s, "07", "作品思路", "从「缩减版百科」到「专属智能体」",
       "我们改了三次想法：从罗列知识，到会回答问题，再到能在你的位置上做判断。")

steps = [
    ("v0", "缩减版百科", "把景点、非遗、美食做成词条，用户自己翻。", "问题：信息是死的，用户不知道该看什么。", False),
    ("v1", "文旅问答", "接一个大模型，问什么答什么。", "问题：会编年代、编数字，也不敢说「不知道」。", False),
    ("v2", "澳遗智游", "模型主导 + 六个工具 + 数字审计；会自己查、自己组织语言。", "结果：知道你在哪，也知道什么不该说。", True),
]
for i, (ver, title, desc, note, mine) in enumerate(steps):
    x = M + i * 4.02
    fill = RGBColor(0xFB, 0xF4, 0xE2) if mine else WHITE
    line = GOLD if mine else RGBColor(0xE6, 0xDE, 0xCC)
    card = rect(s, x, 2.02, 3.72, 2.65, fill, line, lw=1.2 if mine else 1)
    text(s, x + 0.26, 2.18, 0.8, 0.3, ver, 12, TERRA if mine else MUTED, True, BODY, spacing=1.5)
    text(s, x + 0.26, 2.48, 3.2, 0.4, title, 18, BLUE_D, True, SERIF)
    text(s, x + 0.26, 2.96, 3.2, 0.7, desc, 10, INK_SOFT, False, BODY, line=1.55)
    text(s, x + 0.26, 3.78, 3.25, 0.7, note, 9, MUTED, False, BODY, line=1.45)
    if i < 2:
        text(s, x + 3.76, 2.95, 0.3, 0.3, "→", 15, MUTED, False, BODY)

band = rect(s, M, 5.10, CW, 1.15, PAPER2)
rect(s, M, 5.10, 0.05, 1.15, GOLD)
text(s, M + 0.34, 5.28, CW - 0.6, 0.85,
     "它不追求「什么都能聊」，而是把澳门讲准、讲透，并且在你做决定的那一刻，把保护放回它该在的位置。",
     14, BLUE_D, False, SERIF, line=1.5)
text(s, M, 6.55, CW, 0.3, "技术路线：本地知识库 + BM25 检索 + DeepSeek（可选）+ 离线示意地图", 9, MUTED, False, BODY)
page_no(s, 8)
notes(s, "第五页是作品思路的演进。最早我们只想做一个缩减版百科，后来想接大模型做问答，但很快发现它会编。"
         "最后定下来的是 v2：本地知识库保证事实，定位保证相关性，深度档案保证讲得透，人流和民生保证用得上。")

# ================================================================ 07 产品总览
s = slide_new()
header(s, "08", "产品", "五个模块，四种能力",
       "一个网页，不用下载；游客打开就能问，教师打开就能讲。")

mods = [
    ("对话｜问小澳", "会自己查、说人话，一个入口"),
    (f"图谱｜{S['sites']} 处遗产", "看点、价值、保护现状、风险"),
    ("地图｜热区与冷区", "红黄绿分级，问路即画线"),
    ("路线｜半日到两日", "确定性算法，可打印"),
    ("小测｜6 题", "课堂互动与知识校验"),
]
y = 2.00
for name, desc in mods:
    rect(s, M, y + 0.10, 0.24, 0.03, GOLD)
    text(s, M + 0.38, y, 2.35, 0.3, name, 11.5, BLUE_D, True, BODY)
    text(s, M + 2.72, y + 0.02, 2.9, 0.3, desc, 9.5, MUTED, False, BODY)
    y += 0.56

text(s, M, 5.02, 5.4, 0.3, "四种能力", 9.5, MUTED, False, BODY, spacing=1.6)
caps = ["会自己查", "说人话", "讲得深", "分得清冷热"]
for i, c in enumerate(caps):
    chip = rect(s, M + i * 1.44, 5.36, 1.34, 0.50, PAPER2, RGBColor(0xD8, 0xCF, 0xBB),
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
    shape_text(chip, c, 10, BLUE_D, True, BODY, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

text(s, M, 6.10, 5.6, 0.3, "DeepSeek + 6 个工具 + BM25　｜　本机运行　｜　断网回退　｜　中 / EN / PT", 8.2, MUTED, False, BODY)

pic(s, "shot_welcome.png", 6.62, 1.98, 5.96)
text(s, 6.62, 5.86, 6.0, 0.28, "界面：ChatGPT 式对话 + 五个模块入口", 9.2, MUTED, False, BODY, align=PP_ALIGN.CENTER)
page_no(s, 9)
notes(s, "产品本身五个模块：对话、图谱、地图、路线、小测。但真正区分它的是三种能力：知道你在哪、讲得出细节、分得清冷热。"
         "技术上刻意轻：Python 起一个本地服务，浏览器打开就能用，断网也能跑。")

# ================================================================ 08 演示一 定位
s = slide_new()
header(s, "09", "现场演示", "它先想一步，再回答",
       "同样问「大三巴」，人在妈阁庙和人在关闸，答案应该不一样。")

pic(s, "shot_agent_route2.png", M, 2.10, 7.35)

points = [
    ("①", "先判断要不要查", "这句话需要距离、走法、人流——不是凭印象能答的，先决定查什么。"),
    ("②", "再调工具算", "坐标、时间、顺路点由工具给出；模型不许自己算数字。"),
    ("③", "最后用自己的话", "「从妈阁走过去大概 1.6 公里」——同一组数据，说成人话。"),
]
y = 2.12
for num, title, desc in points:
    text(s, 8.55, y, 0.45, 0.4, num, 16, GOLD, False, SERIF)
    text(s, 8.98, y - 0.02, 3.7, 0.32, title, 12, BLUE_D, True, BODY)
    text(s, 8.98, y + 0.34, 3.75, 0.85, desc, 9.6, INK_SOFT, False, BODY, line=1.55)
    y += 1.32

text(s, M, 6.78, 7.35, 0.3, "演示问句：我在妈阁庙，怎么去大三巴", 9.3, MUTED, False, BODY)
page_no(s, 10)
notes(s, "第一个演示是定位。我输入「我在妈阁庙，怎么去大三巴」，它先判断要查什么，再调距离与路线工具，最后用自己的话组织。"
         "「1.6 公里、28 分钟」来自工具，不是模型算的——这就是「语言归模型，事实归工具」。")

# ================================================================ 09 演示二 深度
s = slide_new()
header(s, "10", "现场演示", "同一处遗产，几种说法",
       "官方讲价值，学者讲机制，居民讲生活——它把「谁在说」标出来，还会接住你的追问。")

pic(s, "shot_agent_deep2.png", M, 2.10, 7.35)

structure = [
    ("先看一眼", "现场能对上的细节：汉字、铜鸽、扶壁、旧城墙"),
    ("它经历过什么", "1594 学院、1602 奠基、1835 大火、2005 世遗"),
    ("几种说法", "官方：中西交融；学者：巴洛克本土化；居民：人太多"),
    ("保护这件事", "人流、时段、你能做什么，自然带一句"),
    ("多轮追问", "接着问「它几点关」，它知道「它」是谁"),
]
y = 2.16
for i, (name, desc) in enumerate(structure):
    text(s, 8.55, y, 0.4, 0.28, f"{i+1}", 11, GOLD, True, SERIF)
    text(s, 8.92, y - 0.03, 2.0, 0.28, name, 10.8, BLUE_D, True, BODY)
    text(s, 8.92, y + 0.24, 3.8, 0.55, desc, 8.8, INK_SOFT, False, BODY, line=1.4)
    y += 0.78

text(s, 8.55, 6.28, 4.2, 0.55,
     "长度自适应：简单问题两三句，\n「详细讲讲」才写成长导览。", 9.6, MUTED, False, SERIF, line=1.5)
page_no(s, 11)
notes(s, "第二个演示是深度。它不是给四个看点就完了，而是先给细节、讲历史、给三种说法，最后自然带一句保护。"
         "比如「三巴」不是三座牌坊，是 São Paulo 的音译——这种「辨一分」最容易被记住。")

# ================================================================ 10 演示三 地图
s = slide_new()
header(s, "11", "现场演示", "把人从一条街，分到一座城",
       "红点是热区、绿点是冷区。冷热交替不是口号，是可以画出来的动线。")

pic(s, "shot_map_amap.png", M, 2.02, 7.35)

points = [
    ("实景卫星", "高德卫星瓦片 + 中文标注，放大能看清建筑与街巷。"),
    ("红 / 黄 / 绿", "按人流强度分级：极高、高、中、低，一眼看出哪里该错峰。"),
    ("断网回退", "瓦片加载失败自动切回离线示意底图，点位与路线仍可用。"),
]
y = 2.06
for title, desc in points:
    text(s, 8.50, y, 4.1, 0.3, title, 12, BLUE_D, True, BODY)
    text(s, 8.50, y + 0.34, 4.1, 0.9, desc, 9.6, INK_SOFT, False, BODY, line=1.55)
    y += 1.34

text(s, M, 6.72, 7.35, 0.3, "问路之后，路线会画在实景地图上；点位与路线按 GCJ-02 校准", 9.3, MUTED, False, BODY)
page_no(s, 12)
notes(s, "第三个演示是地图。问「哪里人少一点」，它先给人流分级，再给冷热交替的建议；问路之后，路线会画在地图上。"
         "底图是本地的，不依赖任何瓦片服务，断网也能用。")

# ================================================================ 11 民生
s = slide_new()
header(s, "12", "民生与规矩", "很多误会，不是因为坏，是因为不知道",
       "澳门和内地只隔一座口岸，但靠左行驶、巴士礼仪、禁烟范围、庙宇规矩都不一样。")

cards = [
    ("交通", "靠左行驶，过马路先看右；巴士前门上车、不饮食、不喧哗；轻轨妈阁线接半岛与氹仔。"),
    ("法规", "室内公共场所禁烟（第 5/2011 号法律）；乱抛垃圾可罚款；夜间噪音受第 8/2014 号法律约束。"),
    ("礼仪", "庙宇脱帽、不踩门槛、不对神像开闪光灯；弥撒与法事时不参观；拍照前看有没有人住。"),
    ("居民记忆", "「游客都去大三巴，没人走到这边」——街坊的真实感受，我们转述并标注来源，不美化。"),
]
for i, (title, desc) in enumerate(cards):
    col, row = i % 2, i // 2
    x = M + col * 6.05
    y = 1.98 + row * 2.16
    card = rect(s, x, y, 5.78, 1.92, WHITE, RGBColor(0xE6, 0xDE, 0xCC))
    rect(s, x, y, 0.05, 1.92, GOLD if i == 3 else BLUE)
    text(s, x + 0.28, y + 0.20, 4.8, 0.35, title, 16, BLUE_D, True, SERIF)
    text(s, x + 0.28, y + 0.68, 5.1, 1.05, desc, 9.8, INK_SOFT, False, BODY, line=1.55)

text(s, M, 6.40, CW, 0.5,
     "这些内容不「好看」，但它们决定游客与居民能不能好好相处——这也是「保护」最日常的一面。",
     12, MUTED, False, SERIF, align=PP_ALIGN.CENTER)
page_no(s, 13)
notes(s, "这一页讲民生。很多冲突不是因为游客坏，而是因为不知道：靠左行驶、巴士上不能饮食、室内禁烟、庙里不能乱拍。"
         "还有居民记忆——比如十月初五日街的街坊说「游客都去大三巴，没人走到这边」。我们转述、标注来源，不美化也不煽情。")

# ================================================================ 12 技术
s = slide_new()
header(s, "13", "技术架构", "把「不编」和「能用」写进结构",
       "模型负责说话，工具负责事实，审计负责兜底。")

boxes = [
    ("前端", "浏览器", "原生 JS", "对话 / 图谱 / 地图\nSSE 流式\n无构建"),
    ("模型", "DeepSeek", "计划 + 写作", "决定查什么\n用自己的话回答\n记最近 10 轮"),
    ("工具", "6 个", "Python 本地", "遗产 / 路线 / 行程\n人流 / 规矩 / 检索\n只返回事实与来源"),
    ("知识库", f"{KB_WAN:.0f} 万字", f"{S['passages']} 段", "人工策展\n段落级溯源\nBM25 + 二元组"),
    ("审计", "数字核对", "输出后检查", "无出处的数字\n重写一次\n失败回退本地"),
]
bw = 2.18
for i, (tag, name, stack, bullets) in enumerate(boxes):
    x = M + i * 2.46
    fill = RGBColor(0xFB, 0xF4, 0xE2) if i in (1, 4) else WHITE
    card = rect(s, x, 2.02, bw, 2.42, fill, RGBColor(0xE2, 0xD9, 0xC5))
    rect(s, x, 2.02, bw, 0.05, GOLD if i in (1, 4) else BLUE)
    text(s, x + 0.18, 2.18, bw - 0.24, 0.22, tag, 8.6, TERRA if i in (1, 4) else BLUE, True, BODY, spacing=1.6)
    text(s, x + 0.18, 2.42, bw - 0.24, 0.28, name, 13.5, BLUE_D, True, SERIF)
    text(s, x + 0.18, 2.74, bw - 0.24, 0.22, stack, 8.2, MUTED, False, BODY)
    text(s, x + 0.18, 3.08, bw - 0.26, 1.15, bullets, 8.4, INK_SOFT, False, BODY, line=1.5)

principles = [("说人话", "模型组织语言，不用固定模板"), ("可溯源", "关键事实标来源，可点开"), ("可降级", "模型/网络失败回退本地")]
for i, (k, v) in enumerate(principles):
    x = M + i * 4.06
    rect(s, x, 4.86, 0.04, 0.70, GOLD)
    text(s, x + 0.20, 4.84, 1.4, 0.3, k, 12, BLUE_D, True, BODY)
    text(s, x + 1.25, 4.87, 2.7, 0.7, v, 9.4, INK_SOFT, False, BODY, line=1.4)

text(s, M, 5.86, CW, 0.75,
     "地图：高德实景卫星（免 Key 瓦片）+ Esri 影像备选 + 离线示意底图；正式使用建议申请高德/Esri Key。\n"
     "点位按 GCJ-02 校准；断网或瓦片失败时自动回退，路线与标记仍然可用。\n"
     "多语言：中文 / English 离线可用；Português 需接入模型做翻译（无 Key 时自动退回英文）。",
     9.4, MUTED, False, SERIF, line=1.5)
page_no(s, 14)
notes(s, "技术这一页讲清楚分工。模型不直接编事实：它先决定查什么，工具返回事实与来源，它再组织语言，最后数字审计。"
         "地图用本地 Leaflet 示意底图，不依赖瓦片，断网也能用；以后要真实公交，在 geo.py 换适配器。")

# ================================================================ 13 数据
s = slide_new()
header(s, "14", "数据与知识库", f"{S['passages']} 个段落，每一段都有出处",
       "知识库不是网页快照，是人工策展的结构卡；每一类内容都能在 Excel 里查到。")

nums = [
    (f"{S['sites']}", "处遗产"), (f"{S['deep']}", "份深度档案"),
    (f"{S['ich']}", "项非遗"), (f"{S['food']}", "道美食"),
    (f"{S['streets']}", "条街道"), (f"{S['policies']}", "个议题"),
    (f"{S['storylines']}", "条叙事线"), (f"{S['scholars']}", "张学术卡"),
]
for i, (n, label) in enumerate(nums):
    col, row = i % 4, i // 4
    x = M + col * 1.38
    y = 1.98 + row * 0.92
    text(s, x, y, 1.2, 0.42, n, 22, BLUE, True, SERIF)
    text(s, x, y + 0.46, 1.3, 0.24, label, 8.6, MUTED, False, BODY)

text(s, M, 3.96, 5.4, 0.3, "配套数据表（可直接展示）", 9.5, MUTED, False, BODY, spacing=1.4)
text(s, M, 4.30, 5.4, 0.75,
     "7 个工作表：遗产清单、人流分级、交通距离矩阵、\n非遗清单、知识库统计、文献列表、数据来源。",
     10.2, INK_SOFT, False, BODY, line=1.5)
text(s, M, 5.32, 5.4, 0.8,
     f"另有 FAQ {S['faq']} 条、长文 {len(KB.docs)} 篇；\n"
     f"共约 {KB_WAN:.0f} 万字、{S['passages']} 个可检索段落，\n每条关键事实都能指回来源。",
     10.2, INK_SOFT, False, BODY, line=1.55)

pic(s, "data_table.png", 6.15, 2.02, 6.45)
text(s, 6.15, 5.00, 6.45, 0.28, "data/澳门文化遗产数据总表.xlsx · 01 遗产清单", 8.6, MUTED, False, BODY)
page_no(s, 15)
notes(s, f"数据这一页是给老师看的：{S['passages']} 个可检索段落，{S['sites']} 张遗产卡、{S['deep']} 份深度档案、"
         f"{S['ich']} 项非遗、{S['food']} 道美食、{S['streets']} 条街道、{S['policies']} 个议题，共约 {KB_WAN:.0f} 万字。"
         "右边是配套 Excel，7 个工作表，遗产清单、人流分级、交通距离矩阵都能直接翻。")

# ================================================================ 13B 空间分布
s = slide_new()
header(s, "15", "空间分布", "一张图看完：遗产在哪里",
       "38 处空间遗产按类型落点；非遗、美食、文化叙事不占固定点位，按类别统计。")

pic(s, "map_vector_crop.png", 1.95, 1.90, 9.4)
text(s, 1.95, 7.16, 9.4, 0.24,
     "矢量底图（高德街道）+ 38 处遗产点位；红黄绿为热区/冷区，蓝点为巴士站。",
     7.8, MUTED, False, BODY)
page_no(s, 16)
notes(s, "这一页回答「遗产在哪里」。半岛 35 处、氹仔 2 处、路环 1 处——92% 挤在半岛，"
         "这既是游客的便利，也是保护的压力。右栏把非遗、美食、叙事按类别统计："
         "它们多是技艺、习俗和店铺，不占固定点位，所以不在地图上虚构坐标。"
         "这张图也解释了为什么产品要做「冷热交替」：空间上就已经极度不均。")

# ================================================================ 14 评估
s = slide_new()
header(s, "16", "评估", "做到了什么",
       "我们做了一轮功能与内容测试，把结果放在这里。")

rows = [
    ("知识库规模", f"{KB_WAN:.0f} 万字 / {S['passages']} 段 / {S['sites']} 处遗产"),
    ("回答方式", "模型 + 6 个工具 + 数字审计"),
    ("多轮对话", "最近 10 轮 + 当前对象"),
    ("来源可核验", "关键事实标来源，可点开原文"),
    ("降级", "模型/网络失败自动回退本地"),
]
tbl_shape = s.shapes.add_table(len(rows) + 1, 2, Inches(M), Inches(2.02), Inches(11.2), Inches(3.4))
tbl = tbl_shape.table
tbl.columns[0].width = Inches(3.2)
tbl.columns[1].width = Inches(8.0)
tbl.rows[0].height = Inches(0.44)
for r in range(1, len(rows) + 1):
    tbl.rows[r].height = Inches(0.55)

for c, head in enumerate(["指标", "结果"]):
    cell = tbl.cell(0, c)
    cell.fill.solid()
    cell.fill.fore_color.rgb = BLUE
    cell.margin_left = Inches(0.12)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    r0 = cell.text_frame.paragraphs[0].add_run()
    r0.text = head
    _apply(r0, 10.2, WHITE, True, BODY, 0)

for ri, (k, v) in enumerate(rows, start=1):
    for ci, val in enumerate([k, v]):
        cell = tbl.cell(ri, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = WHITE if ri % 2 else PAPER2
        cell.margin_left = Inches(0.12)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        rr = cell.text_frame.paragraphs[0].add_run()
        rr.text = val
        _apply(rr, 9.8 if ci else 10, INK_SOFT if ci else INK, ci == 0, BODY, 0)

page_no(s, 17)
notes(s, "评估这一页尽量诚实。左边是做到的：873 段知识库、完全离线、响应很快、来源可核验、38 处遗产都能算路线。"
         "右边是没做好的：没有实时客流、葡语回答依赖翻译、内容需审校、步行时间是估算。下一步最想接的是监测中心的拥挤度数据。")

# ================================================================ 16 立场
s = slide_new(PAPER)
text(s, M, 0.44, 0.5, 0.25, "15", 10.5, GOLD, True, BODY, spacing=1.5)
text(s, M + 0.42, 0.44, 6.8, 0.25, "立场", 10.5, MUTED, False, BODY, spacing=1.8)
rect(s, M, 0.80, 0.62, 0.035, GOLD)

text(s, M, 1.72, 10.4, 1.9, "让 AI 帮人看见，\n而不是替代人看。", 44, BLUE_D, True, SERIF, line=1.35)
text(s, M, 3.96, 9.4, 0.55, "这是我们做这个智能体时，给自己划的一条线。", 15, MUTED, False, SERIF)

commit = [
    ("不编造", "不知道就说不知道，\n每个结论都有出处。"),
    ("不打扰", "老城是住人的街区，\n不是布景。"),
    ("不把遗产变成背景板", "每一条推荐，\n都附带保护的理由。"),
]
for i, (k, v) in enumerate(commit):
    x = M + i * 4.02
    rect(s, x, 4.62, 0.05, 1.15, GOLD)
    text(s, x + 0.22, 4.58, 3.5, 0.35, k, 14, BLUE_D, True, BODY)
    text(s, x + 0.22, 5.00, 3.45, 0.85, v, 10.2, INK_SOFT, False, BODY, line=1.55)

text(s, M, 6.42, CW - 0.4, 0.5,
     "这也是我们理解的文化遗产「活化」：不是把过去做成消费品，而是让今天的人愿意为它多停留一会儿。",
     11.5, MUTED, False, BODY, line=1.5)
page_no(s, 18)
notes(s, "最后一页是立场。技术可以让信息更可达，也可能让「看」变得更浅。所以我们定三条：不编造、不打扰、不把遗产变成背景板。"
         "这也是我们对「活化」的理解：不是把过去做成消费品，而是让人愿意多停留一会儿。")

# ================================================================ 16 谢谢
s = slide_new(BLUE_D)
pic(s, "pattern_white.png", 0, 0, W, border=False)
text(s, M, 1.82, 7.6, 1.0, "谢谢观看", 44, WHITE, True, SERIF, spacing=2)
rect(s, M, 3.06, 0.9, 0.04, GOLD)
text(s, M, H - 0.86, 8.0, 0.3, "澳遗智游 · 澳门文化遗产智能体 · 2026.11.13", 10, RGBColor(0xB9, 0xC6, 0xD2), False, BODY, spacing=1.2)
text(s, W - 3.1, H - 0.86, 2.4, 0.3, "MACAU HERITAGE AI", 9, GOLD, False, BODY, align=PP_ALIGN.RIGHT, spacing=2)
notes(s, "我的汇报到这里，谢谢大家。留三个问题，也欢迎老师提问。")

prs.save(OUT)
print("saved:", OUT, "slides:", len(prs.slides))
