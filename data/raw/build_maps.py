# -*- coding: utf-8 -*-
"""生成 research/maps/01_osm_campus_buildings.png 与 02_satellite_overlay.jpg。
只读 data/campus_geography.json / data/buildings.json / data/raw/esri_z19_tiles。
运行：python data/raw/build_maps.py [01|02|all]
"""
from __future__ import annotations
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon, Patch, FancyArrowPatch
from matplotlib.lines import Line2D
import matplotlib.patheffects as pe
from matplotlib import font_manager as fm

RAW = Path(__file__).resolve().parent
DATA = RAW.parent
ROOT = DATA.parent
MAPS = ROOT / "research" / "maps"
MAPS.mkdir(parents=True, exist_ok=True)

# 中文字体
for _fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf"):
    if Path(_fp).exists():
        try:
            fm.fontManager.addfont(_fp)
        except Exception:
            pass
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans SC", "DejaVu Sans"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False

G = json.load(open(DATA / "campus_geography.json", encoding="utf-8"))
B = json.load(open(DATA / "buildings.json", encoding="utf-8"))
BUILDINGS = B["buildings"]
CAMPUS = {c["code"]: c for c in G["campuses"]}

# 调色板（01 示意图）
PAL = {
    "S_fill": "#eaf2fb", "S_edge": "#1d4ed8", "S_bldg": "#4f86c6", "S_bldg_edge": "#17365d",
    "N_fill": "#ecf9f1", "N_edge": "#047857", "N_bldg": "#2f9e6e", "N_bldg_edge": "#0f4d33",
    "leisure_fill": "#fde68a", "leisure_edge": "#d97706",
    "road": "#94a3b8", "road_foot": "#64748b", "text": "#0f172a", "muted": "#475569",
}

# 标签偏移（局部米制，相对质心；正 dx 向东、正 dy 向北）。
# 0,0 表示标签置于轮廓质心；非零时画引线。稍后按渲染结果微调。
LABEL_OFFSETS = {
    # ---------------- 北校区 ----------------
    "HZ-N-01": (0, 0),
    "HZ-N-02": (0, 0),
    "HZ-N-03": (23.5, -12.2),      # 小体量，标注移至东南侧空地，避免遮挡建筑
    "HZ-N-04": (0, 0),
    "HZ-N-05": (0, 0),
    "HZ-N-06": (0, 0),
    "HZ-N-07": (0, 0),
    "HZ-N-08": (-13.0, 41.9),      # 东北角小体量，标注移到东侧空地
    "HZ-N-09": (0, 0),
    "HZ-N-10": (0, 0),
    "HZ-N-11": (-14.0, 78.4),      # 小体量，标注移到东侧空地（N-08 下方）
    "HZ-N-12": (0, 0),
    "HZ-N-13": (0, 0),
    "HZ-N-14": (0, 0),
    "HZ-N-15": (0, 0),
    # ---------------- 南校区 ----------------
    "HZ-S-01": (0, 0),
    "HZ-S-02": (0, 0),
    "HZ-S-03": (0, 0),
    "HZ-S-04": (36.0, -6.0),       # 竖向小楼，标注移至东侧空地
    "HZ-S-05": (0, 0),
    "HZ-S-06": (22.2, 0.3),        # 小体量，标注移至东侧（S-14 与 S-05 之间）
    "HZ-S-07": (0, 0),
    "HZ-S-08": (0, 0),
    "HZ-S-09": (0, 0),
    "HZ-S-10": (0, 0),
    "HZ-S-11": (0, 0),
    "HZ-S-12": (0, 0),
    "HZ-S-13": (0, 0),
    "HZ-S-14": (0, 0),
    "HZ-S-15": (0, 0),
    "HZ-S-16": (0, 0),
    "HZ-S-17": (0, 0),
    "HZ-S-18": (0, 0),
    "HZ-S-19": (0, 0),
    "HZ-S-20": (0, 0),
    "HZ-S-21": (0, 0),
    "HZ-S-22": (0, 0),
    "HZ-S-23": (0, 0),
    "HZ-S-24": (0, 0),
    "HZ-S-25": (0, 0),
    "HZ-S-26": (0, 0),
    "HZ-S-27": (0, 0),
    "HZ-S-28": (0, 0),
    "HZ-S-29": (0, 0),
    "HZ-S-30": (0, 0),
    "HZ-S-31": (0, 0),
    "HZ-S-32": (0, 0),
    "HZ-S-33": (0.0, 22.0),        # 极小附属，标注移至上方空地
}

