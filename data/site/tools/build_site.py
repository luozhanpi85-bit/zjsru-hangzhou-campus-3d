# -*- coding: utf-8 -*-
"""
Agent D · 杭州拱宸桥校区场地基线生成器
输入（只读）: D:\创造\hangzhou_campus\osm_*.json
输出:         D:\创造\hangzhou_campus\data\site\site_features.json
说明: 所有宽度为名义估算；所有树点为程序化候选（非实测）；坐标原点取南北校区
      两个 OSM amenity=university 闭合多边形合并包围盒中心，不使用任何杨汛桥数据。
"""
import json, os, math, datetime, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"D:\创造\hangzhou_campus"
OUTDIR = os.path.join(ROOT, "data", "site")
os.makedirs(OUTDIR, exist_ok=True)
LON0, LAT0 = 120.15196745, 30.3209689
COSLAT = math.cos(math.radians(LAT0))
ACCESS_DATE = "2026-12-24"

def loc(g):
    return ((g["lon"] - LON0) * 111320.0 * COSLAT, (g["lat"] - LAT0) * 110540.0)
def loc_lonlat(lon, lat):
    return ((lon - LON0) * 111320.0 * COSLAT, (lat - LAT0) * 110540.0)
def inv(x, y):
    return (LON0 + x / (111320.0 * COSLAT), LAT0 + y / 110540.0)
def load(fn):
    with open(os.path.join(ROOT, fn), encoding="utf-8") as f:
        return json.load(f)["elements"]
def r(x, n=2):
    return round(float(x), n)
def wgs(pts):
    out = []
    for p in pts:
        if isinstance(p, dict):
            out.append([round(float(p["lon"]), 7), round(float(p["lat"]), 7)])
        else:
            out.append([round(float(p[0]), 7), round(float(p[1]), 7)])
    return out
def locs(pts, n=2):
    return [[round(float(p[0]), n), round(float(p[1]), n)] for p in pts]

def pip(pt, poly):
    x, y = pt; inside = False; n = len(poly); j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside

def shoelace(poly):
    s = 0.0
    for i in range(len(poly) - 1):
        s += poly[i][0] * poly[i + 1][1] - poly[i + 1][0] * poly[i][1]
    return abs(s) / 2.0

def poly_centroid(poly):
    # ring may be closed; use vertex mean for reporting only
    pts = poly[:-1] if poly[0] == poly[-1] else poly
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

def polyline_length(pts):
    s = 0.0
    for a, b in zip(pts, pts[1:]):
        s += math.hypot(b[0] - a[0], b[1] - a[1])
    return s

def frac_inside(pts, poly, step=0.5):
    tot = 0; ins = 0
    for a, b in zip(pts, pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1]); n = max(1, int(d / step))
        for i in range(n):
            t = (i + 0.5) / n; tot += 1
            if pip((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), poly): ins += 1
    return (ins / tot) if tot else 0.0

def dist_point_segment(p, a, b):
    px, py = p; ax, ay = a; bx, by = b
    dx = bx - ax; dy = by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

def dist_poly_edges(p, poly):
    return min(dist_point_segment(p, poly[i], poly[i + 1]) for i in range(len(poly) - 1))

def point_in_ring(p, ring):
    return pip(p, ring)

roads_el = load("osm_roads.json")
land_el = load("osm_landscape.json")
amen_el = load("osm_amenities.json")
cways_el = load("osm_campus_ways.json")
bld_el = load("osm_buildings.json")
cm = {e["id"]: e for e in cways_el}

SOUTH_RING = [loc(g) for g in cm[331503475]["geometry"]]
NORTH_RING = [loc(g) for g in cm[331503477]["geometry"]]
POLYS = {"南校区": SOUTH_RING, "北校区": NORTH_RING}

def campus_of_point(pt):
    if pip(pt, SOUTH_RING): return "南校区"
    if pip(pt, NORTH_RING): return "北校区"
    return None

