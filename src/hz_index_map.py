# -*- coding: utf-8 -*-
"""杭州拱宸桥校区｜总平面建筑索引图（基于B基线+名称映射，非测绘示意）。"""
from pathlib import Path
import json, math
from PIL import Image, ImageDraw, ImageFont
from collections import Counter

R = Path(__file__).resolve().parents[1]
G = json.loads((R/"data/campus_geography.json").read_text(encoding="utf-8"))
N = json.loads((R/"data/name_mapping.json").read_text(encoding="utf-8"))["buildings"]
B = G["buildings"]
W, H = 2600, 2500
img = Image.new("RGB", (W, H), "#f7f4ed")
d = ImageDraw.Draw(img)
FONT = r"C:\Windows\Fonts\msyh.ttc"; BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
def F(sz, bold=False): return ImageFont.truetype(BOLD if bold else FONT, sz)

# extent based on local bounds incl small context margin
allpts = [p for c in G["campuses"] for p in c["polygon_local_m"]]
minx, maxx = min(p[0] for p in allpts)-42, max(p[0] for p in allpts)+42
miny, maxy = min(p[1] for p in allpts)-42, max(p[1] for p in allpts)+42
area = (48, 168, 2000, 2380)
sc = min((area[2]-area[0])/(maxx-minx), (area[3]-area[1])/(maxy-miny))
ox = area[0] + ((area[2]-area[0]) - sc*(maxx-minx))/2 - minx*sc
top = area[1] + ((area[3]-area[1]) - sc*(maxy-miny))/2 + maxy*sc
def P(pt): return (ox + float(pt[0])*sc, top - float(pt[1])*sc)
def poly(points, fill=None, outline=None, width=2):
    pts = [P(p) for p in points]
    if fill: d.polygon(pts, fill=fill)
    if outline: d.line(pts+[pts[0]], fill=outline, width=width, joint="curve")
def line(points, fill, width, joint="curve"):
    d.line([P(p) for p in points], fill=fill, width=max(1,int(round(width))), joint=joint)

# title
d.text((62, 40), "浙江树人学院 · 杭州拱宸桥校区", font=F(48, True), fill="#233236")
d.text((64, 108), "总平面建筑索引｜南北校区 · 48个建模单体｜资料复原示意 · 非测绘成果", font=F(25), fill="#697477")
d.rounded_rectangle((40, 152, 2010, 2410), radius=18, fill="#edf0e8", outline="#cdd4ca", width=2)

# context neighborhood roads (very pale) from geography roads with low alpha simulation
for r in G.get("roads", []):
    hw = r.get("highway"); pts = r.get("geometry_local_m", [])
    if len(pts) < 2: continue
    inside = r.get("in_campus", True)
    # draw only inside/near campus; context outside clip to visible area
    if not inside:
        # clip manually by visible bounds for crisp drawing
        if all((p[0] < minx-20 or p[0] > maxx+20 or p[1] < miny-20 or p[1] > maxy+20) for p in pts): continue
    if hw in ("footway", "steps", "cycleway", "path"):
        line(pts, "#f4efe2", max(2, 2.3*sc))
    else:
        wd = {"tertiary": 12.0, "secondary": 14.0, "primary": 18.0, "residential": 7.0, "service": 4.5, "unclassified": 7.5}.get(hw, 6.0)
        col = "#bdc5c6" if inside else "#d4d7d1"
        edge = "#e9ebe5" if inside else "#e8e9e3"
        line(pts, edge, (wd+1.8)*sc); line(pts, col, wd*sc)
# named context roads text from B roads_named_context_outside if present: add labels at known positions near campus
for txt, pos, col in [("舟山东路", (30,-15), "#6e7776"), ("树人街", (0,-403), "#6e7776"), ("东教路", (377,-95), "#6e7776"), ("湖州街", (70,398), "#7d8887")]:
    x,y=P(pos); d.text((x,y), txt, font=F(18, True), fill=col)

# campuses
for c in G["campuses"]:
    pts = c["polygon_local_m"]
    if pts[0] == pts[-1]: pts = pts[:-1]
    poly(pts, fill="#dce7d3", outline="#718c70", width=5)
    # campus label
    cx,cy = c["centroid_local_m"]; x,y=P((cx,cy)); 
    d.rounded_rectangle((x-182,y-15,x+182,y+15), radius=8, fill=(247,245,237,225))
    d.text((x-168,y-11), c["name"]+" · OSM范围", font=F(19, True), fill="#4f6651")

