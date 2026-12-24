# -*- coding: utf-8 -*-
"""Agent D · 用 Pillow 绘制场地要素核对示意图（非测绘）。
读取 data/site/site_features.json 与只读 OSM 原始数据（用于校外水系/林地轮廓），
输出 data/site/site_plan_schematic.png。
"""
import os, json, math
from PIL import Image, ImageDraw, ImageFont

ROOT = r"D:\创造\hangzhou_campus"
SITE = os.path.join(ROOT, "data", "site")
D = json.load(open(os.path.join(SITE, "site_features.json"), encoding="utf-8"))
LON0, LAT0 = 120.15196745, 30.3209689
COSLAT = math.cos(math.radians(LAT0))
def loc(g): return ((g["lon"] - LON0) * 111320.0 * COSLAT, (g["lat"] - LAT0) * 110540.0)
def load(fn): return json.load(open(os.path.join(ROOT, fn), encoding="utf-8"))["elements"]

W, H = 3360, 2740
BG = (245, 242, 234)
INK = (41, 46, 52)
MUTED = (102, 104, 108)
FONT_R = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"
def fr(sz): return ImageFont.truetype(FONT_R, sz)
def fb(sz): return ImageFont.truetype(FONT_B, sz)

# 地图视窗（本地 m）
XMIN, XMAX, YMIN, YMAX = -600.0, 640.0, -470.0, 560.0
MAP_L, MAP_T, MAP_W = 52, 178, 2160
SCALE = MAP_W / (XMAX - XMIN)
MAP_H = int(round((YMAX - YMIN) * SCALE))

canvas = Image.new("RGB", (W, H), BG)
drw = ImageDraw.Draw(canvas)

# ---------- 标题 ----------
drw.rounded_rectangle((MAP_L, 42, MAP_L + 10, 150), radius=5, fill=(31, 99, 158))
drw.text((MAP_L + 30, 36), "浙江树人学院 · 杭州拱宸桥校区　场地要素示意", font=fb(58), fill=INK)
drw.text((MAP_L + 32, 116), "道路 / 建筑轮廓 / 体育场地 / 出入口 / 植被候选核对图　·　资料复原示意（非测绘）　·　OSM 快照 2026-12-24　·　仅杭州校区，未用杨汛桥数据", font=fr(27), fill=(74, 78, 84))
drw.text((W - 520, 58), "site_features.json 配套图", font=fb(27), fill=(31, 99, 158))

# ---------- 地图图层 ----------
mp = Image.new("RGBA", (MAP_W, MAP_H), (250, 248, 242, 255))
md = ImageDraw.Draw(mp)
def px(p): return ((p[0] - XMIN) * SCALE, (YMAX - p[1]) * SCALE)
def pxp(p):
    q = px(p); return (q[0], q[1])
def line_world(pts, fill, width, joint="curve"):
    seq = [px(p) for p in pts]
    if len(seq) < 2: return
    md.line(seq, fill=fill, width=max(1, int(width)), joint=joint)
    # round caps
    rr = max(1, int(width)) / 2.0
    for q in (seq[0], seq[-1]):
        md.ellipse((q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr), fill=fill)

# 淡网格 100 m
for gx in range(-600, 601, 100):
    x = (gx - XMIN) * SCALE
    md.line([(x, 0), (x, MAP_H)], fill=(60, 60, 60, 16), width=1)
for gy in range(-400, 501, 100):
    y = (YMAX - gy) * SCALE
    md.line([(0, y), (MAP_W, y)], fill=(60, 60, 60, 16), width=1)

land = load("osm_landscape.json")
bld = load("osm_buildings.json")

# 校外绿地/林地底色（仅语境）
for e in land:
    t = e.get("tags", {})
    if t.get("natural") == "wood" or t.get("leisure") == "park":
        pts = [loc(g) for g in e["geometry"]]
        if len(pts) >= 3:
            md.polygon([px(p) for p in pts], fill=(228, 239, 219, 190))