# ----------------------------------------------------------------------------
# 0. 来源表（本地证据编号 D-Sxx；访问日期统一 2026-12-24）
# ----------------------------------------------------------------------------
sources = [
 {"sid":"D-S01","title":"OpenStreetMap Overpass 导出：osm_roads / osm_landscape / osm_amenities / osm_campus_ways / osm_buildings / osm_named","publisher":"OpenStreetMap contributors (ODbL)","date":"snapshot 2026-12-24T13:22–13:24Z","url":"https://www.openstreetmap.org/","type":"map","supports":["道路中心线、highway 标签","南/北校区 amenity=university 闭合多边形","leisure=pitch 球场、waterway/natural=water、natural=wood、amenity parking、bicycle_rental"],"cannot_prove":"不证明道路宽度、校门开闭、建筑名称、POI 归属；OSM 为众包数据，存在缺标/误标","notes":"原始文件位于 hangzhou_campus/osm_*.json；仅用 OSM 几何做空间判断。"},
 {"sid":"D-S02","title":"浙江树人学院2027年公共管理硕士（MPA双证）线下招生政策咨询会","publisher":"浙江树人学院MPA教育中心","date":"2026-10-13","url":"https://mpa.zjsru.edu.cn/info/1081/2571.htm","type":"official","supports":["南校区综合楼412室","自驾：拱宸桥校区（南校区南门）入场","打车：拱宸桥校区（南校区北门）入场"],"cannot_prove":"校门精确坐标/宽度","notes":"正文已抓取；原文交通方式称“打车…南校区北门入场”。"},
 {"sid":"D-S03","title":"浙江树人学院8号楼位置图（官方3D示意图）","publisher":"浙江树人学院继续教育学院","date":"2025-12-23","url":"https://cjxy.zjsru.edu.cn/info/1043/10593.htm","type":"official","supports":["建议从树人街8号南校区南门进入","图中标注南校区西门、北校区南门、南校区南门","贺田图书馆、树人礼堂、教学主楼A1–A4/B1–B2、18号楼、树人之家、体育馆、田径场、多片球场的相对位置"],"cannot_prove":"非比例尺、非测绘；不能量取坐标；校门开闭状态/是否对公众开放未说明","notes":"图件：research/official/images/official_cjxy_8号楼位置图_20251223.png；仅作地标语义与相对位置校验。"},
 {"sid":"D-S04","title":"活动预告｜狂欢倒计时！校首届青春市集暨第六届草地音乐节即将火力全开！","publisher":"浙江树人学院崇德书院","date":"2025-05-22","url":"https://cdsy.zjsru.edu.cn/info/1081/2841.htm","type":"official","supports":["拱宸桥校区北校区田径场（草地音乐节/青春市集举办地）"],"cannot_prove":"跑道尺寸、材质；OSM 中对应具体 polygon","notes":"正文已抓取并核对。"},
 {"sid":"D-S05","title":"卫生所","publisher":"浙江树人学院后勤保障处","date":"2021-10-11","url":"http://sdhq.zjsru.edu.cn/info/1061/2668.htm","type":"official","supports":["拱宸桥校区卫生所地址：杭州市拱墅区树人街8号浙江树人大学18号楼1-2楼"],"cannot_prove":"18号楼在 OSM 中的具体轮廓","notes":"后勤保障处官网栏目正文（页面框架另载）；电话 0571-88297120/88297192。"},
 {"sid":"D-S06","title":"关于暑假期间两校区餐厅营业的温馨提示","publisher":"浙江树人学院后勤保障处 饮食服务中心","date":"2026-07-15","url":"http://sdhq.zjsru.edu.cn/info/1044/27708.htm","type":"official","supports":["拱宸桥校区在册餐厅：花园餐厅（树人之家三楼餐厅）、树人之家二楼餐厅、致勤餐厅（一楼）、致勤餐厅（二楼）、知禾餐厅"],"cannot_prove":"各餐厅坐标、面积","notes":"正文已抓取；仅取拱宸桥校区部分，未采用杨汛桥餐厅信息。"},
 {"sid":"D-S07","title":"前浪 + 后浪 = 拱宸桥校区","publisher":"浙江树人学院（官方微信公众号推文，归档文本）","date":"2020-08-12","url":"research/official/_work_wx_qianlang.txt（本地归档文本）","type":"official","supports":["图信中心：拱宸桥校区标志性建筑、十一层","树人广场：图信中心门前那块广场，白天通往教学楼的必经路、夜间滑板活动","教学主楼 A1/A2/A3/A4/B1/B2、树人礼堂","田径场为北校区风景；北校区26号楼为树兰国际医学院","宿舍：致勤北（综合楼）、致勤东、致勤西、南校区22/23号楼、清乐园、致和园","餐饮：树人之家、食源食堂、北校区共享空间（瑞幸咖啡）","交叉科学研究院（原9号楼改造）"],"cannot_prove":"广场边界/面积；各楼坐标","notes":"归档文本由 Agent A 抓取；仅引用拱宸桥校区段落，未采用文中新校区/杨汛桥内容。"},
 {"sid":"D-S08","title":"两校区生活地图（拱宸桥校区2023卡通生活地图）","publisher":"浙江树人学院后勤保障处","date":"2023-09-15","url":"http://sdhq.zjsru.edu.cn/fwdt/xydt.htm（页面）／research/official/official_life_map_1.jpg（归档图）","type":"official","supports":["地标语义线索：南校区树人之家食堂/18号楼·卫生所/树人礼堂/贺田图书馆/树人广场/查济民大厦/树人人文印社/树人园/教学主楼A1–A4、B1–B2/教师中心/商贸街/致和园·致和园小栈","北校区综合主楼/致勤餐厅/知禾餐厅/致勤园/食源小栈/体育馆/操场/球场/交叉科学研究院/共享空间/北校区中邮驿站/学院大楼/雕塑馆/美术馆/26号楼/结构实验室","生活服务图例：新能源汽车充电桩/电动车充电桩/爱心雨伞/AED 多点位；清乐园·清乐园餐厅·菜鸟驿站（生活区侧）"],"cannot_prove":"非比例尺、卡通示意；位置/朝向/距离不可当测绘；图标数量为示意而非资产台账","notes":"仅作地标语义与设施线索；不与 OSM 做像素配准。"},
 {"sid":"D-S09","title":"【监督监控部】抓服务、比技能，和你分享那些精彩瞬间","publisher":"浙江树人学院后勤保障处","date":"2022-12-23","url":"http://sdhq.zjsru.edu.cn/info/1068/4598.htm","type":"official","supports":["拱宸桥校区十足便利店为校内超市网点服务星级评定对象"],"cannot_prove":"十足便利店具体门牌/坐标","notes":"搜索抓取摘要；同文杨汛桥超市未采用。"},
 {"sid":"D-S10","title":"浙江树人学院2025年新生入学指南（浙江树人学院招生办公室发布，高考直通车转载）","publisher":"浙江树人学院招生办公室／高考直通车","date":"2025-07-28","url":"https://app.gaokaozhitongche.com/newsguide/h/DgjLdk8N","type":"official_repost","supports":["杭州拱宸桥校区就读学院","善贤站B2出口步行至舟山东路约3分钟为浙江树人学院南北校区门口","杭州拱宸桥校区教学楼：A1–A4、B1–B2","拱宸桥校区餐厅：树人之家三楼花园餐厅、北校区致勤餐厅、树人之家二楼餐厅、北校区食源TOGO速取窗（食源小栈）、知禾餐厅、北小区共享空间、致和园小栈","拱宸桥校区内：瑞幸咖啡、7-11、库迪咖啡、十足便利店"],"cannot_prove":"各店铺具体坐标；“北小区共享空间”疑为“北校区”笔误","notes":"正文已抓取并核对；仅取杭州校区内容；文内图片未解析。"},
 {"sid":"D-S11","title":"香！真香！这份树人冬日干饭指南请收好","publisher":"浙江树人学院（搜狐号转载）","date":"2026-11-21","url":"https://www.sohu.com/a/1104626379_121123863","type":"official_media","supports":["南校区·A4教学楼创咖","南校区·树人之家二楼","北校区食堂一楼·致勤餐厅","北校区食堂二楼·江南味稻","北校区体育馆后方·食源小栈"],"cannot_prove":"精确坐标；各窗口当前营业状态","notes":"正文已抓取；仅取拱宸桥校区部分，杨汛桥校区餐厅全部剔除。"},
 {"sid":"D-S12","title":"新生入学指南｜乐学成长篇（书院住宿街区信息）","publisher":"浙江树人学院官方微信公众号","date":"2025-09-02","url":"http://mp.weixin.qq.com/s?__biz=MzIzNDY4OTk5OQ==&mid=2247522073&idx=1&sn=1c33ccf22d1d01482fee31d3af5367ab","type":"official","supports":["崇德书院位于杭州校区，覆盖致勤东楼、致勤西楼、致勤北主楼和辅楼","重智书院覆盖拱宸桥校区清乐园与西区宿舍"],"cannot_prove":"楼栋坐标","notes":"搜索结果摘要；原文需微信环境验证。"},
 {"sid":"D-S13","title":"迎新季·伙伴在重智｜我的“书院家”社区生活全指南！","publisher":"浙江树人学院重智书院官方微信公众号","date":"2025-09-04","url":"http://mp.weixin.qq.com/s?__biz=Mzk3NTE4MTQ1Mw==&mid=2247494141&idx=1&sn=265d72f23759aebae8340af435744a0b","type":"official","supports":["清乐园由4栋楼组成（1–4号楼）","清乐园→5号线拱宸桥东站步行5分钟；南校区→5号线善贤站步行10分钟"],"cannot_prove":"清乐园具体边界、距地铁站距离为约数","notes":"搜索摘要；仅取拱宸桥校区生活区信息。"},
 {"sid":"D-S14","title":"2026级新生“一站式”入学全攻略","publisher":"浙江树人学院官方微信公众号","date":"2026-09-10","url":"http://mp.weixin.qq.com/s?__biz=MzIzNDY4OTk5OQ==&mid=2247531433&idx=1&sn=e29b4ad1ab092b66c1292d8bab7c9212","type":"official","supports":["杭州校区报到点：北校区致勤东楼、致勤西楼、致勤北1楼、致勤北2楼（崇德书院）；树人街致和园（重智书院）","大巴下客点含湖州街北校区北门（崇德书院新生）"],"cannot_prove":"门址坐标","notes":"搜索摘要；同文杨汛桥校区部分未采用。"},
 {"sid":"D-S15","title":"2025开学攻略｜新生报到校内交通攻略","publisher":"浙江树人学院安全保卫处（官方微信公众号）","date":"2025-09-11","url":"http://mp.weixin.qq.com/s?__biz=MzU4MTg5NjIzNg==&mid=2247491106&idx=1&sn=8735bebd25fbcfb879826e6885743ae6","type":"official","supports":["湖州街北门（北校区北侧报到下客点）","舟山东路、树人街道路较窄易拥堵、全路段禁停","校内停车位有限；周边停车场：灯具市场地下（靠近舟山东路南北门）、纳德酒店（靠近湖州街北门）、浙大城市学院附属小学（靠近清乐园南门）、宸创大厦（靠近清乐园南门）"],"cannot_prove":"停车场车位数量、校门坐标","notes":"搜索结果摘要；仅作交通与校外停车语境。"},
 {"sid":"D-S16","title":"邀请函｜4月9日生物与环境工程学院2025年春招会等你来~","publisher":"浙江树人学院生物与环境工程学院官方微信公众号","date":"2025-03-29","url":"http://mp.weixin.qq.com/s?__biz=MzUzMzA2NDg5Mg==&mid=2247504298&idx=1&sn=a5d8f3b3b3dd1938bc7c1332638361b2","type":"official","supports":["地点：杭州市拱墅区舟山东路36号 浙江树人学院北校区","自驾至舟山东路36号浙江树人学院北校区南门进校","地铁5号线或3号线到善贤站"],"cannot_prove":"门址精确坐标","notes":"搜索结果摘要。"},
 {"sid":"D-S17","title":"浙江树人学院公开招聘人员（2021年第三批）资格复审、面试以及考察有关安排的通知","publisher":"浙江树人学院（旧版官网）","date":"2021-10-15","url":"https://old.zjsru.edu.cn/info/1191/9495.htm","type":"official","supports":["杭州拱宸桥校区行政中心206室（杭州市拱墅区舟山东路19号，南校区北门）","交通指引：南校区北门（舟山东路19号）；地铁5号线善贤站D1出口"],"cannot_prove":"该门现是否仍为常用入口；坐标","notes":"搜索结果摘要；历史通知，仅证明北门存在及门牌历史地址。"},
 {"sid":"D-S18","title":"必看！2024新生报到指南","publisher":"浙江树人学院官方微信公众号","date":"2024-09-05","url":"http://mp.weixin.qq.com/s?__biz=MzAwMzQwMzUwNg==&mid=2651537374&idx=1&sn=56fbe0fe9c5d3365eb53ddf6ce5510bd","type":"official","supports":["杭州校区报到地点含浙江树人学院北校区中邮驿站","大巴可直达清乐园、湖州街北门（靠近致勤楼北楼）","纳德的酒店停车场、浙大城市学院南校区南门停车场等在周边"],"cannot_prove":"坐标；中邮驿站具体门牌","notes":"搜索结果摘要；仅取杭州校区部分。"},
 {"sid":"D-S19","title":"杨汛桥到拱宸桥，你想和谁一“被”子（校宿历史沿革）","publisher":"浙江树人学院官方微信公众号","date":"2018-06-02","url":"http://mp.weixin.qq.com/s?__biz=MzAwMzQwMzUwNg==&mid=2651416531&idx=1&sn=2271750ad4fa1cc10c6bad5b8d1dab4a","type":"official","supports":["历史生活区称谓：树人街上的致和园；舟山东路那头的清乐园；北校区里的致勤楼、致信楼与10、12号楼；南校区里的22号楼和23号楼"],"cannot_prove":"现状名称/床位分配（历史文章）","notes":"仅作历史沿革线索，不将旧称当作现行楼名。"},
 {"sid":"D-S20","title":"拱宸桥校区贺田图书馆（校园风光官方图集页）","publisher":"浙江树人学院","date":"2022-09-02","url":"research/official/_work_7133.txt（官方校园风光页归档文本，标题：拱宸桥校区贺田图书馆）","type":"official","supports":["贺田图书馆为拱宸桥校区官方命名的图书馆；与公众号所称图信中心/卡通图“图书馆”为同一地标（依据同一校区中心位置与图信中心别称）"],"cannot_prove":"建筑轮廓、入口数量","notes":"页面标题已核实；官方公众号另称图信中心。"},
 {"sid":"D-S21","title":"寒假两校区停电、停水通知","publisher":"浙江树人学院后勤保障处","date":"2023-01-10","url":"research/official/raw_10583.html 邻近通知归档；标题可检索","type":"official","supports":["拱宸桥校区楼宇名录出现：B1/B2/A1–A4、南大门传达室、图书馆、图信楼报告厅、行政楼、树人之家、南校区北门、体育馆、田径场、美术馆、雕塑馆等"],"cannot_prove":"空间坐标、建筑现状","notes":"历史停电范围清单，作为校门与设施名称旁证。"},
]

# ----------------------------------------------------------------------------
# 1. 边界
# ----------------------------------------------------------------------------
boundaries = {}
for key, eid, ring, cn in [("south", 331503475, SOUTH_RING, "南校区"), ("north", 331503477, NORTH_RING, "北校区")]:
    el = cm[eid]
    xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
    c = poly_centroid(ring)
    boundaries[key] = {
        "id": "BND-" + ("S" if key == "south" else "N"),
        "name_zh": cn, "osm_name": el["tags"]["name"],
        "osm_way_id": eid, "source_id": "D-S01",
        "osm_url": f"https://www.openstreetmap.org/way/{eid}",
        "tags": el["tags"],
        "closed": True, "vertex_count": len(ring),
        "area_m2": r(shoelace(ring), 1),
        "perimeter_m": r(polyline_length(ring), 1),
        "vertex_mean_local_m": [r(c[0], 1), r(c[1], 1)],
        "bbox_local_m": [r(min(xs), 1), r(min(ys), 1), r(max(xs), 1), r(max(ys), 1)],
        "ring_wgs84": wgs(el["geometry"]),
        "ring_local_m": locs(ring, 1),
        "evidence": {"boundary": "C（OSM 众包大学地块多边形；非红线测绘）"},
        "notes": "仅表示 OSM amenity=university 范围，不是实测围墙/红线；清乐园、致和园等生活区不在此两个多边形内。"
    }

# ----------------------------------------------------------------------------
# 2. 道路
# ----------------------------------------------------------------------------
def classify_road(hw, inside):
    if inside:
        if hw == "service": return "service", "campus_service"
        if hw == "footway": return "footway", "campus_footway"
        if hw == "residential": return "vehicular", "campus_vehicular"
        if hw == "path": return "footway", "campus_footway"
        return "vehicular", "campus_vehicular_other"
    if hw in ("primary", "secondary", "tertiary", "unclassified", "residential"):
        return "vehicular", "city_" + hw
    if hw == "service": return "service", "city_service"
    if hw == "footway": return "footway", "city_footway"
    if hw in ("cycleway", "path"): return "cycleway", "city_cycleway"
    return "vehicular", "city_other"

def nominal_width(hw, inside, cls, name):
    if inside:
        return {"campus_service": 4.0, "campus_footway": 1.8, "campus_vehicular": 6.0}.get(cls, 4.0)
    if cls == "city_primary": return 40.0
    if cls == "city_secondary": return 32.0
    if cls == "city_tertiary": return 24.0
    if cls == "city_unclassified": return 16.0 if name == "舟山东路" else 12.0
    if cls == "city_residential": return 12.0 if name == "树人街" else 9.0
    if cls == "city_service": return 5.0
    if cls == "city_footway": return 2.0
    if cls == "city_cycleway": return 3.0
    return 10.0