# sports pitches
for p in G.get("leisure", []):
    pts = p.get("polygon_local_m") or p.get("geometry_local_m") or []
    if len(pts)<3: continue
    if pts[0]==pts[-1]: pts=pts[:-1]
    area_p = p.get("area_m2",0); sport = (p.get("osm_tags",{}) or {}).get("sport","")
    if area_p > 8000:
        poly(pts, fill="#c4d5b4", outline="#b16b56", width=10)
        # draw oval track suggestion inside
        cx,cy = p.get("centroid_local_m",[sum(q[0] for q in pts)/len(pts),sum(q[1] for q in pts)/len(pts)])
        d.ellipse((P((cx-48,cy+60))[0],P((cx-48,cy+60))[1],P((cx+48,cy-60))[0],P((cx+48,cy-60))[1]), outline="#eadfce", width=4)
    elif sport == "basketball" and area_p > 1500:
        poly(pts, fill="#9fb8bf", outline="#e4ddd0", width=3)
    elif sport == "basketball":
        poly(pts, fill="#b7c8d1", outline="#f0e8da", width=3)
    elif sport == "volleyball":
        poly(pts, fill="#cfbfd1", outline="#ece2d7", width=3)
    else:
        poly(pts, fill="#b6caa8", outline="#6d826c", width=3)
# labels for sports areas
def label_at(pos, txt, color="#4e6055", size=17, bold=True):
    x,y=P(pos); f=F(size,bold); bb=d.textbbox((x,y),txt,font=f,anchor="mm"); d.rectangle((bb[0]-4,bb[1]-2,bb[2]+4,bb[3]+2), fill=(244,242,233)); d.text((x,y),txt,font=f,fill=color,anchor="mm")
label_at((127,220), "北校区田径场/球场组", "#7a473c", 17)
label_at((-193,-142), "南校区室外球场", "#486674", 16)
label_at((244,-121), "东南球场", "#486674", 15)

# buildings
catcol = {"图书馆":"#e2bd5c","教学楼":"#d5b68c","礼堂":"#d6a27f","行政楼":"#a9bfcc","实验楼":"#a9bec0","科研辅助":"#b3c1cb",
          "学生宿舍":"#dbb29a","生活服务":"#d9c9a4","食堂":"#d6a86b","教学辅助":"#cfc3a9","体育建筑":"#a9c3b3","体育设施":"#c3d3c4",
          "门卫":"#c7b9a7","附属":"#c6cac6"}
key_ids = {"HZ-S-20","HZ-S-10","HZ-S-13","HZ-S-14","HZ-N-05","HZ-N-04"}
def short_label(b):
    bid=b["id"]; nm=N[bid]["short_name"]
    if bid in ("HZ-S-20",): return "S-20 图信中心"
    if bid=="HZ-S-10": return "S-10 礼堂"
    if bid=="HZ-S-13": return "S-13 树人之家"
    if bid=="HZ-S-14": return "S-14 行政中心1*"
    if bid in ("HZ-S-25","HZ-S-26","HZ-S-27","HZ-S-28","HZ-S-31","HZ-S-32"): return bid.replace("HZ-","")+" "+nm.replace("教学主楼 ","")
    if bid=="HZ-N-05": return "N-05 体育馆"
    if bid=="HZ-N-04": return "N-04 看台"
    if bid=="HZ-S-33": return "S-33 南门"
    if bid=="HZ-N-15": return "N-15 北校门"
    return bid.replace("HZ-","")
for b in sorted(B, key=lambda b: (b["id"]=="HZ-S-20", b["area_m2"])):
    pts = b.get("local_polygon") or b.get("footprint_local_m")
    if pts[0]==pts[-1]: pts=pts[:-1]
    col = catcol.get(N[b["id"]]["category"], "#c9ccc5")
    key = b["id"] in key_ids or b["id"] in ("HZ-S-25","HZ-S-26","HZ-S-27","HZ-S-28","HZ-S-31","HZ-S-32","HZ-S-33","HZ-N-15")
    poly(pts, fill=col, outline=("#9b5b45" if b["id"]=="HZ-S-20" else "#3d4b4e"), width=(5 if b["id"]=="HZ-S-20" else (3 if key else 2)))
    cx,cy = b.get("local_centroid") or b.get("centroid_local_m")
    x,y = P((cx,cy)); lab=short_label(b); font=F(19 if b["id"] in ("HZ-S-20","HZ-N-05") else (16 if len(lab)>5 else 15), True)
    tw=d.textlength(lab,font=font); 
    # small white plate behind text for legibility
    d.rounded_rectangle((x-tw/2-4,y-10,x+tw/2+4,y+10), radius=3, fill=(250,248,241))
    d.text((x-tw/2,y-10), lab, font=font, fill=("#754331" if b["id"] in key_ids or b["id"]=="HZ-S-20" else "#253234"))