# 校外水系（仅语境）
WATER_FILL = (188, 224, 240, 255); WATER_LINE = (116, 183, 216, 255)
for e in land:
    t = e.get("tags", {})
    if t.get("natural") == "water":
        pts = [loc(g) for g in e["geometry"]]
        if len(pts) >= 3:
            md.polygon([px(p) for p in pts], fill=WATER_FILL, outline=(120, 178, 205, 255))
            seq = [px(p) for p in pts]
            md.line(seq + [seq[0]], fill=WATER_LINE, width=2, joint="curve")
for e in land:
    t = e.get("tags", {})
    if t.get("waterway"):
        pts = [loc(g) for g in e["geometry"]]
        line_world(pts, WATER_LINE, 4.5)

# 校园多边形底色
SOUTH = D["boundaries"]["south"]["ring_local_m"]
NORTH = D["boundaries"]["north"]["ring_local_m"]
md.polygon([px(p) for p in SOUTH], fill=(234, 243, 252, 255))
md.polygon([px(p) for p in NORTH], fill=(248, 238, 250, 255))

# 建筑轮廓（校内深、校外浅）
def pip(pt, poly):
    x, y = pt; inside = False; n = len(poly); j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi): inside = not inside
        j = i
    return inside
for e in bld:
    pts = [loc(g) for g in e["geometry"]]
    if len(pts) < 3: continue
    # bbox screen cull
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    if max(xs) < XMIN or min(xs) > XMAX or max(ys) < YMIN or min(ys) > YMAX: continue
    c = (sum(xs) / len(xs), sum(ys) / len(ys)); ins = pip(c, SOUTH) or pip(c, NORTH)
    if ins:
        md.polygon([px(p) for p in pts], fill=(171, 164, 150, 255), outline=(112, 104, 90, 255))
        seq = [px(p) for p in pts]
        md.line(seq, fill=(112, 104, 90, 255), width=1, joint="curve")
    else:
        md.polygon([px(p) for p in pts], fill=(224, 220, 212, 255), outline=(193, 187, 175, 255))

# ---------- 体育场地 ----------
SP_FILL = {"basketball": (235, 147, 94, 255), "volleyball": (244, 202, 107, 255), "soccer": (131, 196, 122, 255), "athletics": (222, 128, 106, 255)}
SP_EDGE = {"basketball": (145, 78, 38, 255), "volleyball": (156, 112, 24, 255), "soccer": (48, 113, 55, 255), "athletics": (152, 64, 52, 255)}
for s in D["sports"]:
    pts = [tuple(p) for p in s["outline_local_m"]]
    sp = s["sport_effective"]
    md.polygon([px(p) for p in pts], fill=SP_FILL.get(sp, (200, 200, 200, 255)))
    seq = [px(p) for p in pts]
    md.line(seq, fill=SP_EDGE.get(sp, (80, 80, 80, 255)), width=2, joint="curve")
    if s["osm_way_id"] == 524383311:
        # 示意性内场草坪（按外轮廓向质心收缩，仅示意，不是实测跑道/草坪边界）
        cx, cy = s["centroid_local_m"]
        inner = [(cx + (p[0] - cx) * 0.68, cy + (p[1] - cy) * 0.84) for p in pts]
        md.polygon([px(p) for p in inner], fill=(154, 202, 141, 255), outline=(83, 139, 86, 255))
        seq = [px(p) for p in inner]
        md.line(seq, fill=(83, 139, 86, 255), width=2, joint="curve")

# ---------- 道路 ----------
def layer_order(rd):
    if rd["inside_campus"]:
        return {"service": 40, "vehicular": 45, "footway": 50}.get(rd["kind"], 41)
    cls = rd["road_class"]
    return {"city_footway": 10, "city_service": 11, "city_residential": 14, "city_unclassified": 15,
            "city_tertiary": 20, "city_secondary": 25, "city_primary": 30, "city_cycleway": 12}.get(cls, 16)