WIDTH_BASIS = {
    "campus_service": "校内服务/后勤/消防支路名义 4.0 m（估算）",
    "campus_footway": "校内步道名义 1.8 m（估算）",
    "campus_vehicular": "校内车行道（OSM residential）名义 6.0 m（估算）",
    "city_primary": "城市主干路名义路幅 40 m（含人行道/绿带，估算）",
    "city_secondary": "城市次干路名义路幅 32 m（含车行道、机非/人行带，估算）",
    "city_tertiary": "城市三级/支干路名义路幅 24 m（估算）",
    "city_unclassified": "城市一般道路名义 12–16 m（估算；舟山东路按较窄商业街取16 m）",
    "city_residential": "城市生活性街巷名义 8–12 m（估算；树人街按12 m，其余9 m）",
    "city_service": "校外服务道名义 5.0 m（估算）",
    "city_footway": "校外步道人行道名义 2.0 m（估算；OSM个别标 sidewalk）",
    "city_cycleway": "自行车道名义 3.0 m（估算）"
}

roads_out = []
for e in roads_el:
    t = e.get("tags", {}); hw = t.get("highway"); geom = e.get("geometry", [])
    pts = [loc(g) for g in geom]
    fs = frac_inside(pts, SOUTH_RING); fn = frac_inside(pts, NORTH_RING)
    inside = max(fs, fn) >= 0.5
    campus = ("南校区" if fs >= fn else "北校区") if inside else None
    kind, cls = classify_road(hw, inside)
    w = nominal_width(hw, inside, cls, t.get("name"))
    L = polyline_length(pts)
    crossing = ((0.001 < fs < 0.999) or (0.001 < fn < 0.999))
    roads_out.append({
        "id": f"RD-{e['id']}", "source_id": "D-S01", "osm_way_id": e["id"],
        "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
        "highway": hw, "name": t.get("name"), "name_en": t.get("name:en"),
        "kind": kind, "road_class": cls,
        "inside_campus": bool(inside),
        "campus": campus,
        "inside_fraction": r(max(fs, fn), 3),
        "boundary_crossing": bool(crossing),
        "width_m": w, "width_basis": WIDTH_BASIS.get(cls, "名义估算"),
        "length_m": r(L, 1), "inside_length_m": r(fs * L + fn * L, 1),
        "lanes": t.get("lanes"), "oneway": t.get("oneway"), "bridge": t.get("bridge"),
        "tunnel": t.get("tunnel"), "layer": t.get("layer"), "cycleway": t.get("cycleway"),
        "lit": t.get("lit"), "surface": t.get("surface"), "service_tag": t.get("service"),
        "osm_tags": t,
        "centerline": [[r(g["lon"], 7), r(g["lat"], 7)] for g in geom],
        "centerline_local_m": locs(pts, 2),
        "evidence": {"geometry": "C（OSM 众包中心线，非测绘）", "width": "D（名义估算，无实测）", "inside": "D（按 OSM 校园多边形点内判定，边界道路存在众包误差）"}
    })

# 道路统计
def agg_stat(items, key):
    d = {}
    for x in items:
        k = x[key]
        d.setdefault(k, {"count": 0, "length_m": 0.0, "inside_length_m": 0.0})
        d[k]["count"] += 1; d[k]["length_m"] += x["length_m"]; d[k]["inside_length_m"] += x["inside_length_m"]
    for k in d:
        d[k]["length_m"] = r(d[k]["length_m"], 1); d[k]["inside_length_m"] = r(d[k]["inside_length_m"], 1)
    return d

road_stats = {
    "osm_ways_total": len(roads_out),
    "inside_campus_count": sum(1 for x in roads_out if x["inside_campus"]),
    "outside_campus_count": sum(1 for x in roads_out if not x["inside_campus"]),
    "inside_by_kind": agg_stat([x for x in roads_out if x["inside_campus"]], "kind"),
    "inside_by_road_class": agg_stat([x for x in roads_out if x["inside_campus"]], "road_class"),
    "inside_by_campus": agg_stat([x for x in roads_out if x["inside_campus"]], "campus"),
    "inside_by_highway": agg_stat([x for x in roads_out if x["inside_campus"]], "highway"),
    "outside_by_highway": agg_stat([x for x in roads_out if not x["inside_campus"]], "highway"),
    "boundary_crossing_ways": [x["id"] for x in roads_out if x["boundary_crossing"]],
    "named_city_roads": sorted({x["name"] for x in roads_out if (not x["inside_campus"]) and x["name"]}),
    "note": "长度由 WGS84 按本地切平面换算；inside_length 为按 0.5 m 采样比例折算的校内段长度。宽度全部为名义估算，不能作为施工/测绘依据。"
}
# 命名城市道路里程汇总
named_city = {}
for x in roads_out:
    if x["name"] and not x["inside_campus"]:
        d = named_city.setdefault(x["name"], {"highway": sorted(set(x["highway"])) if False else x["highway"], "way_count": 0, "length_m": 0.0, "width_m_nominal": x["width_m"], "widths_nominal": []})
        d["way_count"] += 1; d["length_m"] += x["length_m"]
        if x["width_m"] not in d["widths_nominal"]: d["widths_nominal"].append(x["width_m"])
for k, v in named_city.items():
    v["length_m"] = r(v["length_m"], 1); v["width_m_nominal"] = v["widths_nominal"][0] if len(v["widths_nominal"]) == 1 else v["widths_nominal"]
road_stats["named_city_roads_detail"] = named_city

# 自行车道/租赁
cycleway_roads = [x for x in roads_out if x.get("cycleway")]
bike_rental = []
for e in amen_el:
    if e.get("tags", {}).get("amenity") == "bicycle_rental":
        x, y = loc(e)
        bike_rental.append({"osm_node_id": e["id"], "name": e["tags"].get("name"), "lon": r(e["lon"], 7), "lat": r(e["lat"], 7),
                            "local_m": [r(x, 1), r(y, 1)], "inside_osm_campus_polygon": campus_of_point((x, y)) is not None,
                            "source_id": "D-S01"})
bicycle_info = {
    "dedicated_cycleway_highways_inside": [x["id"] for x in roads_out if x["inside_campus"] and x["highway"] == "cycleway"],
    "on_road_cycle_lanes": [{"id": x["id"], "osm_way_id": x["osm_way_id"], "name": x["name"], "highway": x["highway"], "cycleway_tag": x["cycleway"], "inside_campus": x["inside_campus"], "width_m_total_nominal": x["width_m"]} for x in cycleway_roads],
    "bicycle_rental_nodes": bike_rental,
    "note": "校内 OSM 无独立 highway=cycleway 或 cycleway=lane 标签的线性自行车道；校园内非机动车按通用混行示意。湖州街为城市次干路，OSM 标 cycleway=lane（机非同断面车道，不是独立车道几何）。"
}

# ----------------------------------------------------------------------------
# 3. 地形、台阶、围墙、停车、水体
# ----------------------------------------------------------------------------
terrain = {
    "ground_z_m": 0.0,
    "ground_z_basis": "无可靠 DEM/公开标高；南北校区均按统一水平基准 z=0 建模。",
    "relief": "平原，不建坡地/梯田/地下室；不虚构高差。",
    "dem_used": None,
    "surveyed_elevation": None,
    "model_z_statement": "z=0 为局部基准面，不是黄海高程；所有地面、道路、广场、运动场均落于 z=0（运动场局部可加 0.1–0.3 m 铺装示意但须注明示意）。",
    "schematic_only": ["校门门柱/门卫室高度", "建筑入口台阶与无障碍坡道", "路缘石高度 0.12–0.15 m 示意", "树池/花池 0.15–0.45 m 示意"],
    "steps_evidence": "OSM osm_roads.json 中无 highway=steps；官方资料未见具体台阶；steps=[]。如需在重点建筑入口加 2–3 级台阶仅作通用示意，不声称真实。",
    "notes": "校门/台阶/路缘为设计示意，不是实测构造。"
}
steps = []
walls_fences = {
    "mapped_barriers": [], "osm_barrier_tag_count": 0,
    "boundary_interpretation": "以 OSM 两个 amenity=university 闭合多边形作为建模软边界；不是实测围墙/围栏。",
    "model_guidance": "可在边界内侧 0.0–0.3 m 做低矮通透栏杆/绿篱的通用示意，并在 EN-01～EN-05 门址留缺口；无证据不得称其为现状围墙，不建带电围栏或岗亭事实描述。",
    "gate_guardhouses": "官方卡通图以图标画出南校区南门、北校区南门/北门等门卫室；仅校门门卫室可作通用简化体块示意。"
}
parking = {
    "inside_campus_mapped": [],
    "outside_context_mapped": [],
    "official_statements": [
        {"text": "报到期间家长车辆允许进校；校内停车位有限，停满后禁止车辆进入。", "sources": ["D-S15", "D-S18"]},
        {"text": "舟山东路、树人街道路较窄易拥堵、全路段禁停。", "sources": ["D-S15", "D-S18"]},
        {"text": "周边停车场（校外，仅语境）：灯具市场地下停车场（靠近舟山东路南北门）、纳德酒店停车场（靠近湖州街北门）、浙大城市学院附属小学停车场/宸创大厦停车场（靠近清乐园南门）、浙大城市学院南校区南门停车场。", "sources": ["D-S15", "D-S18"]}
    ],
    "note": "OSM amenity=parking 全部位于南北校区多边形之外；校内车位位置/数量未公开，不绘制具体校内停车位；如有需要仅在服务道旁以通用小汽车/停车标线示意并注明。"
}
for e in land_el + amen_el:
    t = e.get("tags", {})
    if t.get("amenity") == "parking" and e.get("geometry"):
        pts = [loc(g) for g in e["geometry"]]
        c = poly_centroid(pts); cp = campus_of_point(c)
        parking["outside_context_mapped"].append({"osm_way_id": e["id"], "name": t.get("name"), "centroid_local_m": [r(c[0], 1), r(c[1], 1)], "inside_osm_campus_polygon": cp is not None, "source_id": "D-S01"})
# OSM 停车通道（service=parking_aisle）
parking_aisles = [x["id"] for x in roads_out if x.get("service_tag") == "parking_aisle"]
parking["outside_context_mapped_parking_aisles"] = parking_aisles

# 水体
water_inside = []
external_water = []
for e in land_el:
    t = e.get("tags", {})
    if t.get("natural") == "water" or t.get("waterway"):
        geom = e.get("geometry", []); pts = [loc(g) for g in geom]
        rings = POLYS.values()
        inside = any(pip(p, ring) for p in pts for ring in rings)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        c = poly_centroid(pts)
        item = {"osm_way_id": e["id"], "name": t.get("name"), "tags": t,
                "inside_osm_campus_polygon": bool(inside),
                "centroid_local_m": [r(c[0], 1), r(c[1], 1)],
                "bbox_local_m": [r(min(xs), 1), r(min(ys), 1), r(max(xs), 1), r(max(ys), 1)],
                "source_id": "D-S01"}
        if inside: water_inside.append(item)
        else: external_water.append(item)