def poly_xy(poly):
    return [(p[0], p[1]) for p in poly]


# ============================================================================
# 01 OSM 建筑分布与边界示意图
# ============================================================================
def build_map01():
    fig = plt.figure(figsize=(18.0, 19.5), dpi=220, facecolor="#fbfcfe")
    ax = fig.add_axes([0.025, 0.045, 0.95, 0.875])
    ax.set_facecolor("#f8fafc")
    ax.set_xlim(-395, 395); ax.set_ylim(-405, 405)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")

    # 校区面
    campus_patch = {}
    for code in ("S", "N"):
        c = CAMPUS[code]
        patch = MplPolygon(poly_xy(c["polygon_local_m"]), closed=True,
                           facecolor=PAL[f"{code}_fill"], edgecolor="none", zorder=1)
        ax.add_patch(patch)
        campus_patch[code] = patch
    # 细网格（淡）增强方位感
    for gx in range(-350, 351, 50):
        ax.plot([gx, gx], [-405, 405], color="#e2e8f0", lw=0.5, zorder=0.5)
    for gy in range(-350, 351, 50):
        ax.plot([-395, 395], [gy, gy], color="#e2e8f0", lw=0.5, zorder=0.5)

    # 校内 leisure（运动场地）
    for l in G["leisure"]:
        pts = [(p[0], p[1]) for p in l["polygon_local_m"][:-1]]
        ax.add_patch(MplPolygon(pts, closed=True, facecolor=PAL["leisure_fill"], edgecolor=PAL["leisure_edge"],
                                lw=0.9, alpha=0.75, zorder=2.5))

    # 校内道路（按校区裁剪）
    for r in G["roads"]:
        code = "S" if r["campus"] == "南校区" else "N"
        pts = r["geometry_local_m"]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        lw = 2.2 if r["kind"] == "vehicular" else (1.5 if r["kind"] == "service" else 1.1)
        col = "#8fa0b3" if r["kind"] != "footway" else "#64748b"
        ls = "-" if r["kind"] != "footway" else (0, (3, 2))
        ln, = ax.plot(xs, ys, color=col, lw=lw, ls=ls, alpha=0.9, zorder=2, solid_capstyle="round")
        ln.set_clip_path(campus_patch[code])

    # 建筑轮廓
    for b in BUILDINGS:
        code = "S" if b["campus"] == "南校区" else "N"
        ax.add_patch(MplPolygon(poly_xy(b["local_polygon"][:-1]), closed=True,
                                facecolor=PAL[f"{code}_bldg"], edgecolor=PAL[f"{code}_bldg_edge"],
                                lw=1.15, alpha=0.72, zorder=4, joinstyle="round"))

    # 校区边界（粗线在上，清晰可辨）
    for code in ("S", "N"):
        c = CAMPUS[code]
        pts = poly_xy(c["polygon_local_m"])
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=PAL[f"{code}_edge"], lw=2.8, zorder=6,
                solid_joinstyle="round", solid_capstyle="round")

    # 建筑 ID 标注
    for b in BUILDINGS:
        code = "S" if b["campus"] == "南校区" else "N"
        cx, cy = b["local_centroid"]
        dx, dy = LABEL_OFFSETS.get(b["id"], (0, 0))
        edge_col = PAL[f"{code}_edge"]
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            ax.text(cx, cy, b["id"], ha="center", va="center", fontsize=8.6, fontweight="bold",
                    color="#0b1220", zorder=12,
                    bbox=dict(boxstyle="round,pad=0.16,rounding_size=0.35", fc="white", ec=edge_col, lw=0.75, alpha=0.93))
        else:
            ax.annotate(b["id"], xy=(cx, cy), xytext=(cx + dx, cy + dy), textcoords="data",
                        ha="center", va="center", fontsize=8.6, fontweight="bold", color="#0b1220", zorder=12,
                        bbox=dict(boxstyle="round,pad=0.16,rounding_size=0.35", fc="white", ec=edge_col, lw=0.75, alpha=0.95),
                        arrowprops=dict(arrowstyle="-", color="#334155", lw=0.9, shrinkA=1.5, shrinkB=2.0, alpha=0.9))

    # ---------------- 图例（左上留白） ----------------
    handles = [
        Patch(facecolor=PAL["S_fill"], edgecolor=PAL["S_edge"], lw=2.4, label="南校区 OSM 边界 · way 331503475（14.02 ha）"),
        Patch(facecolor=PAL["N_fill"], edgecolor=PAL["N_edge"], lw=2.4, label="北校区 OSM 边界 · way 331503477（10.03 ha）"),
        Patch(facecolor=PAL["S_bldg"], edgecolor=PAL["S_bldg_edge"], alpha=0.8, label="南校区建筑轮廓 HZ-S-01 … HZ-S-33（33 栋）"),
        Patch(facecolor=PAL["N_bldg"], edgecolor=PAL["N_bldg_edge"], alpha=0.8, label="北校区建筑轮廓 HZ-N-01 … HZ-N-15（15 栋）"),
        Patch(facecolor=PAL["leisure_fill"], edgecolor=PAL["leisure_edge"], alpha=0.8, label="OSM leisure=pitch 运动场地（15 处，仅场地不计入建筑）"),
        Line2D([0], [0], color="#8fa0b3", lw=1.8, label="OSM 校内道路（service / residential / footway）"),
    ]
    leg = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.012, 0.985), frameon=True,
                    facecolor="white", edgecolor="#cbd5e1", framealpha=0.96, fontsize=10.2,
                    title="图例  LEGEND", title_fontsize=11.5, borderpad=0.9, labelspacing=0.62, handlelength=1.9)
    leg.get_title().set_fontweight("bold")
    leg.set_zorder(30)

    # ---------------- 右下统计卡（校园外留白） ----------------
    st = G["stats"]; sc = st["by_campus"]
    info = (
        "校区面积（局部切平面）   建筑基底面积\n"
        f"南 HZ-S   {sc['S']['building_count']} 栋   {CAMPUS['S']['area_ha']:.2f} ha      {sc['S']['building_footprint_sum_m2']:,.1f} m²\n"
        f"北 HZ-N   {sc['N']['building_count']} 栋   {CAMPUS['N']['area_ha']:.2f} ha      {sc['N']['building_footprint_sum_m2']:,.1f} m²\n"
        f"合计       {st['building_count_total']} 栋   {st['boundary_area_ha_local_projection']:.2f} ha      {st['building_footprint_sum_m2']:,.1f} m²\n"
        f"建筑基底占校界面积 {st['overall_footprint_coverage_ratio']*100:.1f}%（基底为 OSM 轮廓面积，非总建筑面积）"
    )
    ax.text(0.985, 0.015, info, transform=ax.transAxes, ha="right", va="bottom", fontsize=9.0, color="#1e293b",
            family="Microsoft YaHei", linespacing=1.65, zorder=25,
            bbox=dict(boxstyle="round,pad=0.65", fc="white", ec="#cbd5e1", lw=1.0, alpha=0.96))

    # ---------------- 比例尺（左下） ----------------
    sx, sy = -386.0, -398.0
    ax.add_patch(plt.Rectangle((sx, sy - 1.3), 50, 2.6, facecolor="#0f172a", edgecolor="#0f172a", zorder=20))
    ax.add_patch(plt.Rectangle((sx + 50, sy - 1.3), 50, 2.6, facecolor="white", edgecolor="#0f172a", lw=0.8, zorder=20))
    for xx in (sx, sx + 50, sx + 100):
        ax.plot([xx, xx], [sy - 1.3, sy + 1.3], color="#0f172a", lw=1.0, zorder=21)
    ax.text(sx, sy + 7.0, "0", ha="center", va="bottom", fontsize=8.5, color="#0f172a", zorder=21)
    ax.text(sx + 50, sy + 7.0, "50", ha="center", va="bottom", fontsize=8.5, color="#0f172a", zorder=21)
    ax.text(sx + 100, sy + 7.0, "100 m", ha="left", va="bottom", fontsize=8.5, color="#0f172a", zorder=21)
    ax.text(sx, sy - 6.0, "局部米制 · 原图等距圆柱近似（非测绘）", ha="left", va="top", fontsize=7.6, color="#64748b", zorder=21)

    # ---------------- 指北针（右下靠边） ----------------
    nx, ny = 374.0, -247.0
    ax.annotate("", xy=(nx, ny + 48), xytext=(nx, ny), arrowprops=dict(arrowstyle="-|>", color="#0f172a", lw=2.0, mutation_scale=18), zorder=22)
    ax.text(nx, ny + 53, "N", ha="center", va="bottom", fontsize=13, fontweight="bold", color="#0f172a", zorder=22)
    ax.text(nx, ny - 5, "北", ha="center", va="top", fontsize=9.5, color="#334155", zorder=22)

    # 坐标方向小注（左下比例尺上方）
    ax.text(-386, -380.5, "坐标：+X 东 · +Y 北 · 原点 (0,0) = 两校区包围盒中心 (120.15196745°E, 30.3209689°N)",
            ha="left", va="bottom", fontsize=8.0, color="#475569", zorder=21,
            bbox=dict(boxstyle="round,pad=0.3", fc="#f8fafc", ec="none", alpha=0.85))

    # ---------------- 标题 / 脚注 ----------------
    fig.text(0.5, 0.9755, "浙江树人学院杭州拱宸桥校区｜OSM 建筑分布与南北校区边界",
             ha="center", va="top", fontsize=25, fontweight="bold", color="#0f172a")
    fig.text(0.5, 0.9495,
             "48 栋 OSM 建筑轮廓（北校区 HZ-N-01…HZ-N-15 · 15 栋；南校区 HZ-S-01…HZ-S-33 · 33 栋）｜编号按质心纬度由北到南、同纬由西到东｜中性编号，非正式楼名",
             ha="center", va="top", fontsize=10.8, color="#334155")
    fig.text(0.5, 0.022,
             "数据：© OpenStreetMap contributors（ODbL），OSM base 2026-12-24T13:22–13:24Z，访问日 2026-12-24｜资料复原示意（非测绘）｜OSM 建筑全部仅 building=yes：正式名称、层数、高度均待核实",
             ha="center", va="bottom", fontsize=8.6, color="#64748b")
    fig.text(0.5, 0.008,
             "说明：底图为 OSM 矢量几何按 schema.md 冻结公式投影到局部切平面；leisure 运动场地与道路仅作空间参照；未使用任何杨汛桥校区数据。",
             ha="center", va="bottom", fontsize=8.4, color="#94a3b8")

    out = MAPS / "01_osm_campus_buildings.png"
    fig.savefig(out, dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)
    print("wrote", out, out.stat().st_size)