def style(rd):
    """返回 (fill, casing, casing_extra, drawn_width_scale, dashed_flag)."""
    if rd["inside_campus"]:
        if rd["kind"] == "vehicular": return (31, 102, 184, 255), (255, 255, 255, 255), 3, 1.0
        if rd["kind"] == "service": return (95, 160, 211, 255), (243, 248, 252, 255), 1, 1.0
        if rd["kind"] == "footway": return (22, 148, 100, 255), None, 0, 1.0
        return (120, 120, 120, 255), None, 0, 1.0
    cls = rd["road_class"]
    if cls == "city_primary": return (242, 164, 112, 255), (163, 92, 43, 255), 2, 1.0
    if cls == "city_secondary": return (248, 210, 135, 255), (179, 132, 52, 255), 2, 1.0
    if cls == "city_tertiary": return (244, 228, 162, 255), (177, 156, 85, 255), 2, 1.0
    if cls == "city_unclassified":
        if rd.get("name") == "舟山东路": return (255, 255, 255, 255), (92, 92, 92, 255), 2, 1.0
        return (240, 236, 225, 255), (160, 153, 137, 255), 1, 1.0
    if cls == "city_residential":
        if rd.get("name") == "树人街": return (255, 255, 255, 255), (100, 100, 100, 255), 2, 1.0
        return (240, 234, 222, 255), (171, 160, 143, 255), 1, 1.0
    if cls == "city_service": return (216, 211, 199, 255), None, 0, 1.0
    if cls == "city_footway": return (150, 190, 155, 255), None, 0, 1.0
    return (200, 200, 200, 255), None, 0, 1.0

roads_sorted = sorted(D["roads"], key=layer_order)
# group by order; first casings then fills
orders = sorted(set(layer_order(r) for r in roads_sorted))
for ordv in orders:
    group = [r for r in roads_sorted if layer_order(r) == ordv]
    for rd in group:
        fill, casing, extra, ws = style(rd)
        if casing is None: continue
        w = rd["width_m"] * SCALE * ws
        if rd["inside_campus"] and rd["kind"] == "footway": continue
        line_world(rd["centerline_local_m"], casing, w + 2 * extra)
    for rd in group:
        fill, casing, extra, ws = style(rd)
        w = rd["width_m"] * SCALE * ws
        if rd["inside_campus"] and rd["kind"] == "footway":
            w = max(3.0, w)
        line_world(rd["centerline_local_m"], fill, w)

# ---------- 植被候选点 ----------
TREE_COL = {"broadleaf_round": (48, 119, 68, 205), "small_ornamental": (111, 157, 70, 205), "conical_accent": (74, 131, 106, 205)}
TREE_EDGE = {"broadleaf_round": (26, 82, 45, 230), "small_ornamental": (73, 117, 45, 230), "conical_accent": (37, 91, 79, 230)}
for v in D["vegetation_points"]:
    x, y = px(v["local_m"]); r = v["canopy_radius_m"] * SCALE
    md.ellipse((x - r, y - r, x + r, y + r), fill=TREE_COL[v["prototype"]], outline=TREE_EDGE[v["prototype"]], width=1)

# ---------- 树人广场占位（示意） ----------
import math as _m
cx, cy = (-20.0, -172.0); rx, ry = 23.0, 18.0
# dashed ellipse
for k in range(0, 360, 12):
    a0 = _m.radians(k); a1 = _m.radians(k + 7)
    p0 = ((cx + rx * _m.cos(a0) - XMIN) * SCALE, (YMAX - (cy + ry * _m.sin(a0))) * SCALE)
    p1 = ((cx + rx * _m.cos(a1) - XMIN) * SCALE, (YMAX - (cy + ry * _m.sin(a1))) * SCALE)
    md.line([p0, p1], fill=(196, 132, 20, 255), width=3)