water = []
water_notes = {
    "on_campus_water": "经逐个 OSM natural=water / waterway 要素的顶点与中央点判定：南北校区两大 OSM 多边形内部均无水体、湖面、喷泉或水池；官方2023生活地图亦未见水体标注。",
    "decision": "不造湖、不造河、不设喷泉。若景观表达需要水元素，只能放在校园外环境语境或明确省略。",
    "canal_context": "上塘河、热水河、红建河、姚家坝河等均在校园多边形外，仅作校外地理语境，不纳入校内模型。"
}

# ----------------------------------------------------------------------------
# 4. 体育场地（OSM leisure=pitch，多边形内）
# ----------------------------------------------------------------------------
sport_zh = {"basketball": "篮球场", "volleyball": "排球场", "soccer": "足球场", "athletics": "田径场", "tennis": "网球场"}
sports = []
for e in land_el:
    t = e.get("tags", {})
    if t.get("leisure") != "pitch": continue
    pts = [loc(g) for g in e["geometry"]]
    c = poly_centroid(pts[:-1] if pts[0] == pts[-1] else pts)
    cp = campus_of_point(c)
    if not cp: continue
    sp = t.get("sport")
    inferred = None
    if e["id"] == 524383311 and not sp:
        sp = "athletics"; inferred = "OSM 仅有 leisure=pitch（28 节点、约 98 m × 179 m 闭合椭圆、外圈周长约 501 m），结合官方“北校区田径场”及官方3D图位置推断为田径场；OSM 未标 sport。"
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    cat = "田径场/足球场（含跑道轮廓）" if sp == "athletics" else sport_zh.get(sp, "未标注球类场地")
    item = {
        "id": f"SP-{e['id']}", "source_id": "D-S01", "osm_way_id": e["id"],
        "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
        "campus": cp, "name": t.get("name") or ("北校区田径场（推断）" if sp == "athletics" else None),
        "category": cat, "sport_osm": t.get("sport"), "sport_effective": sp, "sport_inferred": bool(inferred),
        "leisure": t.get("leisure"), "lit": t.get("lit"), "surface": t.get("surface"), "hoops": t.get("hoops"), "athletics": t.get("athletics"),
        "area_m2": r(shoelace(pts), 1), "perimeter_m": r(polyline_length(pts), 1),
        "centroid_local_m": [r(c[0], 1), r(c[1], 1)],
        "centroid_wgs84": list(inv(c[0], c[1])),
        "bbox_local_m": [r(min(xs), 1), r(min(ys), 1), r(max(xs), 1), r(max(ys), 1)],
        "outline_wgs84": [[r(g["lon"], 7), r(g["lat"], 7)] for g in e["geometry"]],
        "outline_local_m": locs(pts, 2),
        "osm_tags": t,
        "evidence": {"existence_and_outline": "B（OSM 可辨识且位于校园多边形内；官方生活地图/官方3D图显示同址体育设施群）" if not inferred else "B（官方北校区田径场存在 + OSM 唯一大椭圆轮廓同址；sport 为推断）", "surface_material": "C（仅 W524379991等校外有 tartan 标签；校内田径场材质未在OSM标注，不引用校外标签）"},
        "status": "已定位（OSM轮廓）" if not inferred else "已定位（轮廓OSM；用途推断）",
        "notes": inferred or ""
    }
    sports.append(item)
sports.sort(key=lambda x: (0 if x["campus"] == "南校区" else 1, x["centroid_local_m"][0], x["centroid_local_m"][1]))
sports_stats = {"total_pitch_polygons_inside": len(sports),
                "by_campus": {}, "by_sport_effective": {}}
for s in sports:
    for bucket, key in [("by_campus", s["campus"]), ("by_sport_effective", s["sport_effective"])]:
        sports_stats[bucket][key] = sports_stats[bucket].get(key, 0) + 1
sports_stats["note"] = "按OSM独立pitch多边形计数；W524383320/321为两片大尺寸篮球场多边形，可能各含多块场地但OSM只绘外框，不擅自拆分。"
# 校外体育设施（记录排除）
excluded_sports = []
for e in land_el:
    t = e.get("tags", {})
    if t.get("leisure") == "pitch":
        pts = [loc(g) for g in e["geometry"]]
        c = poly_centroid(pts[:-1] if pts[0] == pts[-1] else pts)
        if campus_of_point(c) is None:
            excluded_sports.append({"osm_way_id": e["id"], "name": t.get("name"), "sport": t.get("sport"), "surface": t.get("surface"),
                                    "leisure": t.get("leisure"), "centroid_local_m": [r(c[0], 1), r(c[1], 1)],
                                    "reason": "位于南/北校区 OSM 多边形之外；归属未核实，可能为相邻学校/单位设施，按任务要求不计入校内体育设施"})
excluded_sports.sort(key=lambda x: x["osm_way_id"])

# ----------------------------------------------------------------------------
# 5. 出入口（校门）
# ----------------------------------------------------------------------------
def gate_record(gid, name, aliases, campus, role, road, local, name_conf, loc_conf, sources_, status, notes, alternatives=None, addr=None, opening=None):
    lon, lat = inv(local[0], local[1])
    d = {"id": gid, "name": name, "aliases": aliases, "campus": campus, "role": role,
         "adjacent_road": road, "address_clue": addr, "local_m": [r(local[0], 1), r(local[1], 1)], "lon": r(lon, 7), "lat": r(lat, 7),
         "name_confidence": name_conf, "location_confidence": loc_conf, "sources": sources_, "status": status,
         "opening_status": opening or "官方未公布开放时段/是否对公众开放；按现状校门管理理解，勿推定24h开放。",
         "notes": notes}
    if alternatives: d["candidate_range_local_m"] = alternatives
    return d

entrances = []
entrances.append(gate_record("EN-01", "南校区南门", ["南大门", "树人街8号南门", "学校主校门（官方指引常用）"], "南校区",
    "主入口；官方MPA咨询会自驾入场、继续教育学院考试/办事推荐入口", "树人街", (-33.6, -377.1),
    "A（官方多份文字通知）", "C（OSM 校内 residential 支路 W524345456 与南校区边界的交点；非GPS实测）",
    ["D-S02", "D-S03", "D-S21"], "名称已核实；点位OSM交口推定",
    "官方：树人街8号南校区南门；MPA：自驾从南校区南门入场；继续教育：建议从南校区南门进入；停电通知出现“南大门传达室”。OSM W524345456 自南边界进入并在校内分叉，位置与官方3D图入口相对位置一致。",
    addr="树人街8号（学校地址）", alternatives=[[-33.6, -377.1]]))
entrances.append(gate_record("EN-02", "南校区北门", ["南校区北门（舟山东路19号）"], "南校区",
    "次入口；MPA通知打车入场门，历史招聘通知指定入口", "舟山东路", (194.1, -21.7),
    "A（官方通知 D-S02、D-S17）", "C（由两处 OSM 自行车租赁点“树人大学大门左/右”夹持推定，位于北边界中段；未测绘）",
    ["D-S02", "D-S17", "D-S01"], "名称已核实；点位候选（需现场核实）",
    "官方2021招聘通知明确“南校区北门（杭州市拱墅区舟山东路19号）”；MPA通知打车从南校区北门入场。OSM 两处 amenity=bicycle_rental 节点名称为“树人大学大门右侧/左侧自行车租赁点”，坐标(166.9,-35.3)/(221.3,-32.4)，对称分布于本候选点两侧，推断主门位于其间的北边界；该门未见于OSM entrance/barrier标签。",
    addr="舟山东路19号（2021年历史门牌）", alternatives=[[166.9, -21.9], [221.3, -20.8]]))
entrances.append(gate_record("EN-03", "南校区西门", ["南校区西门（东教路侧）"], "南校区",
    "官方3D位置图标注的次入口；通行性质/开放状态待核", "东教路", (-367.2, -104.5),
    "B（官方位置示意图直接标注“南校区西门”）", "D（按示意图相对位置置于南校区西边界最西凸出部，面向东教路；未测绘）",
    ["D-S03"], "名称有官方图证；点位示意候选",
    "仅官方8号楼位置3D示意图标注，位于校园西侧、树人之家/15号楼/18号楼一侧；OSM在此处未绘出穿越边界的车行道路。若建模，门体可作为示意并标注低置信，不应当作主要人流入口。"))
entrances.append(gate_record("EN-04", "北校区南门", ["北校区南门（舟山东路36号）"], "北校区",
    "北校区南侧主入口；官方招聘会自驾指定入口；地铁善贤站步行来校方向", "舟山东路", (179.6, -11.5),
    "A（官方通知 D-S16；官方3D图 D-S03）", "B（OSM residential 支路 W524383312 自舟山东路向北穿越北校区南边界的交点；非实测门柱位置）",
    ["D-S18", "D-S03", "D-S21"], "名称已核实；点位OSM+官方图互证",
    "官方2025春招会：地点舟山东路36号北校区，自驾至舟山东路36号北校区南门进校；官方8号楼示意图在舟山东路北侧标注“北校区南门”；OSM W524383312 由(179.0,12.9)向南至(179.7,-16.2)穿出北校区边界接舟山东路，交点(179.6,-11.5)作为门址基线。",
    addr="舟山东路36号（北校区）", alternatives=[[179.6, -11.5]]))
entrances.append(gate_record("EN-05", "北校区北门", ["湖州街北门", "湖州街北校区北门", "湖州街校门"], "北校区",
    "北校区北/东北侧入口；官方迎新生报到大巴下客点（崇德书院）", "湖州街", (230.7, 379.6),
    "A（官方2026入学攻略 D-S14、2025交通攻略 D-S15）", "D（仅在 OSM 北边界上按内部支路 W524383302 北端延长线与湖州街方向取候选点；官方未给坐标，存在±30 m以上不确定性）",
    ["D-S14", "D-S15", "D-S18"], "名称已核实；点位候选（重点待核）",
    "官方：湖州街北校区北门（崇德书院报到下客点）、湖州街北门；地址线索“湖州街50号/48号校门”（2023迎新交通指南）。OSM北校区多边形北界 y≈379.6，内部服务路 W524383301/302/309 在北侧形成回环，端点(230.7,366.7)最接近北界；取同一经线交北界为占位。实际北门可能偏东临湖州街斜边，须现场或高清影像核实。",
    addr="湖州街北侧（2023年指南提及湖州街48/50号校门）", alternatives=[[178.3, 379.6], [230.7, 379.6], [303.4, 380.2]]))
unconfirmed_gates = [
    {"candidate": "南校区东门/北校区东门（善贤地铁站侧）", "status": "未核实、不建模为正式校门",
     "evidence": "官方图文未检索到“东门”命名；OSM 无 entrance 节点。OSM 仅有服务支路 W524374139（自南校区东界穿出至 x≈335）、W536287380（绕过北校区东南角外侧）以及 W1477344457（自东侧接校内 W524374077），可能为后勤/消防/地铁接驳口，不能据此称东门。"},
    {"candidate": "OSM node 13707459526（door=yes, entrance=yes）", "status": "不采用",
     "evidence": "位于本地(-231.6,302.4)，在两校区多边形之外，属相邻地块；非本校校门。"}
]

