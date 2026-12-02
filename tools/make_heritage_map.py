"""生成「澳门文化遗产分布」二维示意图。

两张图拼在一张画布：左边历史城区放大，右边氹仔/路环，最右是类别统计。
只画堂区海岸线与遗产点位，不画道路、建筑、店铺。
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.kb import KnowledgeBase  # noqa: E402

BLUE = "#1f4e79"
GOLD = "#c9a227"
TERRA = "#b4552d"
BROWN = "#7a6a53"
INK = "#2a2723"
MUTED = "#7d7466"
PAPER = "#f6f0e2"
LAND = "#efe6d3"
WATER = "#e6edf1"

PI = math.pi
GCJ_A = 6378245.0
GCJ_EE = 0.00669342162296594323


def _out_of_china(lat, lng):
    return lng < 72.004 or lng > 137.8347 or lat < 0.8293 or lat > 55.8271


def _tlat(x, y):
    r = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20 * math.sin(6 * x * PI) + 20 * math.sin(2 * x * PI)) * 2 / 3
    r += (20 * math.sin(y * PI) + 40 * math.sin(y / 3 * PI)) * 2 / 3
    r += (160 * math.sin(y / 12 * PI) + 320 * math.sin(y * PI / 30)) * 2 / 3
    return r


def _tlng(x, y):
    r = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20 * math.sin(6 * x * PI) + 20 * math.sin(2 * x * PI)) * 2 / 3
    r += (20 * math.sin(x * PI) + 40 * math.sin(x / 3 * PI)) * 2 / 3
    r += (150 * math.sin(x / 12 * PI) + 300 * math.sin(x / 30 * PI)) * 2 / 3
    return r


def wgs84_to_gcj02(lat, lng):
    if _out_of_china(lat, lng):
        return lat, lng
    dlat = _tlat(lng - 105, lat - 35)
    dlng = _tlng(lng - 105, lat - 35)
    rad = lat / 180 * PI
    magic = math.sin(rad)
    magic = 1 - GCJ_EE * magic * magic
    sm = math.sqrt(magic)
    dlat = (dlat * 180) / ((GCJ_A * (1 - GCJ_EE)) / (magic * sm) * PI)
    dlng = (dlng * 180) / (GCJ_A / sm * math.cos(rad) * PI)
    return lat + dlat, lng + dlng


def rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    return [poly[0] for poly in geom["coordinates"]]


STYLE = {
    "building": dict(marker="o", size=30, color=BLUE, label="建筑遗产"),
    "square": dict(marker="D", size=28, color=GOLD, label="广场前地"),
    "street": dict(marker="s", size=26, color=BROWN, label="历史街区"),
    "outer": dict(marker="^", size=40, color=TERRA, label="历史城区之外"),
}


def classify(kb):
    outer_ids = {"lai-chi-vun", "taipa-houses", "penha-chapel", "kun-iam-temple",
                 "lin-fung-temple", "lin-zexu-museum", "barrier-gate", "carmel-church"}
    kinds = {"building": [], "square": [], "street": [], "outer": []}
    for s in kb.sites:
        name, cat = s["name"], s.get("category", "")
        if s["id"] in outer_ids:
            k = "outer"
        elif "广场" in cat or "前地" in name or "广场" in name:
            k = "square"
        elif "街" in name or "街区" in cat:
            k = "street"
        else:
            k = "building"
        kinds[k].append(s)
    return kinds


def draw_land(ax, geo):
    for f in geo["features"]:
        for ring in rings(f["geometry"]):
            ax.add_patch(Polygon(ring, closed=True, facecolor=LAND, edgecolor="#d9cdb8",
                                 linewidth=0.65, zorder=1))


def draw_points(ax, items, size_scale=1.0, labels=None, fs=7.8):
    for k, group in items.items():
        st = STYLE[k]
        xs, ys = [], []
        for s in group:
            lat, lng = wgs84_to_gcj02(s["coord"][0], s["coord"][1])
            xs.append(lng)
            ys.append(lat)
        ax.scatter(xs, ys, s=st["size"] * size_scale, c=st["color"], marker=st["marker"],
                   edgecolors="white", linewidths=0.65, alpha=0.96, zorder=4)
    if labels:
        for name, (dx, dy) in labels.items():
            s = next((x for x in sum(items.values(), []) if x["name"] == name), None)
            if not s:
                continue
            lat, lng = wgs84_to_gcj02(s["coord"][0], s["coord"][1])
            ax.annotate(name, xy=(lng, lat), xytext=(dx, dy), textcoords="offset points",
                        fontsize=fs, color="#3a342c", fontfamily="Microsoft YaHei", zorder=6,
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.8),
                        arrowprops=dict(arrowstyle="-", color="#8a7c66", lw=0.55,
                                        shrinkA=0, shrinkB=2),
                        path_effects=[pe.withStroke(linewidth=2, foreground="white")])


def frame(ax, xlim, ylim, title):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect(1 / math.cos(math.radians(22.16)))
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_facecolor(WATER)
    ax.set_title(title, fontsize=9.5, color=INK, pad=4, loc="left",
                 fontfamily="Microsoft YaHei", fontweight="bold")


def main():
    kb = KnowledgeBase()
    geo = json.loads((ROOT / "research" / "geo" / "macau_districts.json").read_text(encoding="utf-8"))
    kinds = classify(kb)
    counts = {k: len(v) for k, v in kinds.items()}

    fig = plt.figure(figsize=(14, 6.2), dpi=220, facecolor=PAPER)

    # 左：历史城区（半岛）
    ax1 = fig.add_axes([0.02, 0.06, 0.345, 0.86])
    draw_land(ax1, geo)
    frame(ax1, (113.5305, 113.5565), (22.1820, 22.2195), "历史城区及周边 · 半岛（35 处）")
    core = {k: [s for s in v if s["coord"][0] > 22.180] for k, v in kinds.items()}
    core_labels = {
        "妈阁庙": (-28, -26), "郑家大屋": (-52, -4),
        "议事亭前地": (22, -42),
        "大三巴牌坊": (8, 28), "大炮台": (46, 0), "白鸽巢前地": (-64, 18),
    }
    draw_points(ax1, core, 1.0, core_labels, 7.5)

    # 比例尺 500 m
    km = 0.5 / (111.32 * math.cos(math.radians(22.16)))
    x0, y0 = 113.531, 22.1855
    ax1.plot([x0, x0 + km], [y0, y0], color=INK, lw=1.5, solid_capstyle="butt", zorder=7)
    ax1.text(x0 + km / 2, y0 + 0.0008, "500 m", ha="center", fontsize=6.8, color=INK,
             fontfamily="Microsoft YaHei")
    ax1.annotate("N", xy=(113.554, 22.215), xytext=(113.554, 22.209),
                 ha="center", fontsize=7.5, color=INK, fontfamily="Microsoft YaHei",
                 arrowprops=dict(arrowstyle="-|>", color=INK, lw=0.8))

    # 离岛 3 处（氹仔 2、路环 1）在右栏文字说明，不单独画副图
    
    # 右：统计
    panel = fig.add_axes([0.405, 0.05, 0.58, 0.88])
    panel.axis("off")
    panel.set_xlim(0, 1)
    panel.set_ylim(0, 1)

    panel.text(0, 0.975, "澳门文化遗产分布", fontsize=18, color=BLUE, fontweight="bold",
               fontfamily="Microsoft YaHei", va="top")
    panel.text(0, 0.905, "空间遗产 38 处　·　非物质文化遗产 66 项　·　美食 35 道　·　文化叙事 12 条",
               fontsize=9.6, color=MUTED, fontfamily="Microsoft YaHei", va="top")

    # 四类空间遗产的小色块图例
    x = 0
    for k in ["building", "square", "street", "outer"]:
        st = STYLE[k]
        panel.scatter([x + 0.012], [0.842], s=42, c=st["color"], marker=st["marker"],
                      edgecolors="white", linewidths=0.6, transform=panel.transAxes, clip_on=False)
        panel.text(x + 0.03, 0.835, f"{st['label']} {counts[k]}", fontsize=8.4, color="#4d463c",
                   fontfamily="Microsoft YaHei", va="center")
        x += 0.235

    ich_counts = Counter(i.get("category", "") for i in kb.ich)
    top_ich = "、".join(f"{k} {v}" for k, v in ich_counts.most_common(4))
    blocks = [
        ("非物质文化遗产 66 项", top_ich + " ｜ 粤剧、醉龙、妈祖、哪吒、杏仁饼…", "#8a6d3b"),
        ("美食 35 道", "葡式蛋挞、猪扒包、非洲鸡、水蟹粥、木糠布丁……", "#a25b3c"),
        ("文化叙事 12 条", "郑观应、《盛世危言》、妈阁南线、荔枝碗、路环一日……", "#5c6b58"),
    ]
    y = 0.75
    for title, sub, color in blocks:
        panel.add_patch(FancyBboxPatch((0, y - 0.135), 0.985, 0.125,
                                       boxstyle="round,pad=0.006,rounding_size=0.012",
                                       fc="white", ec="#ddd2bf", lw=0.8, transform=panel.transAxes))
        panel.add_patch(Rectangle((0, y - 0.135), 0.007, 0.125, fc=color, ec="none",
                                  transform=panel.transAxes))
        panel.text(0.022, y - 0.022, title, fontsize=11.6, color=color, fontweight="bold",
                   fontfamily="Microsoft YaHei", va="top")
        panel.text(0.022, y - 0.072, sub, fontsize=8.2, color="#4d463c",
                   fontfamily="Microsoft YaHei", va="top")
        y -= 0.155

    panel.text(0, 0.245,
               "读法：点位是「可到场」的空间遗产；非遗与美食多为技艺、习俗与店铺，不占固定点位，\n"
               "所以在右栏按类别统计。离岛另 3 处（氹仔 2、路环 1），不在本图范围内。",
               fontsize=7.9, color=MUTED, fontfamily="Microsoft YaHei", va="top", linespacing=1.6)
    insights = [
        "半岛 35 处，占全部空间遗产的 92%，最远的两点步行约 1 小时。",
        "大三巴—议事亭—妈阁是最密的一条线，也是人流压力最大的一条。",
        "非遗与美食不落点：技艺在店里，节庆在庙里，所以只统计、不虚构坐标。",
    ]
    yy = 0.178
    for line in insights:
        panel.text(0, yy, "· " + line, fontsize=8.0, color="#4d463c",
                   fontfamily="Microsoft YaHei", va="top")
        yy -= 0.042
    panel.text(0, 0.038,
               "底图：澳门堂区边界（DataV / 高德，GCJ-02）· 点位：知识卡坐标 · 不含道路、建筑轮廓与店铺",
               fontsize=6.8, color="#9a9080", fontfamily="Microsoft YaHei", va="top")

    out = ROOT / "assets" / "heritage_map.png"
    fig.savefig(out, dpi=220, facecolor=PAPER)
    print("saved", out, "counts", counts)


if __name__ == "__main__":
    main()