# ---------- 校园边界 ----------
for ring, col in [(SOUTH, (18, 82, 170, 255)), (NORTH, (166, 36, 143, 255))]:
    seq = [px(p) for p in ring]
    md.line(seq, fill=(255, 255, 255, 230), width=8, joint="curve")
    md.line(seq, fill=col, width=5, joint="curve")

# ---------- 地图标注工具 ----------
def label(text, xy, font, fill, halo=(255, 255, 255), sw=3, anchor="mm"):
    md.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=halo)

def tag(text, xy, font, fg, border, bg=(255, 255, 255, 238), pad=(9, 5), radius=8, anchor="mm"):
    """圆角标签；xy为标签中心（anchor='mm'）。"""
    bb = md.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]; th = bb[3] - bb[1]
    x = xy[0] - tw / 2 - pad[0]; y = xy[1] - th / 2 - pad[1] - 2
    r = (x, y, x + tw + 2 * pad[0], y + th + 2 * pad[1])
    md.rounded_rectangle(r, radius=radius, fill=bg, outline=border, width=2)
    md.text((xy[0], xy[1] - 1), text, font=font, fill=fg, anchor="mm")
    return r

# 校区标签
tag("南校区", px((-250, -42)), fb(34), (18, 82, 170), (18, 82, 170))
tag("北校区", px((112, 346)), fb(34), (166, 36, 143), (166, 36, 143))

# 道路名
ROAD_LABEL_FONT = fb(23)
for txt, pos in [("沈半路", (262, -318)), ("湖州街", (436, 206)), ("舟山东路", (28, -2)), ("树人街", (-238, -399)), ("东教路", (-462, 228)), ("台州路", (-540, 110)), ("衢州东街", (-520, -160))]:
    label(txt, px(pos), ROAD_LABEL_FONT, (70, 62, 52), halo=(255, 255, 255), sw=3)
# 湖州街/东教路等位置若压线，仍可读（白描边）

# 体育标签
SP_LABEL_FONT = fb(19)
label("篮球场×3", px((-194, -140)), SP_LABEL_FONT, (92, 45, 18), sw=2)
label("篮球场×2", px((244, -121)), SP_LABEL_FONT, (92, 45, 18), sw=2)
label("篮球场×5", px((114, 101)), SP_LABEL_FONT, (92, 45, 18), sw=2)
label("篮球场×2", px((117, 160)), SP_LABEL_FONT, (92, 45, 18), sw=2)
label("排球场", px((89, 218)), SP_LABEL_FONT, (99, 66, 10), sw=2)
label("足球场", px((131, 219)), SP_LABEL_FONT, (25, 82, 31), sw=2)

# 植被/占位等图面小注
# 树人广场占位标签放在椭圆下方偏左，避免盖住树点
tag("树人广场（占位示意）", px((-20, -204)), fb(18), (150, 92, 8), (196, 132, 20), bg=(255, 249, 236, 238), pad=(7, 3), radius=6)

# 校外语境标注（水系已在图例说明，避免与比例尺重叠不再重复）
label("城北体育公园方向（校外）", px((488, -430)), fr(20), (72, 116, 76), sw=3)

# 田径场标签：放在场地内场
label("北校区田径场", px((307, 214)), fb(21), (38, 88, 48), halo=(232, 247, 228), sw=2)
label("（操场·用途推断）", px((307, 198)), fr(17), (38, 88, 48), halo=(232, 247, 228), sw=2)

# ---------- 出入口 ----------
cols = {"EN-01": (198, 40, 40), "EN-02": (198, 40, 40), "EN-03": (160, 82, 20), "EN-04": (198, 40, 40), "EN-05": (160, 82, 20)}
for g in D["entrances"]:
    x, y = px(g["local_m"]); c = cols[g["id"]]
    r = 11
    md.ellipse((x - r - 3, y - r - 3, x + r + 3, y + r + 3), fill=(255, 255, 255, 255))
    md.ellipse((x - r, y - r, x + r, y + r), fill=c + (255,))
    md.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 255, 255, 255))