# ----------------------------------------------------------------------------
# 6. POI（官方文字/官方图证；无精确坐标者不伪造坐标）
# ----------------------------------------------------------------------------
pois = []
def add_poi(name, category, campus_zone, aliases, building_hint, status, evidence_level, sources_, notes, inside_poly=None, coords_status="未定位（仅到校区/生活区或楼栋级）", candidate=None):
    d = {"id": f"POI-{len(pois)+1:02d}", "name": name, "category": category, "campus_zone": campus_zone,
         "aliases": aliases, "building_hint": building_hint, "status": status, "evidence_level": evidence_level,
         "sources": sources_, "inside_osm_main_polygon": inside_poly, "coords_status": coords_status,
         "local_m": None, "lon": None, "lat": None, "notes": notes}
    if candidate: d["osm_candidate"] = candidate
    pois.append(d)

# --- 餐饮 ---
add_poi("花园餐厅（树人之家三楼）", "餐饮", "南校区", ["树人之家三楼餐厅", "教工餐厅（历史称谓）"], "树人之家 3F",
        "在册营业（2026暑假保障餐厅）", "A", ["D-S06", "D-S11", "D-S07"], "官方后勤2026-07-15暑期通知明确：花园餐厅保障性餐厅不停业，别称树人之家三楼餐厅；媒体2026-11称南校区·树人之家二楼另有餐厅。", True)
add_poi("树人之家二楼餐厅", "餐饮", "南校区", [], "树人之家 2F",
        "在册（2026-09-10恢复营业）", "A", ["D-S06", "D-S11"], "官方后勤与媒体干饭指南均称南校区·树人之家二楼；具体窗口以现场为准。", True)
add_poi("致勤餐厅（一楼）", "餐饮", "北校区", ["北校区食堂一楼", "致勤一楼"], "北校区食堂/综合主楼（官方生活地图将致勤餐厅、知禾餐厅标于综合主楼与致勤园旁）",
        "在册（2026-09-01恢复营业）", "A", ["D-S06", "D-S11", "D-S10", "D-S08"], "官方后勤及媒体均称北校区食堂一楼致勤餐厅；生活地图示意其位于综合主楼裙楼/附近，坐标未公开。", True)
add_poi("致勤餐厅（二楼）", "餐饮", "北校区", ["致勤二楼", "江南味稻（二楼窗口）", "喜洋洋/兰州拉面等窗口"], "北校区 致勤餐厅 2F",
        "在册（部分窗口假期营业；以现场为准）", "A", ["D-S06", "D-S11"], "2026中秋通知显示二楼有江南味稻、喜洋洋、兰州拉面等窗口；媒体干饭指南称二楼·江南味稻。", True)
add_poi("知禾餐厅", "餐饮", "北校区", [], "官方生活地图标于综合主楼/致勤园一侧（与致勤餐厅相邻示意）",
        "在册", "A", ["D-S06", "D-S10", "D-S08"], "后勤2026暑期/官方指南列入拱宸桥校区餐厅；卡通生活地图示意位置仅供语义参考，不测绘。", True)
add_poi("食源小栈（食源TOGO速取窗）", "餐饮", "北校区", ["食源小栈", "食源TOGO速取窗", "食源食堂（历史称谓）"], "北校区体育馆后方",
        "在册（快餐小栈/窗口；假期可能停业）", "B", ["D-S10", "D-S11", "D-S07", "D-S08"], "2026-11媒体：北校区体育馆后方·食源小栈；2020官方推文称食源食堂造福北校区；2025指南列入北校区食源TOGO速取窗。", True)
add_poi("北校区共享空间", "餐饮/休闲", "北校区", ["北小区共享空间（2025指南笔误）"], "官方生活地图标于北校区南侧生活街区（共享空间）",
        "在册；含瑞幸咖啡（2020报道）", "B", ["D-S07", "D-S10", "D-S08"], "2020官方：北校区共享空间有空调沙发软椅并供瑞幸咖啡；2025指南餐厅列表及生活地图标注共享空间。", True)
add_poi("致和园小栈", "餐饮", "树人街·致和园生活区（OSM主多边形外）", ["致和园小餐车", "致和园供应点（2021年称谓）"], "致和园生活区（树人街侧，卡通图置于南校区南界外）",
        "在册/餐车供应（以现场为准）", "B", ["D-S10", "D-S14", "D-S08"], "2025指南列“致和园小栈”；2026新生报到点称“树人街致和园”；官方生活地图在南校区底部外侧标致和园/致和园小栈。位于OSM主多边形外，不应画入主校区红线。", False)
add_poi("清乐园餐厅", "餐饮", "清乐园生活区（OSM主多边形外·西侧生活区）", ["清乐园小餐车"], "清乐园生活区（舟山东路西段生活区）",
        "官方生活地图标注（2023）；供餐状态以现场为准", "B", ["D-S08", "D-S07"], "官方生活地图标注“清乐园餐厅”；据官方图文位于主校区西门/西北侧生活区，与清乐园4栋宿舍相邻；不在OSM两大多边形内，位置仅示意。", False)
add_poi("A4教学楼创咖", "餐饮", "南校区", ["A4创咖"], "教学主楼 A4 一层/楼下",
        "媒体2026-11报道在营", "C", ["D-S11", "D-S03"], "媒体干饭指南称“南校区·A4教学楼创咖”；A4位置由官方3D图确认在南校区教学主楼群，咖啡点本身无官方独立公告。", True)
# --- 便利零售 ---
add_poi("十足便利店", "超市/便利店", "拱宸桥校区（具体位置待核）", [], "校内超市网点（官方后勤星级评定对象）",
        "在营（2022官方；2025指南仍列入）", "A", ["D-S09", "D-S10"], "官方后勤2022明确拱宸桥校区十足便利店为校内超市网点；具体在哪个楼栋/门牌未公开，不臆测位置。", None)
add_poi("7-ELEVEN便利店", "便利店", "拱宸桥校区（具体位置待核）", ["7-11"], "校内",
        "2025指南列入", "C", ["D-S10"], "官方新生入学指南（转载）称拱宸桥校区内有7-11；具体门址未公开，待现场核实。", None)
add_poi("瑞幸咖啡", "咖啡/饮品", "北校区", ["luckin coffee"], "北校区共享空间（据2020官方推文）；其他点位待核",
        "在营（2020/2025）", "B", ["D-S07", "D-S10"], "2020官方称北校区共享空间可来一杯瑞幸咖啡；2025指南列校内瑞幸咖啡。", True)
add_poi("库迪咖啡", "咖啡/饮品", "拱宸桥校区（具体位置待核）", ["Cotti Coffee"], "校内",
        "2025指南列入", "C", ["D-S10"], "官方新生入学指南（转载）列拱宸桥校区内有库迪咖啡；具体门址未公开。", None)
add_poi("北校区中邮驿站", "快递服务", "北校区", ["中邮驿站", "中国邮政"], "官方生活地图标于北校区南部生活街区；2024报到指南将其列为杭州校区报到点",
        "官方图/通知标注", "B", ["D-S18", "D-S08"], "2024新生报到指南：浙江树人学院北校区中邮驿站；官方生活地图与官方3D图均出现“中国邮政”/北校区中邮驿站。", True)
add_poi("菜鸟驿站", "快递服务", "清乐园生活区侧（OSM主多边形外）", [], "官方生活地图标于清乐园南侧、菜鸟驿站贴近生活区道路",
        "官方生活地图标注", "C", ["D-S08"], "仅卡通图标示意，具体门址待核；另据2025指南校内另有中邮驿站。", False)
# --- 医疗 ---
add_poi("卫生所（拱宸桥校区卫生所）", "医疗服务", "南校区西侧", ["校医务室", "校医院（惯称）"], "18号楼 1–2 楼（树人街8号）",
        "官方列明科室与门诊；具体开放时间以现场为准", "A", ["D-S05", "D-S03", "D-S08"], "官方后勤2021：浙江树人大学内设医疗机构，拱宸桥校区卫生所位于18号楼1–2楼，设内科、口腔科、中医科、中西医结合科、预防保健科；电话0571-88297120/88297192。官方3D图与生活地图均将18号楼/卫生所标于南校区西侧。", True, "已核实到楼栋/楼层，OSM多边形候选轮廓未确认")
# --- 宿舍 ---
add_poi("致勤东楼", "学生宿舍", "北校区", ["致勤东"], "北校区致勤宿舍组团（崇德书院）",
        "在用；官方2025/2026新生指南", "A", ["D-S12", "D-S14", "D-S07"], "崇德书院覆盖致勤东楼/致勤西楼/致勤北主楼和辅楼；2026报到点含致勤东楼。官方3D图将致勤楼东楼标于北校区北部靠湖州街一侧。", True)
add_poi("致勤西楼", "学生宿舍", "北校区", ["致勤西"], "北校区致勤宿舍组团（崇德书院）",
        "在用；官方2025/2026新生指南", "A", ["D-S12", "D-S14", "D-S07"], "崇德书院宿舍；2025新生报到点。", True)
add_poi("致勤北主楼（综合主楼/综合楼）", "学生宿舍", "北校区", ["致勤北", "综合主楼", "综合楼"], "北校区北部致勤组团主楼（官方生活地图“综合主楼”）",
        "在用；可容纳2000余人（2020官方）", "A", ["D-S07", "D-S12", "D-S14", "D-S08"], "2020官方：致勤北（综合楼）最能容纳两千多号人，与致勤东、致勤西形成铁三角；2025书院指南称致勤北主楼；2026报到点有致勤北1楼/2楼。", True)
add_poi("致勤北辅楼（致勤北2楼）", "学生宿舍", "北校区", ["致勤北辅楼", "致勤北2楼"], "北校区致勤组团（崇德书院）",
        "在用；官方2025/2026新生指南", "B", ["D-S12", "D-S14"], "2025指南列致勤北辅楼；2026报到点列致勤北2楼；可能为同一辅楼不同称谓，待核。", True)
add_poi("清乐园1–4号楼", "学生宿舍", "清乐园生活区（OSM主多边形外·西侧）", ["清乐园"], "清乐园生活区，4栋楼（重智书院）",
        "在用；官方2025书院指南", "B", ["D-S12", "D-S13", "D-S07", "D-S08"], "重智书院覆盖清乐园与西区宿舍；2025书院指南称清乐园由4栋楼组成；位于主校区西侧独立生活区、临近舟山东路西段，不在OSM两大多边形内，不应强行画入主校园。", False)