# ============================================================================
# 02 卫星底图套合（Esri World Imagery z19 -> 局部等距圆柱网格 -> 矢量叠加）
# ============================================================================
OVERLAY_EXT = (-394.0, 394.0, -405.0, 405.0)
OVERLAY_SCALE = 4.0  # px per m


def build_warped_base():
    meta = json.load(open(RAW / "esri_z19_tiles_meta.json", encoding="utf-8"))
    z = meta["zoom"]; tx0, tx1 = meta["tile_x_range"]; ty0, ty1 = meta["tile_y_range"]
    ncols = tx1 - tx0 + 1; nrows = ty1 - ty0 + 1
    mosaic = np.zeros((nrows * 256, ncols * 256, 3), dtype=np.uint8)
    for r, ty in enumerate(range(ty0, ty1 + 1)):
        for c, tx in enumerate(range(tx0, tx1 + 1)):
            p = RAW / "esri_z19_tiles" / str(z) / f"{ty}_{tx}.jpg"
            im = np.asarray(Image.open(p).convert("RGB"))
            assert im.shape == (256, 256, 3)
            mosaic[r * 256:(r + 1) * 256, c * 256:(c + 1) * 256] = im
    xmin, xmax, ymin, ymax = OVERLAY_EXT
    W = int(round((xmax - xmin) * OVERLAY_SCALE)); H = int(round((ymax - ymin) * OVERLAY_SCALE))
    xs = xmin + (np.arange(W, dtype=np.float64) + 0.5) / OVERLAY_SCALE
    ys = ymax - (np.arange(H, dtype=np.float64) + 0.5) / OVERLAY_SCALE
    LON0, LAT0 = G["origin_lon"], G["origin_lat"]
    C = math.cos(math.radians(LAT0))
    lon = LON0 + xs / (111320.0 * C)
    lat = LAT0 + ys / 110540.0
    n = 2 ** z
    gx = (lon + 180.0) / 360.0 * n * 256.0                       # global pixel x (WebMercator)
    gy = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2.0 * n * 256.0
    # pixel center -> array index
    col = gx - tx0 * 256.0 - 0.5
    row = gy - ty0 * 256.0 - 0.5
    assert col.min() > 0 and col.max() < mosaic.shape[1] - 1, (col.min(), col.max(), mosaic.shape)
    assert row.min() > 0 and row.max() < mosaic.shape[0] - 1, (row.min(), row.max(), mosaic.shape)
    c0 = np.floor(col).astype(np.int32); c1 = c0 + 1; wx = (col - c0).astype(np.float32)
    r0 = np.floor(row).astype(np.int32); r1 = r0 + 1; wy = (row - r0).astype(np.float32)
    m = mosaic.astype(np.float32)
    # 先横向插值（所有行）
    tmp = m[:, c0, :] * (1.0 - wx)[None, :, None] + m[:, c1, :] * wx[None, :, None]
    out = tmp[r0, :, :] * (1.0 - wy)[:, None, None] + tmp[r1, :, :] * wy[:, None, None]
    out = np.clip(out + 0.5, 0, 255).astype(np.uint8)
    return out, meta