# 标签位置与引线（相对于本地坐标）
gate_labels = {
 "EN-01": ("EN-01 南校区南门", (-145, -416), (-33.6, -377.1)),
 "EN-02": ("EN-02 南校区北门（点位推定）", (302, -72), (194.1, -21.7)),
 "EN-03": ("EN-03 南校区西门（点位示意）", (-486, -140), (-367.2, -104.5)),
 "EN-04": ("EN-04 北校区南门", (282, 18), (179.6, -11.5)),
 "EN-05": ("EN-05 北校区北门（候选）", (388, 452), (230.7, 379.6)),
}
for gid, (txt, tpos, marker) in gate_labels.items():
    tp = px(tpos); mpnt = px(marker)
    c = cols[gid]
    font = fb(23)
    bb = md.textbbox((0, 0), txt, font=font)
    tw = bb[2] - bb[0]; th = bb[3] - bb[1]
    rect = (tp[0] - tw / 2 - 10, tp[1] - th / 2 - 7, tp[0] + tw / 2 + 10, tp[1] + th / 2 + 9)
    # leader from nearest point on rect edge to marker
    nx = min(max(mpnt[0], rect[0]), rect[2]); ny = min(max(mpnt[1], rect[1]), rect[3])
    md.line([mpnt, (nx, ny)], fill=c + (255,), width=2)
    md.rounded_rectangle(rect, radius=9, fill=(255, 255, 255, 242), outline=c + (255,), width=2)
    md.text((tp[0], tp[1] - 1), txt, font=font, fill=c, anchor="mm")

# ---------- 指北针 & 比例尺 ----------
# 指北针右上角
nx, ny = MAP_W - 80, 78
md.rounded_rectangle((nx - 40, ny - 54, nx + 40, ny + 66), radius=12, fill=(255, 255, 255, 225), outline=(150, 150, 145, 255), width=1)
md.polygon([(nx, ny - 40), (nx - 15, ny + 6), (nx, ny - 3), (nx + 15, ny + 6)], fill=(40, 46, 52, 255))
md.line([(nx, ny - 3), (nx, ny + 28)], fill=(40, 46, 52, 255), width=3)
md.text((nx, ny + 42), "N", font=fb(24), fill=INK, anchor="mm")
# 比例尺左下
bx, by = 42, MAP_H - 44
bar_w = 100 * SCALE
md.rounded_rectangle((bx - 16, by - 42, bx + bar_w * 2 + 76, by + 24), radius=10, fill=(255, 255, 255, 232), outline=(160, 155, 145, 255), width=1)
for i in range(2):
    col = (35, 40, 45, 255) if i % 2 == 0 else (255, 255, 255, 255)
    md.rectangle((bx + i * bar_w, by - 8, bx + (i + 1) * bar_w, by + 6), fill=col, outline=(35, 40, 45, 255), width=2)
md.text((bx, by + 15), "0", font=fb(18), fill=INK, anchor="mm")
md.text((bx + bar_w, by + 15), "50", font=fb(18), fill=INK, anchor="mm")
md.text((bx + bar_w * 2, by + 15), "100 m", font=fb(18), fill=INK, anchor="mm")

# 坐标原点小注
md.text((MAP_W - 22, MAP_H - 22), "本地坐标：+X东 +Y北；原点(120.15196745, 30.3209689)；名义宽度/占位均为示意", font=fr(19), fill=(90, 92, 94), anchor="rs", stroke_width=3, stroke_fill=(250, 248, 242))

# 贴图 + 外框
canvas.paste(mp.convert("RGB"), (MAP_L, MAP_T))
drw.rectangle((MAP_L - 2, MAP_T - 2, MAP_L + MAP_W + 2, MAP_T + MAP_H + 2), outline=(120, 116, 105), width=3)