add_poi("致和园", "学生宿舍", "树人街·致和园生活区（OSM主多边形外）", ["致和园（重智书院报到点）"], "树人街侧生活区（官方生活地图置于南校区南界外）",
        "在用；2026新生报到点", "B", ["D-S14", "D-S07", "D-S19", "D-S08"], "2026官方入学攻略：树人街致和园（重智书院）报到点；2020官方将其列入宿舍；位于南校区南边界外，不画入OSM主多边形。", False)
add_poi("西区宿舍（含22号楼、23号楼）", "学生宿舍", "南校区西区", ["西区宿舍", "22号楼", "23号楼"], "南校区西侧生活区（官方3D图标注22、23号楼，邻近西区服务中心、18号楼）",
        "在用；部分可能为历史楼号", "B", ["D-S12", "D-S07", "D-S19", "D-S03"], "重智书院覆盖清乐园与西区宿舍；2020官方文称还有南校区22号和23号楼；官方3D图西区见22/23号楼。OSM西侧多边形内有若干未命名建筑，但无OSM名称映射，待Agent B核实。", True)
# --- 体育设施 ---
add_poi("北校区田径场", "体育设施", "北校区", ["操场", "拱宸桥北校区田径场"], "OSM way 524383311 椭圆轮廓（北校区东部，体育馆东侧、26号楼北侧）",
        "在用；官方2025草地音乐节场地", "B", ["D-S04", "D-S03", "D-S08"], "官方崇德书院2025-05-22活动预告两次明确“拱宸桥北校区田径场”；官方3D图与生活地图均显示北校区东侧标准操场。OSM该椭圆无sport标签，但形状/位置/官方证据共同支持其为田径场，详见sports。", True, "已定位（采用OSM轮廓SP-524383311）")
add_poi("北校区体育馆", "体育设施", "北校区", ["体育馆（北校区）"], "官方图：北校区田径场西侧、球场东侧的白色大场馆；OSM未命名大体量建筑 N-05 方向为候选，待核",
        "在用；官方图/官方推文", "B", ["D-S03", "D-S08", "D-S11", "D-S07"], "官方生活地图/3D图明确北校区体育馆位于田径场西侧；官方媒体称食源小栈在体育馆后方；2023运动会规程提到拱宸桥校区体育馆主馆。OSM无体育馆名称，不将未命名建筑直接命名；建议Agent B核对轮廓后再贴名。", True, "未定位到正式OSM轮廓")
add_poi("室外篮球场/球场群（北校区）", "体育设施", "北校区", ["北校区室外球场"], "OSM W524383315–319（5片篮球）、W524383320–321（2片大篮球pitch）、W524383322（排球）、W524383323（足球）",
        "在用（OSM绘出）；官方生活地图/3D图均显示北校区大片球场", "A", ["D-S01", "D-S03", "D-S08"], "具体每片几何与计数见sports数组；官方示意图显示红绿相间多片球场与体育馆相邻。", True, "已定位（OSM轮廓）")
add_poi("室外球场群（南校区西侧）", "体育设施", "南校区西侧", ["西区红绿球场"], "OSM W524374101/105/108（3片篮球pitch，南校区西北部，18/22号楼东侧）",
        "在用（OSM绘出）；官方3D图显示红绿球场在红线内", "A", ["D-S01", "D-S03", "D-S08"], "官方3D图在南校区西侧、第一实验大楼/西区附近画出成组红绿球场；OSM绘出3片相邻篮球场；生活地图亦标雷同位置球场。", True, "已定位（OSM轮廓）")
# --- 文化/教学 landmarks as POI ---
add_poi("贺田图书馆（图信中心）", "文化/图书", "南校区中心", ["图信中心", "图书馆", "拱宸桥馆（图书馆通知称谓）"], "官方3D图：南校区中心横向大体量建筑，树人之家/树人礼堂东侧、行政楼西南侧；门前为树人广场",
        "在用", "A", ["D-S07", "D-S20", "D-S03", "D-S08", "D-S21"], "官方校园风光页标题“拱宸桥校区贺田图书馆”；2020官方推文称图信中心为拱宸桥校区标志性建筑、十一层；官方3D图标注贺田图书馆位于南校区中心；图书馆开放通知称拱宸桥馆。OSM未命名大体量 W524374069(c≈(-42,-118),7621㎡) 可能候选，待Agent B核实，不作定论。", True, "存在/名称为官方；精确轮廓候选待核", {"osm_way_id": 524374069, "local_centroid_m": [-42.0, -117.9], "caveat": "仅几何方位推测（D级），非官方楼栋映射"})
add_poi("树人礼堂", "文化/礼堂", "南校区", ["礼堂"], "官方3D图/生活地图：贺田图书馆西侧、树人之家东侧附近",
        "在用", "B", ["D-S07", "D-S03", "D-S08"], "2020官方推文列入树人礼堂；官方图标注。未定位OSM轮廓。", True, "未定位到正式OSM轮廓")
add_poi("教学主楼群（A1–A4、B1–B2）", "教学", "南校区", ["A1/A2/A3/A4教学楼", "B1/B2教学楼"], "官方3D图：南校区南部、树人广场以南的中轴对称教学楼组团",
        "在用", "A", ["D-S07", "D-S10", "D-S03", "D-S08"], "官方指南明确杭州校区上课地点A1–A4、B1–B2；官方图与生活地图显示其围绕南校区中轴庭院布置；A4楼下有创咖（媒体）。", True, "存在已核实；各栋OSM轮廓由Agent B映射")
add_poi("交叉科学研究院", "科研/教学", "北校区", ["9号楼（交叉科学研究院）"], "官方图：北校区中部偏南，球场南侧、中国邮政/10号楼东侧",
        "在用（原9号楼改造）", "B", ["D-S07", "D-S03", "D-S08"], "2020官方：原9号楼改造为交叉科学研究院；官方3D图与生活地图标注。", True, "未定位到正式OSM轮廓")

# 生活服务图例（仅线索，不逐点建模）
life_map_facility_clues = {
    "source": "D-S08（官方2023生活地图卡通图）",
    "items": [
        {"name": "新能源汽车充电桩/电动车充电桩", "map_observation": "图例列“汽车充电桩”“充电桩”，图面多处绿色充电桩图标分布南北校区；无坐标无数量台账", "model_use": "仅可作通用示意点位或不建模，不得按图标位置声称真实充电设施坐标"},
        {"name": "AED", "map_observation": "南校区卫生所/教师中心/东侧、北校区体育馆/致勤园等多处有AED图标", "model_use": "仅语义线索，不入几何；不作为真实急救设备点位"},
        {"name": "爱心雨伞", "map_observation": "图例列爱心雨伞，南校区教师中心附近见图标", "model_use": "仅生活服务线索"},
        {"name": "商贸街", "map_observation": "南校区西南生活服务区（18号楼以南、树人街以北）标“商贸街”", "model_use": "仅片区语义，不定位门面"},
        {"name": "AED/充电桩 icons count", "map_observation": "卡通示意，非资产台账", "model_use": "数量与位置未核实"}
    ]
}

# ----------------------------------------------------------------------------
# 7. 绿地、广场、景观线索
# ----------------------------------------------------------------------------
green = {
    "osm_mapped_inside_campus": {
        "leisure=park": [], "leisure=garden": [], "landuse=grass": [], "natural=wood": [], "natural=scrub": [],
        "note": "OSM 导出中 leisure=park 仅城北体育公园（校外）；natural=wood 多边形全部位于两校区多边形之外；OSM 未绘校内草地/林地/花园边界。"
    },
    "evidenced_green_nodes": [
        {"name": "北校区田径场内场草坪", "campus": "北校区", "evidence": "官方称在此举办草地音乐节（D-S04）+ 官方图显示操场内场绿色草坪（D-S03/D-S08）；OSM椭圆W524383311内场", "geometry": "取W524383311内场近似（示意）；不声称具体草种/真实边界", "source": ["D-S04", "D-S03", "D-S08"]},
        {"name": "致勤园", "campus": "北校区", "evidence": "官方2023生活地图在综合主楼/致勤餐厅南侧标注“致勤园”（原图辨字为致，与致勤餐厅同名；非‘教勤园’）", "geometry": "仅园林节点名称与大致方位；边界待核，不绘精确面", "source": ["D-S08"]},
        {"name": "树人园", "campus": "南校区东侧", "evidence": "官方2023生活地图在南校区东部、查济民大厦/树人人文印社以东标注竖向“树人园”", "geometry": "仅园林节点；边界待核", "source": ["D-S08"]},
        {"name": "树人广场及图书馆周边庭院绿化", "campus": "南校区中轴", "evidence": "官方推文：树人广场为图信中心门前广场/通往教学楼必经路（D-S07）；官方3D图、生活地图及卫星图显示教学主楼与图书馆间有对称庭院绿地", "geometry": "广场与人行硬质空间为主；周边草坪/花坛仅为程序化示意，无OSM草地边界", "source": ["D-S07", "D-S03", "D-S08"]},
        {"name": "北校区南部林荫绿地", "campus": "北校区", "evidence": "卫星影像（Agent B lead_osm_sat_overlay/lead_north_campus）可见北校区南半部有连续树冠与步行园路；OSM未绘绿地", "geometry": "仅用于树木程序化密度分区的视觉依据；不声称调查树种/绿地红线", "source": ["satellite_visual_only"]}
    ],
    "procedural_greenery_disclaimer": "校内草坪/树阵/花境无可靠实测边界；Agent E如需草地色块，仅可在建筑间空地与田径场内场做通用示意，并标注“程序化示意”。树木点全部为候选规则生成，不是实测。"
}
plazas = [
 {"id": "PL-01", "name": "树人广场", "aliases": ["图信中心门前广场"], "campus": "南校区", "type": "广场（通行/活动硬质铺装，具体材质未核实）",
  "evidence": [{"sid": "D-S07", "quote": "树人广场——图信中心门前那块广场……白天这是通往教学楼的必经路；夜晚滑板"}],
  "status": "名称、存在及相对位置已核实（官方推文）；边界/面积/铺装形式待核",
  "approx_placeholder_local_m": [-20.0, -172.0], "approx_shape_model": "示意椭圆/圆角矩形，短轴约36 m、长轴约46 m（纯示意，不是实测）",
  "placeholder_only": True, "evidence_level": "B（位置语义）/D（范围示意）",
  "sources": ["D-S07", "D-S03", "D-S08"],
  "notes": "官方称其在图信中心门前，是通往教学楼的必经路。官方3D图/生活地图为示意非比例尺，无法量取边界；占位锚点取南校区中轴教学组团与图书馆候选轮廓之间，仅供Agent E摆放广场并明确标“示意”，不应进入任何测绘类统计。"
}
]
plaza_candidates_unverified = [
 {"name": "南门入口集散铺装（未命名）", "status": "待核", "notes": "官方3D图在树人街南门内画有圆形/扇形铺装图案，但未给名称；可作入口小广场通用示意，不得称为已核实广场。"},
 {"name": "北校区体育馆/操场前广场", "status": "待核", "notes": "官方卡通图有装饰性空地，无命名广场文字证据，不列入正式plaza。"}
]
landmark_entry_clues = [
 {"landmark": "南校区南门（树人街8号）", "clue": "官方反复指定为主要到达/入场门；官方3D图红线显示由南门向北进入后沿校内道路到达教学楼与8号楼。树人街8号地址与OSM树人街边界交口一致。", "confidence": "B", "sources": ["D-S02", "D-S03"]},
 {"landmark": "贺田图书馆（图信中心）—树人广场", "clue": "官方推文明确“树人广场＝图信中心门前那块广场”，为人流去教学楼的必经节点。可推断图信中心主入口面向广场、广场为图书馆与教学主楼之间的核心步行前场；但入口朝向(南/北)、门廊数量、广场形状均无图纸，不应当作事实。", "confidence": "入口朝广场：B；朝向/尺度：待核", "sources": ["D-S07", "D-S03", "D-S08"]},
 {"landmark": "树人礼堂", "clue": "官方图显示位于南校区图书馆西侧、树人人之家东侧；主入口立面待核，不设臆造浮雕/标语。", "confidence": "位置相对B；入口D", "sources": ["D-S03", "D-S08"]},
 {"landmark": "北校区田径场", "clue": "官方北校区田径场，用于草地音乐节/青春市集；OSM唯一同址大椭圆W524383311可作跑道几何。内场草坪可作集会活动区示意。", "confidence": "B", "sources": ["D-S04", "D-S03"]},
 {"landmark": "北校区体育馆", "clue": "官方图/推文称体育馆在田径场西侧，其后方有食源小栈。OSM北校区内有未命名大体量建筑，候选待Agent B核对，不在本文件中强行映射楼名/入口。", "confidence": "位置相对B；轮廓/入口待核", "sources": ["D-S03", "D-S08", "D-S11"]},
 {"landmark": "树人之家（南校区）", "clue": "官方3D图将其标于南校区西侧、南校区西门附近；2–3楼为餐厅（官方后勤/媒体）。主入口具体朝向东/南未知，不设事实性门廊。", "confidence": "食堂在楼内A；入口D", "sources": ["D-S06", "D-S11", "D-S03"]},
 {"landmark": "各教学主楼入口", "clue": "A1–A4、B1–B2仅在官方图呈现为中轴院落式组团；各楼前台阶/坡道/主入口位置无图纸。若模型加门廊/台阶，仅作通用示意并标注。", "confidence": "待核/示意", "sources": ["D-S03", "D-S10"]}
]