# north arrow + scale bar
nx,ny=1932,235
d.ellipse((nx-50,ny-50,nx+50,ny+50), fill="#fbfaf5", outline="#8e9b98", width=2)
d.polygon([(nx,ny-36),(nx-13,ny+11),(nx,ny+3),(nx+13,ny+11)], fill="#9f604d")
d.text((nx-8,ny-4), "N", font=F(21, True), fill="#2f4044")
sx,sy=90,2350
d.line((sx,sy,sx+120*sc,sy), fill="#36484a", width=5)
for k in (0,30,60,90,120):
    d.line((sx+k*sc,sy-8,sx+k*sc,sy+9), fill="#36484a", width=3)
d.text((sx,sy-33), "0        30        60        90        120 m", font=F(18), fill="#465255")

# right legend
rx=2044
d.rounded_rectangle((rx,152,2566,2410), radius=18, fill="#fbfaf5", outline="#d8d0c1", width=2)
d.text((rx+30,178), "图例与读图", font=F(32, True), fill="#243538"); yy=234
counts=Counter(N[b["id"]]["category"] for b in B)
order=["图书馆","教学楼","礼堂","行政楼","实验楼","科研辅助","学生宿舍","食堂","生活服务","教学辅助","体育建筑","体育设施","门卫","附属"]
for cat in order:
    n=counts.get(cat,0)
    if not n: continue
    d.rounded_rectangle((rx+32,yy,rx+72,yy+28), radius=4, fill=catcol.get(cat,"#ccc"), outline="#5c696b", width=1)
    d.text((rx+88,yy-2), f"{cat} × {n}", font=F(21), fill="#364447"); yy+=39
yy+=10; d.line((rx+30,yy,rx+490,yy), fill="#d8d0c1", width=2); yy+=18
d.text((rx+30,yy), "重点对象", font=F(24, True), fill="#8a4e3d"); yy+=40
keynotes=[
("HZ-S-20","图信中心（图书馆）","官方称11层，重点近景；塔楼/立面为示意"),
("HZ-S-25…S-32","教学主楼 A1–A4 / B1–B2","官方位置图拓扑推定；6层为示意"),
("HZ-S-10 / S-13","树人礼堂 / 树人之家食堂","公开地图+形态推定为S-10/S-13"),
("HZ-N-05 / N-04","体育馆 / 田径场西看台","公开生活地图与卫星形态互证"),
("HZ-N-01/02/03","致勤北楼（综合主楼）组团*","官方2019消息称21层；与OSM北端三轮廓推定对应"),
("HZ-S-14","查济民大厦（行政中心1）*","公开位置图线索，单栋对应推定"),
("HZ-S-33 / N-15","南校区南门 / 北校区南门门卫","按位置图与OSM边界推定"),
]
for code, name, note in keynotes:
    d.text((rx+32,yy), code, font=F(19, True), fill="#925544"); yy+=25
    d.text((rx+32,yy), name, font=F(21, True), fill="#2d3b3e"); yy+=27
    d.text((rx+32,yy), note, font=F(17), fill="#778285"); yy+=34
d.line((rx+30,yy,rx+490,yy), fill="#d8d0c1", width=2); yy+=18
d.text((rx+30,yy), "统计与边界", font=F(23, True), fill="#304245"); yy+=37
lines = [
 "• 建模单体：48 个（北校区15 + 南校区33）",
 "• 轮廓合计：49,508 ㎡；OSM边界24.05 ha",
 "• 公开资料称校区约432亩；OSM南/北边界",
 "  量算约360.8亩，差约−16.5%，保留原边界",
 "  不人为放大，差额可能来自未纳入OSM的",
 "  校园用地/道路/水域等，待校方红线核实。",
 "• 建筑轮廓与卫星影像逐栋叠合核对（2026-12-24）。",
 "• 楼层/高度/立面：除个别官方文字外为估测或",
 "  示意；屋顶、入口、色彩不作为实测依据。",
 "• 名称证据：B可印证/推定、C线索、D中性；",
 "  带 * 为推定对应，勿作正式资产台账。",
 "• 坐标：局部米制，+X东 +Y北 +Z上；原点",
 "  取两校区总bbox中心（120.15196745,30.320969）。",
 "• 地形：未获实测DEM，统一基准z=0；",
 "  真实高差、挡墙/坡道待补。",
 "",
 "详表见《建筑名称编号对照表.xlsx》；",
 "来源与缺口见《01_官方资料与范围核验》等报告。",
]
for ln in lines:
    d.text((rx+32,yy), ln, font=F(18), fill="#536064"); yy+=30
# footer
d.text((62, 2432), "底图/边界 © OpenStreetMap contributors (ODbL 1.0)｜模型与索引：2026-12｜浙江树人学院杭州拱宸桥校区（杭州市拱墅区树人街8号）｜资料复原示意，非测绘成果", font=F(18), fill="#7a8686")
out=R/"views/12_总平面建筑索引.png"; out.parent.mkdir(exist_ok=True); img.save(out, optimize=True); print("saved",out,img.size)