# ---------- 图例侧栏 ----------
LX, LY, LW, LH = 2242, 178, 1066, MAP_H
drw.rounded_rectangle((LX, LY, LX + LW, LY + LH), radius=22, fill=(255, 253, 247), outline=(160, 154, 140), width=2)
x0 = LX + 34; y = LY + 26
drw.text((x0, y), "图 例 与 核 对 要 点", font=fb(36), fill=(31, 99, 158)); y += 58

def section(title):
    global y
    drw.text((x0, y), title, font=fb(27), fill=INK); y += 42

def swatch_line(label, fill, casing, width_px, extra=""):
    global y
    yy = y + 17
    drw.line([(x0 + 4, yy), (x0 + 82, yy)], fill=casing, width=width_px + 4)
    drw.line([(x0 + 4, yy), (x0 + 82, yy)], fill=fill, width=width_px)
    drw.text((x0 + 100, y), label, font=fr(23), fill=INK)
    if extra:
        drw.text((LX + LW - 26, y), extra, font=fr(20), fill=MUTED, anchor="ra")
    y += 37

def swatch_box(label, fill, outline, extra=""):
    global y
    drw.rounded_rectangle((x0 + 6, y + 2, x0 + 70, y + 28), radius=5, fill=fill, outline=outline, width=2)
    drw.text((x0 + 100, y), label, font=fr(23), fill=INK)
    if extra:
        drw.text((LX + LW - 26, y), extra, font=fr(20), fill=MUTED, anchor="ra")
    y += 36

section("① 边界与建筑")
swatch_box("南校区 OSM 多边形边界", (234, 243, 252), (18, 82, 170), "W331503475 · 140,211㎡")
swatch_box("北校区 OSM 多边形边界", (248, 238, 250), (166, 36, 143), "W331503477 · 100,297㎡")
swatch_box("OSM 建筑轮廓（校内/校外浅灰）", (171, 164, 150), (112, 104, 90), "中立灰=未命名轮廓")
y += 8

section("② 道路（宽度全为名义估算）")
swatch_line("校内车行（residential） 6.0 m", (31, 102, 184), (255, 255, 255), 9, "4条 · 505 m")
swatch_line("校内服务/后勤道（service） 4.0 m", (95, 160, 211), (243, 248, 252), 6, "33条 · 4,544 m")
swatch_line("校内步道（footway） 1.8 m", (22, 148, 100), (22, 148, 100), 3, "1条 · 83 m")
swatch_line("城市主干（primary）≈40 m", (242, 164, 112), (163, 92, 43), 13, "沈半路")
swatch_line("城市次干（secondary）≈32 m", (248, 210, 135), (179, 132, 52), 12, "湖州街·含非机车道")
swatch_line("城市三级（tertiary）≈24 m", (244, 228, 162), (177, 156, 85), 10, "东教路/衢州东街")
swatch_line("一般道路/生活街巷 ≈9–16 m", (255, 255, 255), (110, 110, 110), 9, "舟山东路16/树人街12")
swatch_line("校外服务道 ≈5 m / 人行道 ≈2 m", (216, 211, 199), (216, 211, 199), 5, "仅背景")
drw.text((x0, y), "合计 236 条：校内 38（折算长约 5.11 km）/ 校外 198；校内路均无名称；无独立自行车道。", font=fr(20), fill=MUTED)
y += 42

section("③ 体育场地（OSM leisure=pitch，共15片）")
swatch_box("篮球场 12 片（南5 / 北7）", SP_FILL["basketball"], SP_EDGE["basketball"], "轮廓OSM")
swatch_box("排球场 1（北）· 足球场 1（北）", SP_FILL["soccer"], SP_EDGE["soccer"], "W524383322/323")
swatch_box("北校区田径场 1（SP-524383311）", SP_FILL["athletics"], SP_EDGE["athletics"], "W524383311 · 用途B级推断")
drw.text((x0, y), "OSM无sport标签；椭圆约98×179m+官方“北校区田径场”+官方图位置推断。", font=fr(20), fill=MUTED); y += 30
drw.text((x0, y), "校外18个pitch全部排除（含西北W524379991、西南W1503881531）；勿混入。", font=fr(20), fill=(160, 60, 40)); y += 42