# ----------------------------------------------------------------------------
# 8. 程序化树木候选点
# ----------------------------------------------------------------------------
RES = 1.0
XMIN, XMAX, YMIN, YMAX = -385.0, 385.0, -390.0, 390.0
W = int(round((XMAX - XMIN) / RES)); H = int(round((YMAX - YMIN) / RES))
def to_px(p):
    return ((p[0] - XMIN) / RES, (YMAX - p[1]) / RES)

def new_mask(): return Image.new("L", (W, H), 0)

def raster_poly(pts, closed_ring=False):
    im = new_mask(); d = ImageDraw.Draw(im)
    seq = list(pts)
    if not closed_ring and seq[0] != seq[-1]: seq = seq + [seq[0]]
    d.polygon([to_px(p) for p in seq], fill=255)
    return im

# inside/inset
inside_eroded = {}
for cn, ring in POLYS.items():
    im = raster_poly(ring, closed_ring=True).filter(ImageFilter.MinFilter(7))  # erode ~3m
    inside_eroded[cn] = np.array(im) > 0

# buildings buffer 3m
bld_im = new_mask(); db = ImageDraw.Draw(bld_im)
for e in bld_el:
    pts = [loc(g) for g in e["geometry"]]
    if len(pts) >= 3:
        db.polygon([to_px(p) for p in pts], fill=255)
bld_buf = np.array(bld_im.filter(ImageFilter.MaxFilter(7))) > 0

# roads buffer: half width + 1.5m clearance, all roads (so adjacent city roads also avoided)
road_im = new_mask(); dr = ImageDraw.Draw(road_im)
for rd in roads_out:
    pts = rd["centerline_local_m"]; wpx = max(1, int(round(rd["width_m"] + 2 * 1.5)))
    pp = [to_px(p) for p in pts]
    if len(pp) >= 2:
        dr.line(pp, fill=255, width=wpx, joint="curve")
    rr = wpx / 2.0
    for p in (pp[0], pp[-1]):
        dr.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), fill=255)
road_buf = np.array(road_im) > 0

# sports buffer 2m
spt_im = new_mask(); ds = ImageDraw.Draw(spt_im)
for s in sports:
    pts = [tuple(p) for p in s["outline_local_m"]]
    ds.polygon([to_px(p) for p in pts], fill=255)
spt_buf = np.array(spt_im.filter(ImageFilter.MaxFilter(5))) > 0

# plaza + gate apron exclusion (schematic keep-clear)
excl_im = new_mask(); de = ImageDraw.Draw(excl_im)
pc = to_px((-20.0, -172.0)); rr = 24.0 / RES
de.ellipse((pc[0] - rr, pc[1] - rr, pc[0] + rr, pc[1] + rr), fill=255)
for g in entrances:
    # only markers with real/probable boundary locations; keep 10m radius free (schematic)
    pc = to_px(g["local_m"]); rr = 10.0 / RES
    de.ellipse((pc[0] - rr, pc[1] - rr, pc[0] + rr, pc[1] + rr), fill=255)
excl_buf = np.array(excl_im) > 0

# numpy grid coords
cols = np.arange(W); rows = np.arange(H)
XX = XMIN + (cols + 0.5) * RES
YY = YMAX - (rows + 0.5) * RES
GX, GY = np.meshgrid(XX, YY)

available = {}
for cn in POLYS:
    available[cn] = inside_eroded[cn] & (~bld_buf) & (~road_buf) & (~spt_buf) & (~excl_buf)

TARGET_SPACING_M = 7.0
TARGETS = {"南校区": 120, "北校区": 120}

def weighted_sample(cn, target, spacing, seed):
    mask = available[cn]
    rr, cc = np.nonzero(mask)
    xs = XX[cc]; ys = YY[rr]
    if cn == "北校区":
        w = np.ones(len(xs)) * 1.0
        w = np.where(ys < 80, 2.2, w)
        w = np.where((ys >= 80) & (ys < 140), 1.35, w)
        w = np.where((xs > 250) & (ys < 125), w * 1.25, w)
    else:
        w = np.ones(len(xs)) * 1.0
        w = np.where((ys > -205) & (ys < -60) & (xs > -170) & (xs < 70), 1.25, w)
        w = np.where(ys < -300, 0.85, w)
    rng = np.random.default_rng(seed)
    keys = rng.exponential(scale=1.0 / w)
    order = np.argsort(keys)
    acc = []
    sp2 = spacing * spacing
    for idx in order:
        x = float(xs[idx]); y = float(ys[idx])
        ok = True
        for (ax, ay) in acc:
            if (x - ax) ** 2 + (y - ay) ** 2 < sp2:
                ok = False; break
        if ok:
            acc.append((x, y))
            if len(acc) >= target: break
    return acc

accS = weighted_sample("南校区", TARGETS["南校区"], TARGET_SPACING_M, 20261224)
accN = weighted_sample("北校区", TARGETS["北校区"], TARGET_SPACING_M, 20261225)
print("available cells:", {k:int(v.sum()) for k,v in available.items()}, "accepted:", len(accS), len(accN))

# geometry distances for prototype assignment
bld_polys = [[loc(g) for g in e["geometry"]] for e in bld_el if len(e.get("geometry", [])) >= 4]
def min_dist_building(p):
    best = 1e9
    for pts in bld_polys:
        xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
        if p[0] < min(xs) - 25 or p[0] > max(xs) + 25 or p[1] < min(ys) - 25 or p[1] > max(ys) + 25: continue
        if pip(p, pts): return 0.0
        d = dist_poly_edges(p, pts)
        if d < best: best = d
    return best if best < 1e8 else 30.0

PROTOTYPES = {
 "broadleaf_round": {"label_zh": "圆冠阔叶常绿乔木（香樟类意向；非树种实测）", "height_m_range": [7.5, 9.5], "canopy_radius_m_range": [2.8, 3.8], "trunk_radius_m_range": [0.22, 0.32], "color_hex": "#3f7f4a", "tri_estimate_each": 280, "lowpoly_hint": "6–8边截锥树干 + 2层错位不规则球冠（icosphere/低段数球，次层略小上移）"},
 "small_ornamental": {"label_zh": "小乔木/观花常绿（桂花类意向；非树种实测）", "height_m_range": [3.8, 5.0], "canopy_radius_m_range": [1.7, 2.3], "trunk_radius_m_range": [0.10, 0.15], "color_hex": "#6f9a4b", "tri_estimate_each": 180, "lowpoly_hint": "5–6边短树干 + 压扁圆球/伞形多面冠（1–2团）"},
 "conical_accent": {"label_zh": "尖塔/圆柱形落叶或针叶乔木（水杉类意向；非树种实测）", "height_m_range": [8.5, 11.5], "canopy_radius_m_range": [1.5, 2.1], "trunk_radius_m_range": [0.16, 0.22], "color_hex": "#5b8f58", "tri_estimate_each": 160, "lowpoly_hint": "细直树干 + 2–3层叠锥/八面体拉长锥冠，可做秋色变体"}
}

rng_assign = np.random.default_rng(20261226)
veg_points = []
qa_rows = []
for cn, acc, prefix, quota in [("南校区", accS, "TR-S", {"small_ornamental": 30, "conical_accent": 18}), ("北校区", accN, "TR-N", {"small_ornamental": 30, "conical_accent": 18})]:
    ring = POLYS[cn]
    items = []
    for (x, y) in sorted(acc, key=lambda p: (-p[1], p[0])):
        db_ = min_dist_building((x, y)); dbr = dist_poly_edges((x, y), ring)
        items.append({"x": x, "y": y, "d_build": db_, "d_boundary": dbr, "u1": float(rng_assign.random()), "u2": float(rng_assign.random())})
    # assign
    for it in items: it["type"] = "broadleaf_round"
    for typ, key in [("small_ornamental", lambda it: (1.0 / (it["d_build"] + 1.5)) * (1.0 + it["u1"])), ("conical_accent", lambda it: (1.0 / (it["d_boundary"] + 2.0)) * (0.4 + it["u2"]))]:
        cand = sorted([it for it in items if it["type"] == "broadleaf_round"], key=key, reverse=True)
        for it in cand[:quota[typ]]: it["type"] = typ
    items.sort(key=lambda it: (-it["y"], it["x"]))
    rng_attr = np.random.default_rng(20261227 if cn == "南校区" else 20261228)
    for i, it in enumerate(items, 1):
        typ = it["type"]; pr = PROTOTYPES[typ]
        h = float(rng_attr.uniform(*pr["height_m_range"])); cr = float(rng_attr.uniform(*pr["canopy_radius_m_range"])); tr = float(rng_attr.uniform(*pr["trunk_radius_m_range"]))
        lon, lat = inv(it["x"], it["y"])
        if typ == "small_ornamental": zone = "建筑周边/庭院小乔木"
        elif typ == "conical_accent": zone = "边界林带/景观节点"
        else:
            if cn == "北校区" and it["y"] < 80: zone = "北校区南部绿地意向区"
            elif it["d_boundary"] < 14: zone = "边界绿带"
            else: zone = "内部庭院/绿斑"
        veg_points.append({"id": f"{prefix}-{i:03d}", "campus": cn, "prototype": typ,
                           "local_m": [r(it["x"], 1), r(it["y"], 1)], "lon": r(lon, 7), "lat": r(lat, 7),
                           "height_m": r(h, 1), "canopy_radius_m": r(cr, 1), "trunk_radius_m": r(tr, 2),
                           "zone": zone, "procedural_candidate": True,
                           "clearance_to_nearest_building_m": r(it["d_build"], 1),
                           "distance_to_campus_boundary_m": r(it["d_boundary"], 1)})