def text_stroke(lw=2.6, fg="black", alpha=0.8):
    return [pe.withStroke(linewidth=lw, foreground=fg, alpha=alpha)]


def build_overlay():
    base, meta = build_warped_base()
    xmin, xmax, ymin, ymax = OVERLAY_EXT
    # 可选：保存无叠加的局部底图（便于核对）
    # Image.fromarray(base).save(MAPS / "02_satellite_base_local.jpg", quality=92)
    DPI = 200
    fig = plt.figure(figsize=(17.0, 19.5), dpi=DPI, facecolor="#08111f")
    ax = fig.add_axes([0.032, 0.0912, 0.936, 0.8388])
    ax.imshow(base, extent=[xmin, xmax, ymin, ymax], origin="upper", interpolation="bilinear", zorder=0)
    ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal", adjustable="box"); ax.axis("off")

    OS, ON = "#ffb703", "#4cc9f0"   # 南：琥珀；北：青
    FS, FN = "#fb8500", "#00b4d8"

    # 略压暗底图以提高叠加可读性（很轻的暗色层）
    ax.add_patch(plt.Rectangle((xmin, ymin), xmax - xmin, ymax - ymin, facecolor="#06101e", alpha=0.10, zorder=0.5, lw=0))

    # 建筑：先深色描边垫底，再亮色边+半透明填充
    for b in BUILDINGS:
        code = "S" if b["campus"] == "南校区" else "N"
        pts = [(p[0], p[1]) for p in b["local_polygon"][:-1]]
        ecol = OS if code == "S" else ON
        fcol = FS if code == "S" else FN
        ax.add_patch(MplPolygon(pts, closed=True, facecolor="none", edgecolor="#04101d", lw=2.7, alpha=0.78, zorder=4, joinstyle="round"))
        ax.add_patch(MplPolygon(pts, closed=True, facecolor=fcol, edgecolor=ecol, lw=1.35, alpha=0.42, zorder=5, joinstyle="round"))

    # 边界：深色底光 + 亮色主线
    for code in ("S", "N"):
        pts = poly_xy(CAMPUS[code]["polygon_local_m"])
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        ax.plot(xs, ys, color="#020617", lw=5.6, alpha=0.72, zorder=7, solid_joinstyle="round", solid_capstyle="round")
        ax.plot(xs, ys, color=OS if code == "S" else ON, lw=2.9, zorder=8, solid_joinstyle="round", solid_capstyle="round")

    # 校区名（放在各自北侧界外留白处，带描边）
    ax.text(-388, -2, "南校区  HZ-S  ·  33 栋", ha="left", va="bottom", fontsize=15.5, fontweight="bold", color=OS,
            zorder=15, path_effects=text_stroke(3.8, "#04101d", 0.9))
    ax.text(78, 384.5, "北校区  HZ-N  ·  15 栋", ha="left", va="bottom", fontsize=15.5, fontweight="bold", color=ON,
            zorder=15, path_effects=text_stroke(3.8, "#04101d", 0.9))

    # ID 标注：深色圆角底、白字、主题色边；小建筑用引线
    for b in BUILDINGS:
        code = "S" if b["campus"] == "南校区" else "N"
        cx, cy = b["local_centroid"]
        dx, dy = LABEL_OFFSETS.get(b["id"], (0, 0))
        ecol = OS if code == "S" else ON
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            ax.text(cx, cy, b["id"], ha="center", va="center", fontsize=8.5, fontweight="bold", color="white", zorder=16,
                    bbox=dict(boxstyle="round,pad=0.17,rounding_size=0.35", fc="#07111f", ec=ecol, lw=1.1, alpha=0.86))
        else:
            ann = ax.annotate(b["id"], xy=(cx, cy), xytext=(cx + dx, cy + dy), textcoords="data", ha="center", va="center",
                              fontsize=8.5, fontweight="bold", color="white", zorder=16,
                              bbox=dict(boxstyle="round,pad=0.17,rounding_size=0.35", fc="#07111f", ec=ecol, lw=1.1, alpha=0.90),
                              arrowprops=dict(arrowstyle="-", color="#ffffff", lw=1.0, shrinkA=1.5, shrinkB=2.0, alpha=0.95))
            if ann.arrow_patch is not None:
                ann.arrow_patch.set_path_effects([pe.Stroke(linewidth=2.6, foreground="#04101d", alpha=0.8), pe.Normal()])
                ann.arrow_patch.set_zorder(14)

    # 比例尺（左下角，叠在影像上，深色底条）
    sx, sy = -386.0, -397.5
    ax.add_patch(plt.Rectangle((sx - 8, sy - 17), 158, 33, facecolor="#07111f", alpha=0.72, ec="#94a3b8", lw=0.6, zorder=18))
    ax.add_patch(plt.Rectangle((sx, sy - 1.2), 50, 2.4, facecolor="white", edgecolor="white", zorder=19))
    ax.add_patch(plt.Rectangle((sx + 50, sy - 1.2), 50, 2.4, facecolor="none", edgecolor="white", lw=1.0, zorder=19))
    for xx in (sx, sx + 50, sx + 100):
        ax.plot([xx, xx], [sy - 2.0, sy + 2.0], color="white", lw=1.1, zorder=19)
    ax.text(sx, sy + 5.2, "0", ha="center", va="bottom", fontsize=8.0, color="white", zorder=19)
    ax.text(sx + 50, sy + 5.2, "50", ha="center", va="bottom", fontsize=8.0, color="white", zorder=19)
    ax.text(sx + 100, sy + 5.2, "100 m", ha="left", va="bottom", fontsize=8.0, color="white", zorder=19)

    # 指北针（右下角影像上）
    nx, ny = 372.0, -238.0
    ax.add_patch(plt.Circle((nx, ny + 22), 25, facecolor="#07111f", alpha=0.72, ec="#94a3b8", lw=0.6, zorder=18))
    ax.annotate("", xy=(nx, ny + 40), xytext=(nx, ny + 4), arrowprops=dict(arrowstyle="-|>", color="white", lw=2.2, mutation_scale=18), zorder=19)
    ax.text(nx, ny + 42, "N", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color="white", zorder=19)

    # ---------------- 暗底标题 / 图例 / 版权 ----------------
    fig.text(0.5, 0.9775, "杭州拱宸桥校区｜OSM 建筑轮廓 × Esri World Imagery 卫星底图套合核对",
             ha="center", va="top", fontsize=22.5, fontweight="bold", color="#f8fafc")
    fig.text(0.5, 0.9480,
             "OSM 边界与 48 栋建筑轮廓按冻结局部米制公式叠加到底图（+X 东 / +Y 北）｜北 HZ-N-01…15（15 栋）· 南 HZ-S-01…33（33 栋）｜卫星影像仅作位置/形状核对，未用于提取或修改几何",
             ha="center", va="top", fontsize=9.8, color="#cbd5e1")
    handles = [
        Line2D([0], [0], color=OS, lw=3.0, label="南校区 OSM 边界（way 331503475）"),
        Line2D([0], [0], color=ON, lw=3.0, label="北校区 OSM 边界（way 331503477）"),
        Patch(facecolor=FS, edgecolor=OS, lw=1.3, alpha=0.62, label="南校区建筑轮廓 HZ-S-xx（33）"),
        Patch(facecolor=FN, edgecolor=ON, lw=1.3, alpha=0.62, label="北校区建筑轮廓 HZ-N-xx（15）"),
    ]
    leg = fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.050), ncol=4, frameon=False,
                     fontsize=9.8, labelcolor="#e2e8f0", handlelength=1.8, columnspacing=2.2, handletextpad=0.6)
    fig.text(0.5, 0.030,
             "底图影像：Esri World Imagery（z19，瓦片获取/访问日 2026-12-24）· Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community｜OSM 数据：© OpenStreetMap contributors（ODbL，base 2026-12-24T13:22–13:24Z）",
             ha="center", va="bottom", fontsize=8.3, color="#cbd5e1")
    fig.text(0.5, 0.013,
             "资料复原示意（非测绘）｜底图仅用于 OSM 轮廓套合核对；影像在局部等距圆柱网格上按 Web Mercator 精确重采样后叠加｜编号为中性待核名，非正式楼名｜未使用任何杨汛桥校区数据",
             ha="center", va="bottom", fontsize=8.1, color="#94a3b8")

    out = MAPS / "02_satellite_overlay.jpg"
    fig.savefig(out, dpi=DPI, facecolor=fig.get_facecolor(), pil_kwargs={"quality": 93, "subsampling": 0, "optimize": True})
    plt.close(fig)
    print("wrote", out, out.stat().st_size, "base", base.shape)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("01", "all"):
        build_map01()
    if what in ("02", "all"):
        build_overlay()