section("④ 出入口（红=较可靠/普通，棕=点位待核）")
def gate_line(gid, text, col):
    global y
    drw.ellipse((x0 + 6, y + 8, x0 + 26, y + 28), fill=col + (255,), outline=(255, 255, 255), width=2)
    drw.ellipse((x0 + 12, y + 14, x0 + 20, y + 22), fill=(255, 255, 255))
    drw.text((x0 + 42, y), text, font=fr(23), fill=INK)
    y += 35
gate_line("EN-01", "EN-01 南校区南门（树人街8号）　名称A / 点位C", cols["EN-01"])
gate_line("EN-04", "EN-04 北校区南门（舟山东路36号）名称A / 点位B", cols["EN-04"])
gate_line("EN-02", "EN-02 南校区北门（舟山东路19号）名称A / 点位C推定", cols["EN-02"])
gate_line("EN-03", "EN-03 南校区西门　名称B（官方图）/ 点位D占位", cols["EN-03"])
gate_line("EN-05", "EN-05 北校区北门（湖州街）名称A / 点位D仅候选", cols["EN-05"])
drw.text((x0, y), "未确认：东门（善贤站侧）无官方/OSM gate依据 → 不建为正式校门。", font=fr(20), fill=(160, 60, 40)); y += 44

section("⑤ 植被、绿地与占位")
# tree legend
for i, (key, txt) in enumerate([("broadleaf_round", "圆冠阔叶常绿（意向）"), ("small_ornamental", "小乔木/观花常绿（意向）"), ("conical_accent", "尖塔/锥形（意向）")]):
    xx = x0 + 10 + i * 330
    drw.ellipse((xx, y + 5, xx + 22, y + 27), fill=TREE_COL[key][:3], outline=TREE_EDGE[key][:3])
    drw.text((xx + 30, y), txt, font=fr(20), fill=INK)
y += 40
drw.text((x0, y), "240 个程序化候选：南120/北120；阔叶144 / 小乔木60 / 锥形36（非实测树木）。", font=fr(21), fill=INK); y += 32
drw.text((x0, y), "避让：建筑≥3 m、边界≥3 m、路缘约≥1 m、体育≥2 m、广场/门址留空；上限240株。", font=fr(20), fill=MUTED); y += 34
drw.rounded_rectangle((x0 + 8, y + 4, x0 + 68, y + 26), radius=6, fill=(255, 249, 236), outline=(196, 132, 20), width=2)
drw.text((x0 + 100, y), "树人广场（占位椭圆，仅示意）——正式名称仅此一处；范围待核。", font=fr(21), fill=INK); y += 36
drw.text((x0, y), "绿地无OSM面；官方图语义节点：田径场内场、树人广场周边、致勤园、树人园。", font=fr(20), fill=MUTED); y += 44

section("⑥ 水体与地形")
drw.rounded_rectangle((x0 + 8, y + 2, x0 + 68, y + 26), radius=5, fill=WATER_FILL[:3], outline=WATER_LINE[:3], width=2)
drw.text((x0 + 100, y), "校外水系仅作语境：上塘河/热水河/红建河/姚家坝河等", font=fr(22), fill=INK); y += 35
drw.text((x0, y), "校内水体 0 处（水塘/湖/泉均无依据，不造湖不造泉）；地面统一 z=0。", font=fr(21), fill=INK); y += 34
drw.text((x0, y), "无可靠DEM/标高；校门门柱、台阶、路缘仅通用示意；OSM校内无steps/barrier/parking。", font=fr(20), fill=MUTED); y += 34