# QA: road clearance
inside_roads = [rd for rd in roads_out if rd["inside_campus"]]
def min_road_edge_clearance(p):
    best = 1e9
    for rd in inside_roads:
        pts = rd["centerline_local_m"]; hw = rd["width_m"] / 2.0
        d = min(dist_point_segment(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1)) - hw
        if d < best: best = d
    return best
veg_qa = []
for v in veg_points:
    p = tuple(v["local_m"])
    v["clearance_to_road_edge_m"] = r(min_road_edge_clearance(p), 1)
    ring = POLYS[v["campus"]]
    assert pip(p, ring), v["id"]
    veg_qa.append((v["clearance_to_nearest_building_m"], v["distance_to_campus_boundary_m"], v["clearance_to_road_edge_m"]))
veg_counts = {}
for v in veg_points:
    k = (v["campus"], v["prototype"]); veg_counts[k] = veg_counts.get(k, 0) + 1
tri_est = sum(PROTOTYPES[v["prototype"]]["tri_estimate_each"] for v in veg_points)
vegetation_plan = {
    "ground_truth": False,
    "disclaimer": "所有 vegetation_points 为程序化候选，不是实测树木；树种命名为低模原型意向，不代表校园实际树种调查。",
    "algorithm": "确定性加权随机采样（numpy seed 20261224/20261225）+ 7.0 m 最小间距拒绝采样；先用 1 m 栅格避让区筛选，再按建筑/边界邻近度分配3种原型。",
    "max_total_trees": 240,
    "target_counts": TARGETS,
    "generated_counts": {"total": len(veg_points), "by_campus": {cn: sum(1 for v in veg_points if v["campus"] == cn) for cn in TARGETS},
                         "by_prototype": {p_: sum(1 for v in veg_points if v["prototype"] == p_) for p_ in PROTOTYPES}},
    "min_spacing_m": TARGET_SPACING_M,
    "exclusion_rules": {
        "campus_boundary": "仅保留多边形内侧 ≥3 m（1m栅格MinFilter近似）",
        "buildings": "全部 OSM 建筑轮廓外扩 ≥3 m（含校界外邻近建筑，保守）",
        "roads": "全部 OSM 道路中心线按名义路幅半宽 +约1.5 m 净距排除（1 m栅格取整；矢量复核最小边净距1.0 m）；校外城市道路一并回避",
        "sports": "15片校内 pitch 多边形外扩 ≥2 m；田径场内场不种树",
        "plaza": "树人广场占位椭圆 r≈24 m 排除（示意）",
        "entrances": "EN-01～EN-05 候选门址 r=10 m 净空排除（示意）",
        "water": "校内无水体，无需避让；校外水系被校界排除",
        "steps_parking": "无已映射校内台阶/停车位数据，未专门避让；若Agent E添加示意台阶/车位请手工避让"
    },
    "density_zones": [
        {"name": "北校区南部林荫绿地区（y<80 m）", "weight": 2.2, "basis": "卫星影像可见连续树冠；官方图校园南侧绿化示意"},
        {"name": "北校区中部过渡带（80≤y<140 m）", "weight": 1.35, "basis": "体育馆/球场与建筑间剩余空地，适度点缀"},
        {"name": "北校区东南绿地补点", "weight": "base×1.25", "basis": "田径场以南至东南边界的空余绿斑"},
        {"name": "南校区图书馆前院/教学组团周边", "weight": 1.25, "basis": "官方图显示中轴庭院与步行空间，仅建筑外空地少量点缀，广场硬质区已排除"},
        {"name": "其余可用空地", "weight": 1.0, "basis": "均匀稀疏补点，避免贴路贴楼"},
        {"name": "南校区最南侧近树人街", "weight": 0.85, "basis": "入口与教学前区以硬质为主，降低密度"}
    ],
    "prototype_assignment": {
        "broadleaf_round": "默认；内部绿斑、路侧绿地、北校区南部绿地大片使用",
        "small_ornamental": "建筑邻近度评分前30点/校区；用于建筑周边、庭院，不遮入口",
        "conical_accent": "距边界邻近度评分前18点/校区（且未入选small者）；用于边界林带、景观节点，可作季相变体"
    },
    "prototypes": PROTOTYPES,
    "estimated_triangle_budget": {"per_tree_max": 320, "total_estimate": tri_est, "note": "低模估算（含树干+树冠）；Agent E可按性能预算整体缩减数量或LOD，不得超240株。"},
    "qa": {
        "all_points_inside_own_polygon": True,
        "available_1m_cells_before_sampling": {k: int(v.sum()) for k, v in available.items()},
        "min_clearance_to_building_m": r(min(q[0] for q in veg_qa), 1),
        "min_distance_to_boundary_m": r(min(q[1] for q in veg_qa), 1),
        "min_clearance_to_inside_road_edge_m": r(min(q[2] for q in veg_qa), 1),
        "note": "净距由矢量几何计算（建筑/边界/校内道路）；栅格避让精度约±1 m。"
    },
    "counts": {f"{k[0]}|{k[1]}": v for k, v in sorted(veg_counts.items())}
}

# 误标/不采用的 OSM way
excluded_osm_ways = [
 {"osm_way_id": 833470431, "source_file": "osm_campus_ways.json", "length_m": 246.9,
  "tags": cm[833470431]["tags"], "local_bbox_m": [-134.0, -959.6, 35.5, -780.7],
  "decision": "不纳入 roads，也不作为城市道路或校门依据。",
  "reason": "位于南北校区以南约400 m（本地 y≈-781…-960），不在任何校园多边形；tags 自相矛盾（highway=primary、name=树人学院、name:zh=绍兴路、lanes=2、cycleway=lane、oneway=yes、source=survey），无地图/官方资料互证，疑似误标/过时数据。缺证故排除，并在notes.md记录待核。"}
]

# ----------------------------------------------------------------------------
# 汇总 & 写出
# ----------------------------------------------------------------------------
site_features = {
    "schema_version": "hz-site-v1",
    "generated_date": ACCESS_DATE,
    "agent": "Agent D（地形、道路与景观数据）",
    "scope": "浙江树人学院杭州拱宸桥校区（南校区+北校区 OSM 多边形及其紧邻校外语境）；严禁且未使用绍兴杨汛桥校区任何数据。",
    "disclaimer": "资料复原示意（非测绘）。OSM 众包几何 + 官方文字/示意图校核；道路宽度、广场范围、树点为名义估算/程序化示意。",
    "crs": {"geographic": "WGS84 (EPSG:4326), [lon, lat] in decimal degrees", "projected_local": "local tangent-plane East-North-Up (meters); +X east, +Y north, +Z up", "origin_lon": LON0, "origin_lat": LAT0, "x_formula": "(lon-origin_lon)*111320*cos(radians(origin_lat))", "y_formula": "(lat-origin_lat)*110540", "units": "m", "ground_z_m": 0.0, "note": "与Agent E / Lead统一原点及公式一致；origin为两校区OSM多边形合并包围盒中心，非实测控制点。"},
    "origin": {"lon": LON0, "lat": LAT0, "definition": "南校区 W331503475 与北校区 W331503477 两个 OSM 闭合多边形合并包围盒的几何中心；非实测控制点。", "formula_x": "x=(lon-origin_lon)*111320*cos(radians(origin_lat))", "formula_y": "y=(lat-origin_lat)*110540", "units": "m", "axes": "+X东 +Y北 +Z上", "origin_local_bbox_m": [-367.7, -380.2, 367.7, 379.6]},
    "sources": sources,
    "boundaries": boundaries,
    "terrain": terrain,
    "roads": roads_out,
    "road_stats": road_stats,
    "bicycle": bicycle_info,
    "entrances": entrances,
    "unconfirmed_gates": unconfirmed_gates,
    "sports": sports,
    "sports_stats": sports_stats,
    "excluded_sports_outside_campus": excluded_sports,
    "pois": pois,
    "life_map_facility_clues": life_map_facility_clues,
    "water": water,
    "water_notes": water_notes,
    "external_water_context": external_water,
    "green": green,
    "plazas": plazas,
    "plaza_candidates_unverified": plaza_candidates_unverified,
    "landmark_entry_clues": landmark_entry_clues,
    "steps": steps,
    "walls_fences": walls_fences,
    "parking": parking,
    "vegetation_plan": vegetation_plan,
    "vegetation_points": veg_points,
    "excluded_or_suspect_osm_ways": excluded_osm_ways
}
# numpy types safety: convert nested via json default
def default(o):
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return float(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    raise TypeError(str(type(o)))
out_json = os.path.join(OUTDIR, "site_features.json")
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(site_features, f, ensure_ascii=False, indent=1, default=default)
print("WROTE", out_json, os.path.getsize(out_json), "bytes")
print("ROADS total/inside/outside:", len(roads_out), road_stats["inside_campus_count"], road_stats["outside_campus_count"])
print("INSIDE BY KIND:", json.dumps(road_stats["inside_by_kind"], ensure_ascii=False))
print("INSIDE BY CLASS:", json.dumps(road_stats["inside_by_road_class"], ensure_ascii=False))
print("NAMED CITY:", json.dumps(named_city, ensure_ascii=False))
print("SPORTS:", len(sports), sports_stats)
print("POIS:", len(pois))
print("VEG counts:", json.dumps(vegetation_plan["generated_counts"], ensure_ascii=False), json.dumps(vegetation_plan["counts"], ensure_ascii=False))
print("VEG QA:", json.dumps(vegetation_plan["qa"], ensure_ascii=False))
print("WATER inside:", len(water_inside), "external:", len(external_water), [(w['osm_way_id'], w['name']) for w in external_water])
print("GATES:", [(g['id'], g['name'], g['local_m'], g['lon'], g['lat']) for g in entrances])
print("BOUNDS:", {k: {kk: v[kk] for kk in ('area_m2','perimeter_m')} for k, v in boundaries.items()})