# ---------- 底部说明栏 ----------
FY = MAP_T + MAP_H + 30
FH = H - FY - 40
drw.rounded_rectangle((MAP_L, FY, W - MAP_L, FY + FH), radius=20, fill=(255, 253, 247), outline=(160, 154, 140), width=2)
fx = MAP_L + 34; fy = FY + 20
drw.text((fx, fy), "读图与核验提示", font=fb(32), fill=(31, 99, 158)); fy += 48
notes = [
 "1. 本图为资料复原核对示意，不是测绘成果。几何基线为 OpenStreetMap 众包数据（© OpenStreetMap contributors, ODbL；快照 2026-12-24），仅用官方网页/官微/官方示意图校核名称与相对位置；未使用任何杨汛桥校区资料。",
 "2. 统一本地坐标：origin lon=120.15196745, lat=30.3209689；x=(lon−lon0)×111320×cos(lat0)，y=(lat−lat0)×110540（m），+X东 +Y北 +Z上；WGS84 与本地坐标同时保存于 site_features.json。",
 "3. 道路：共236条OSM way，校内38条＝车行residential 4（名义6.0m）＋服务道service 33（4.0m）＋步道footway 1（1.8m），校内折算总长约5.11km；校外198条（含舟山东路、树人街、东教路、湖州街、沈半路等）。宽度全为名义估算；W833470431“树人学院/绍兴路”异常标签已排除。",
 "4. 体育：校内15片OSM pitch＝篮球12（南5/北7）、排球1、足球1、田径1；北校区田径场取W524383311（OSM无sport，B级推断）。体育馆只作官方POI线索，不把未命名OSM建筑强行命名。校外18个pitch、相邻浙大城市学院/源清中学设施均未计入；OSM里“晨苑食堂/校医务室/老体育馆”等非本校。",
 "5. 水域/绿化/广场：校内OSM水体0、草地或林地多边形0；上塘河等9个水体要素全在校外仅语境，绝不造湖/河/喷泉。树人广场仅有官方名称与“图信中心门前”相对位置，椭圆占位r≈23m×18m仅示意；致勤园/树人园等为官方图语义节点，边界待核。",
 "6. 出入口：EN-01南校区南门（A名称/C点位）、EN-04北校区南门（A/B）、EN-02南校区北门（A名称/C点位，由两侧自行车租赁点名推定）、EN-03南校区西门（B官方图/D占位）、EN-05北校区北门（A名称/D候选）。东门无依据不建；门磁开闭、台阶/坡道/门卫室形制均待核/示意，地面统一 z=0。",
 "7. 植被：240个程序化候选点（南120、北120；broadleaf_round 144 / small_ornamental 60 / conical_accent 36），非实测、非实际树种调查；按1m栅格避让建筑≥3m、边界≥3m、体育≥2m、树人广场占位及门址净空，道路边净距目标≈1.5m（实际最小约1.0m）；上限240株。树种中文名仅为低模原型意向（香樟/桂花/水杉类）。",
]
NF = fr(25)
fm = fr(22)
# 自动换行：按像素宽度折行
def wrap_px(text, font, maxw):
    out = []; cur = ""
    for ch in text:
        if drw.textlength(cur + ch, font=font) > maxw:
            out.append(cur); cur = ch
        else:
            cur += ch
    if cur: out.append(cur)
    return out
maxw = (W - 2 * MAP_L) - 68
for n in notes:
    lines = wrap_px(n, NF, maxw)
    for j, ln in enumerate(lines):
        drw.text((fx, fy), ln, font=NF, fill=INK)
        fy += 34
    fy += 6

outp = os.path.join(SITE, "site_plan_schematic.png")
canvas.save(outp, "PNG", optimize=True)
print("WROTE", outp, os.path.getsize(outp), "bytes", canvas.size, "map", MAP_W, MAP_H, "legend y_end", y, "footer y_end", fy, "footer bottom", FY + FH)
