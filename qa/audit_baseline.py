# -*- coding: utf-8 -*-
"""Agent G 独立质检 · 阶段1基线审查（只读 data/，只写 qa/）
独立重算：坐标转换、面积、周长、质心、朝向、拓扑；对照 OSM 原始数据与 name_mapping。
用法: python qa/audit_baseline.py
"""
import json, csv, math, sys, os, datetime, collections, itertools, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa")
def load(p):
    with open(os.path.join(ROOT, p), encoding="utf-8-sig") as f:
        return json.load(f)

B = load("data/buildings.json")
G = load("data/campus_geography.json")
M = load("data/name_mapping.json")
RAW = load("osm_buildings.json")
EXCL = load("data/raw/building_exclusions.json")

LON0 = B["origin"]["lon"]; LAT0 = B["origin"]["lat"]
def to_local(lon, lat):
    return ((lon - LON0) * 111320 * math.cos(math.radians(LAT0)), (lat - LAT0) * 110540)
def ring_area(poly):
    s = 0.0
    for i in range(len(poly) - 1):
        x1, y1 = poly[i][:2]; x2, y2 = poly[i + 1][:2]
        s += x1 * y2 - x2 * y1
    return s / 2.0
def ring_perim(poly):
    return sum(math.hypot(poly[i + 1][0] - poly[i][0], poly[i + 1][1] - poly[i][1]) for i in range(len(poly) - 1))
def ring_centroid(poly):
    a = 0.0; cx = 0.0; cy = 0.0
    for i in range(len(poly) - 1):
        x1, y1 = poly[i][:2]; x2, y2 = poly[i + 1][:2]
        cr = x1 * y2 - x2 * y1
        a += cr; cx += (x1 + x2) * cr; cy += (y1 + y2) * cr
    a *= 0.5
    return cx / (6 * a), cy / (6 * a)
def point_in_poly(x, y, poly):
    inside = False
    n = len(poly) - 1
    for i in range(n):
        x1, y1 = poly[i][:2]; x2, y2 = poly[i + 1][:2]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xi: inside = not inside
    return inside
def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
def _onseg(a, b, c):
    return min(a[0], b[0]) <= c[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= c[1] <= max(a[1], b[1])
def seg_intersect(a, b, c, d):
    o1 = _orient(a, b, c); o2 = _orient(a, b, d); o3 = _orient(c, d, a); o4 = _orient(c, d, b)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0): return True
    if abs(o1) < 1e-12 and _onseg(a, b, c): return True
    if abs(o2) < 1e-12 and _onseg(a, b, d): return True
    if abs(o3) < 1e-12 and _onseg(c, d, a): return True
    if abs(o4) < 1e-12 and _onseg(c, d, b): return True
    return False
def ring_self_intersect(poly):
    n = len(poly) - 1; hits = []
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1: continue
            if seg_intersect(poly[i], poly[i + 1], poly[j], poly[j + 1]): hits.append((i, j))
    return hits
def finite(v):
    try:
        return math.isfinite(float(v))
    except Exception:
        return False

def rect_overlap_area(a, b):
    w = min(a["max_x"], b["max_x"]) - max(a["min_x"], b["min_x"])
    h = min(a["max_y"], b["max_y"]) - max(a["min_y"], b["min_y"])
    return max(0.0, w) * max(0.0, h)

findings = []
def add(level, area, msg, subject=None, evidence=None):
    findings.append({"level": level, "area": area, "subject": subject, "message": msg, "evidence": evidence})

stats = {}
bs = B["buildings"]
bm = {x["id"]: x for x in bs}
stats["count_declared"] = B["count"]; stats["count_actual"] = len(bs)
ids = [x["id"] for x in bs]
stats["unique_ids"] = len(set(ids))
if len(set(ids)) != len(ids): add("阻断", "建筑ID", "buildings.json 存在重复 ID")
if B["count"] != len(bs): add("阻断", "建筑ID", f"count 声明 {B['count']} != 实际 {len(bs)}")

# --- schema required fields
required = ["id","name","name_status","category","campus","zone","footprint","centroid","area_m2","levels","height_m","evidence","sources","clues","notes","status","floor_height_logic"]
missing_fields = collections.Counter()
for x in bs:
    for k in required:
        if k not in x: missing_fields[k] += 1
if missing_fields: add("重要", "schema字段", f"buildings.json 缺 schema 必填字段: {dict(missing_fields)}")
ev_keys = ["name","footprint","levels","height","facade"]
bad_ev = []
for x in bs:
    for k in ev_keys:
        if k not in x.get("evidence", {}): bad_ev.append((x["id"], k, "missing"))
        elif x["evidence"][k] not in ("A","B","C","D",None): bad_ev.append((x["id"], k, x["evidence"][k]))
if bad_ev: add("重要", "证据等级", f"buildings.json evidence 异常: {bad_ev[:10]}")

# --- per building geometry checks
max_origin_err = 0.0; max_area_err = 0.0; max_cent_err = 0.0; max_bbox_err = 0.0; max_perim_err = 0.0
issues = collections.defaultdict(list)
campuses = {c["name"]: c for c in G["campuses"]}
campus_polys = {name: [tuple(p) for p in c["polygon_wgs84"]] for name, c in campuses.items()}
campus_local = {name: c["polygon_local_m"] for name, c in campuses.items()}
# some geo files store polygon under other keys
if not campus_polys.get("南校区"):
    for c in G["campuses"]:
        for k in ("polygon_wgs84", "footprint_wgs84", "ring_wgs84"):
            if k in c and c[k]: campus_polys[c["name"]] = [tuple(p) for p in c[k]]; break

for x in bs:
    bid = x["id"]
    fp = x["footprint"]
    if not all(len(p) >= 2 and finite(p[0]) and finite(p[1]) for p in fp): issues["nonfinite"].append(bid); continue
    if fp[0] != fp[-1]: issues["not_closed"].append(bid)
    if len(fp) < 4: issues["too_few_vertices"].append(bid)
    lonlat = [(p[0], p[1]) for p in fp]
    local = [to_local(lon, lat) for lon, lat in lonlat]
    a = abs(ring_area(local))
    # stored area
    ae = abs(a - x["area_m2"]); max_area_err = max(max_area_err, ae)
    if ae > max(0.05, 0.0005 * a): issues["area_mismatch"].append((bid, round(a, 3), x["area_m2"]))
    # stored local polygon vs recomputed (vertex-wise)
    fl = x.get("footprint_local_m") or x.get("local_polygon")
    if fl:
        if len(fl) != len(local): issues["local_len"].append(bid)
        else:
            d = max(math.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(fl, local)); max_origin_err = max(max_origin_err, d)
            if d > 0.02: issues["local_conversion_mismatch"].append((bid, round(d, 4)))
    else: issues["no_local_polygon"].append(bid)
    # orientation in local metric
    sgn = ring_area([(p[0], p[1]) for p in (fl or local)])
    if sgn <= 0: issues["not_ccw"].append(bid)
    if x.get("orientation") not in ("ccw", "CCW"): issues["orientation_label"].append((bid, x.get("orientation")))
    if x.get("ring_closed") is not True: issues["ring_closed_flag"].append(bid)
    # centroid
    cx, cy = ring_centroid(local)
    c = to_local(*x["centroid"])
    ce = math.hypot(cx - c[0], cy - c[1]); max_cent_err = max(max_cent_err, ce)
    if ce > 0.05: issues["centroid_mismatch"].append((bid, round(ce, 4)))
    sc = x.get("centroid_local_m") or x.get("local_centroid")
    if sc and math.hypot(sc[0] - c[0], sc[1] - c[1]) > 0.05: issues["centroid_local_mismatch"].append(bid)
    # bbox
    bb = x.get("bbox_local_m")
    if bb:
        calc = (min(p[0] for p in local), min(p[1] for p in local), max(p[0] for p in local), max(p[1] for p in local))
        be = max(abs(bb["min_x"] - calc[0]), abs(bb["min_y"] - calc[1]), abs(bb["max_x"] - calc[2]), abs(bb["max_y"] - calc[3]))
        max_bbox_err = max(max_bbox_err, be)
        if be > 0.05: issues["bbox_mismatch"].append((bid, round(be, 4)))
    else: issues["no_bbox"].append(bid)
    # perimeter
    pe = abs(ring_perim(local) - x.get("perimeter_m", 0)); max_perim_err = max(max_perim_err, pe)
    if pe > 0.05: issues["perimeter_mismatch"].append((bid, round(pe, 4)))
    # self intersection
    si = ring_self_intersect([(p[0], p[1]) for p in local])
    if si: issues["self_intersect"].append((bid, si[:3]))
    # vertex_count field
    if x.get("vertex_count") not in (None, len(fp) - 1, len(fp)): issues["vertex_count_field"].append((bid, x.get("vertex_count"), len(fp)))
    # campus membership
    cp = campus_polys.get(x["campus"])
    if cp:
        inside = point_in_poly(*x["centroid"], cp)
        if not inside: issues["centroid_outside_campus"].append(bid)
        prefix = "HZ-S-" if x["campus"] == "南校区" else "HZ-N-" if x["campus"] == "北校区" else "?"
        if not bid.startswith(prefix): issues["campus_id_prefix"].append((bid, x["campus"]))
    else: issues["campus_polygon_missing"].append(x["campus"])
stats["geometry"] = {"max_origin_err_m": round(max_origin_err, 6), "max_area_err_m2": round(max_area_err, 4), "max_centroid_err_m": round(max_cent_err, 6),
                     "max_bbox_err_m": round(max_bbox_err, 6), "max_perimeter_err_m": round(max_perim_err, 6)}
stats["geometry_issues"] = {k: (len(v), v[:6]) for k, v in issues.items()}
for k, v in issues.items():
    add("阻断" if k in ("nonfinite","not_closed","area_mismatch","not_ccw","centroid_mismatch","centroid_outside_campus","self_intersect","campus_id_prefix") else "重要",
        "基线几何", f"{k}: {len(v)} 例", evidence=v[:8])

# --- counts by campus / numbering continuity / sort rule
counts = collections.Counter(x["campus"] for x in bs)
stats["counts_by_campus"] = dict(counts)
if dict(counts) != {k: v for k, v in B.get("counts_by_campus", {}).items()}: add("重要", "建筑ID", f"counts_by_campus 声明 {B.get('counts_by_campus')} != 实算 {dict(counts)}")
for camp, pre in (("南校区", "HZ-S-"), ("北校区", "HZ-N-")):
    nums = sorted(int(i.split("-")[-1]) for i in ids if i.startswith(pre))
    exp = list(range(1, len(nums) + 1))
    if nums != exp: add("重要", "建筑ID", f"{camp} 编号不连续: {nums}")
# sort rule check: lat desc then lon asc
for camp in ("南校区", "北校区"):
    seq = [x for x in sorted(bs, key=lambda b: int(b["id"].split("-")[-1])) if x["campus"] == camp]
    ok = all((seq[i]["centroid"][1] > seq[i+1]["centroid"][1]) or (abs(seq[i]["centroid"][1] - seq[i+1]["centroid"][1]) < 1e-12 and seq[i]["centroid"][0] <= seq[i+1]["centroid"][0]) for i in range(len(seq) - 1))
    stats.setdefault("sort_rule_ok", {})[camp] = ok
    if not ok: add("次要", "编号排序", f"{camp} 编号顺序不符合声明排序规则(纬度降序/经度升序)", evidence=[(x["id"], x["centroid"]) for x in seq[:8]])

# --- overlaps between buildings (bbox prefilter + point-in-poly / edge intersect)
ov = []
for a, b in itertools.combinations(bs, 2):
    if rect_overlap_area(a["bbox_local_m"], b["bbox_local_m"]) <= 0.01: continue
    pa = [tuple(p) for p in a["footprint_local_m"]] ; pb = [tuple(p) for p in b["footprint_local_m"]]
    hit = False
    for p in pa[:-1]:
        if point_in_poly(p[0], p[1], pb): hit = True; break
    if not hit:
        for p in pb[:-1]:
            if point_in_poly(p[0], p[1], pa): hit = True; break
    if not hit:
        for i in range(len(pa) - 1):
            for j in range(len(pb) - 1):
                if seg_intersect(pa[i], pa[i+1], pb[j], pb[j+1]): hit = True; break
            if hit: break
    if hit: ov.append((a["id"], b["id"]))
stats["polygon_overlap_pairs"] = ov
ov_detail = []
try:
    from shapely.geometry import Polygon as _SP
    for a, b in ov:
        pa = _SP(bm[a]["footprint_local_m"]); pb = _SP(bm[b]["footprint_local_m"])
        inter = pa.intersection(pb)
        ov_detail.append({"a": a, "b": b, "overlap_m2": round(inter.area, 2), "pct_of_smaller": round(100 * inter.area / min(pa.area, pb.area), 2), "bounds": [round(v, 1) for v in inter.bounds]})
    stats["polygon_overlap_detail"] = ov_detail
    stats["polygon_valid_all"] = all(_SP(x["footprint_local_m"]).is_valid for x in bs)
except Exception as ex:
    stats["polygon_overlap_detail"] = f"shapely unavailable: {ex}"
if ov:
    small = [d for d in ov_detail if isinstance(d, dict) and d["pct_of_smaller"] < 1.0]
    add("重要" if any(d["pct_of_smaller"] >= 1.0 for d in ov_detail if isinstance(d, dict)) else "次要", "基线几何", f"建筑轮廓互相重叠/相交 {len(ov)} 对（多为教学主楼连体/共用墙，需确认无异常穿插）", evidence=ov_detail[:10])

# --- compare with raw OSM
raw_ways = {}
def walk(node):
    if isinstance(node, dict):
        if node.get("type") == "way" and "id" in node: raw_ways[node["id"]] = node
        for v in node.values(): walk(v)
    elif isinstance(node, list):
        for v in node: walk(v)
walk(RAW)
raw_ids = {w["id"] for w in raw_ways.values()}
stats["raw_way_count"] = len(raw_ids)
miss_raw = []
tag_diff = []
for x in bs:
    wid = x.get("osm_way_id") or x.get("way_id")
    if wid not in raw_ids: miss_raw.append((x["id"], wid)); continue
    rt = raw_ways[wid].get("tags", {})
    if x.get("osm_tags") and rt != x["osm_tags"]: tag_diff.append((x["id"], rt, x["osm_tags"]))
if miss_raw: add("阻断", "基线来源", f"buildings.json 中 OSM way 在原始 osm_buildings.json 找不到: {miss_raw[:10]}")
if tag_diff: add("次要", "基线来源", f"osm_tags 与原始数据不一致 {len(tag_diff)} 例", evidence=tag_diff[:5])
# raw footprint geometry compare
fp_diff = []
for x in bs:
    wid = x.get("osm_way_id")
    if wid not in raw_ids: continue
    w = raw_ways[wid]
    # try find geometry coordinates
    coords = None
    for k in ("geometry", "coords", "coordinates", "polygon"):
        if isinstance(w.get(k), list) and w[k]: coords = w[k]; break
    if coords and isinstance(coords[0], (list, tuple)) and len(coords[0]) >= 2 and isinstance(coords[0][0], (int, float)):
        rl = [(c[0], c[1]) for c in coords]
        bl = [(p[0], p[1]) for p in x["footprint"]]
        # normalize closed
        if rl[0] != rl[-1]: rl.append(rl[0])
        if len(rl) != len(bl) or max(math.hypot(a[0]-b[0], a[1]-b[1]) for a, b in zip(rl, bl)) > 1e-7:
            fp_diff.append((x["id"], len(rl), len(bl)))
stats["raw_footprint_diff"] = fp_diff[:10]; stats["raw_footprint_diff_n"] = len(fp_diff)
if fp_diff: add("重要", "基线来源", f"buildings.json 轮廓与原始 OSM 折线不一致 {len(fp_diff)} 例", evidence=fp_diff[:8])
# exclusions accounting
excl_ways = set()
if isinstance(EXCL, dict):
    def exwalk(n):
        if isinstance(n, dict):
            if "osm_way_id" in n or "way_id" in n or "id" in n:
                if str(n.get("osm_type","")).lower() in ("way","") and (n.get("osm_way_id") or n.get("way_id")):
                    excl_ways.add(n.get("osm_way_id") or n.get("way_id"))
            for v in n.values(): exwalk(v)
        elif isinstance(n, list):
            for v in n: exwalk(v)
    exwalk(EXCL)
stats["exclusions_way_ids"] = len(excl_ways)
acc_raw = {x.get("osm_way_id") for x in bs}
overlap_acc_excl = acc_raw & excl_ways
stats["accepted_in_exclusions"] = len(overlap_acc_excl)
if overlap_acc_excl: add("重要", "基线来源", f"已入库建筑同时出现在排除表: {sorted(overlap_acc_excl)[:10]}")
stats["raw_unaccounted"] = len(raw_ids - acc_raw - excl_ways)
if raw_ids - acc_raw - excl_ways:
    add("次要", "基线来源", f"原始 OSM building ways 中 {len(raw_ids - acc_raw - excl_ways)} 条既未入库也不在排除表（需确认是否为校区外背景）", evidence=sorted(raw_ids - acc_raw - excl_ways)[:10])

# --- geography consistency
gb = G.get("buildings", [])
stats["geo_buildings_count"] = len(gb)
stats["geo_buildings_equal_json"] = (gb == bs)
if gb != bs: add("重要", "数据一致性", "campus_geography.json 的 buildings 与 data/buildings.json 不一致")
gs = G.get("stats", {})
stats["geo_stats"] = {k: gs.get(k) for k in ("building_count_total","building_count_north","building_count_south","building_footprint_sum_m2","building_footprint_mean_m2","building_footprint_median_m2","building_footprint_min_m2","building_footprint_max_m2")}
areas = sorted(x["area_m2"] for x in bs)
stats["recalc_area_sum"] = round(sum(areas), 2); stats["recalc_area_mean"] = round(sum(areas) / len(areas), 2); stats["recalc_area_median"] = round((areas[len(areas)//2 - 1] + areas[len(areas)//2]) / 2, 2)
if gs.get("building_footprint_sum_m2") is not None and abs(gs["building_footprint_sum_m2"] - sum(areas)) > 0.5:
    add("重要", "数据一致性", f"campus_geography stats 面积合计 {gs['building_footprint_sum_m2']} != 重算 {sum(areas):.2f}")
for name, c in campuses.items():
    poly = c.get("polygon_local_m") or []
    if poly:
        ca = abs(ring_area([(p[0], p[1]) for p in poly]))
        stats.setdefault("campus_area_recalc", {})[name] = round(ca, 1)
        if abs(ca - c.get("area_m2", 0)) > 1.0: add("重要", "数据一致性", f"{name} 边界面积声明 {c.get('area_m2')} != 重算 {ca:.1f}")
        if c.get("ring_closed") is not True: add("次要", "数据一致性", f"{name} 边界环未闭合标记")
stats["campus_declared"] = {name: {k: c.get(k) for k in ("area_m2","area_ha","perimeter_m","vertex_count","centroid_local_m","centroid","geometry_valid")} for name, c in campuses.items()}
stats["origin"] = {"lon": LON0, "lat": LAT0, "geo_origin_lon": G.get("origin_lon"), "geo_origin_lat": G.get("origin_lat")}
if abs(G.get("origin_lon", 0) - LON0) > 1e-12 or abs(G.get("origin_lat", 0) - LAT0) > 1e-12:
    add("重要", "坐标基准", "campus_geography origin 与 buildings.json origin 不一致")
stats["bbox_wgs84_all"] = G.get("bbox_wgs84_all")
# overall bbox from buildings + campuses
allpts = [p for x in bs for p in x["footprint"]]
stats["buildings_bbox"] = {"min_lon": min(p[0] for p in allpts), "min_lat": min(p[1] for p in allpts), "max_lon": max(p[0] for p in allpts), "max_lat": max(p[1] for p in allpts)}

# --- CSV
csvp = os.path.join(ROOT, "data/buildings.csv")
with open(csvp, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
stats["csv_rows"] = len(rows); stats["csv_cols"] = list(rows[0].keys()) if rows else []
if len(rows) != len(bs): add("重要", "数据一致性", f"buildings.csv 行数 {len(rows)} != {len(bs)}")
idcol = next((c for c in (rows[0].keys() if rows else []) if c.lower() in ("id", "编号", "建筑id")), None)
if idcol:
    cids = [r[idcol] for r in rows]
    if set(cids) != set(ids) or len(set(cids)) != len(cids): add("重要", "数据一致性", "buildings.csv 与 buildings.json ID 集合不一致或有重复", evidence=list(set(ids) ^ set(cids))[:10])
stats["csv_id_col"] = idcol

# --- name_mapping
mb = M.get("buildings", {})
stats["nm_count"] = len(mb)
stats["nm_ids_missing_in_buildings"] = sorted(set(mb) - set(ids)); stats["nm_ids_missing_in_nm"] = sorted(set(ids) - set(mb))
if stats["nm_ids_missing_in_buildings"] or stats["nm_ids_missing_in_nm"]:
    add("阻断", "名称映射", f"name_mapping 与 buildings ID 双向不一致: 多 {stats['nm_ids_missing_in_buildings']} 缺 {stats['nm_ids_missing_in_nm']}")
schema_cats = {"教学楼","图书馆","行政楼","实验楼","宿舍","食堂","体育","公共","附属","其他"}
schema_name_status = {"已核实","公开介绍","地图线索","待核实"}
cat_counter = collections.Counter(); ns_counter = collections.Counter(); ev_counter = collections.defaultdict(collections.Counter)
bad_ev2 = []; bad_h = []
for bid, e in mb.items():
    if e.get("id") != bid: add("重要", "名称映射", f"name_mapping[{bid}].id={e.get('id')} 不一致")
    cat_counter[e.get("category")] += 1; ns_counter[e.get("name_status")] += 1
    for k in ("name","footprint","levels","height","facade"):
        ev_counter[k][e.get("evidence", {}).get(k)] += 1
        if e.get("evidence", {}).get(k) not in ("A","B","C","D"): bad_ev2.append((bid, k, e.get("evidence", {}).get(k)))
    lv = e.get("levels"); h = e.get("height_m")
    if not isinstance(lv, int) or lv <= 0: bad_h.append((bid, "levels", lv))
    if not (isinstance(h, (int, float)) and 3 <= h <= 120): bad_h.append((bid, "height_m", h))
    elif isinstance(lv, int) and lv > 0:
        per = h / lv
        if not (2.8 <= per <= 5.5): bad_h.append((bid, "height/levels", round(per, 2)))
    # name discipline: neutral names must be explicitly tagged
    nm = e.get("name", ""); st = e.get("name_status", "")
    if st == "待核实" and "待核" not in nm: add("次要", "命名纪律", f"{bid} name_status=待核实 但名称未带待核标记: {nm}")
    if st == "推定" and "推定" not in nm: add("次要", "命名纪律", f"{bid} name_status=推定 但名称未带推定标记: {nm}")
stats["nm_category_counter"] = dict(cat_counter); stats["nm_name_status_counter"] = dict(ns_counter)
stats["nm_evidence_counter"] = {k: dict(v) for k, v in ev_counter.items()}
stats["nm_off_schema_categories"] = sorted(set(cat_counter) - schema_cats)
stats["nm_off_schema_name_status"] = sorted(set(ns_counter) - schema_name_status)
if stats["nm_off_schema_categories"]:
    catschema_bad = [bid for bid, e in mb.items() if e.get("category_schema") not in schema_cats]
    stats["category_schema_invalid"] = catschema_bad
    if catschema_bad:
        add("重要", "schema一致性", f"name_mapping.category 有 {sum(cat_counter[c] for c in stats['nm_off_schema_categories'])} 栋为扩展功能子类，且 category_schema 缺失/非法 {len(catschema_bad)} 栋: {catschema_bad[:8]}", evidence=dict(cat_counter))
    else:
        add("次要", "schema一致性", f"name_mapping.category 有 {sum(cat_counter[c] for c in stats['nm_off_schema_categories'])} 栋使用扩展功能子类（schema §4 之外）: {stats['nm_off_schema_categories']}；已用 category_schema 映射回 schema 枚举（48/48 合法），需确认 GLB/meta/UI 一致采用", evidence=dict(cat_counter))
if stats["nm_off_schema_name_status"]:
    add("次要", "schema一致性", f"name_mapping.name_status 取值超出 schema §4 枚举(已核实/公开介绍/地图线索/待核实): {stats['nm_off_schema_name_status']}", evidence=dict(ns_counter))
if bad_ev2: add("重要", "名称映射", f"name_mapping evidence 非法值 {len(bad_ev2)}", evidence=bad_ev2[:10])
if bad_h: add("次要", "名称映射", f"name_mapping 层数/高度/层高比异常 {len(bad_h)}", evidence=bad_h[:12])
# sources referenced
src_ref = collections.Counter()
for e in mb.values():
    for s in e.get("sources", []): src_ref[s] += 1
stats["nm_source_refs"] = dict(src_ref)
src_file = os.path.join(ROOT, "research/official/sources.json")
if os.path.exists(src_file):
    try:
        _s = json.load(open(src_file, encoding="utf-8")); _sids = {x["sid"] for x in (_s.get("sources", _s) if isinstance(_s, dict) else _s)}
        unresolved = sorted(set(src_ref) - _sids); stats["nm_unresolved_sources"] = unresolved
        if unresolved: add("次要", "证据链", f"name_mapping.sources 含 sources.json 未定义的来源 ID: {unresolved}（需在文档/来源表说明其为 OSM 开放数据或补齐条目）")
    except Exception as ex:
        stats["sources_parse_error"] = str(ex)
odd_cat = [(bid, e.get("category"), e.get("category_schema")) for bid, e in mb.items() if (e.get("category") == "生活服务" and e.get("category_schema") == "食堂") or (e.get("category") == "教学楼" and e.get("category_schema") == "其他")]
stats["category_schema_semantic_odd"] = odd_cat
if odd_cat: add("次要", "schema一致性", f"category_schema 语义存疑 {len(odd_cat)} 栋（教学主楼→其他、生活服务→食堂），若用于 UI 筛选/统计会误导", odd_cat[:8])
# category consistency: buildings.json baseline categories vs mapping categories
base_cat = {x["id"]: x["category"] for x in bs}
diff_cat = [(bid, base_cat.get(bid), e.get("category")) for bid, e in mb.items() if base_cat.get(bid) != e.get("category")]
stats["baseline_vs_mapping_category_diff"] = len(diff_cat)
# heights & levels summary
hs = [e["height_m"] for e in mb.values() if isinstance(e.get("height_m"), (int, float))]
stats["nm_height_range"] = [min(hs), max(hs)] if hs else None
stats["nm_levels_dist"] = dict(sorted(collections.Counter(e.get("levels") for e in mb.values()).items(), key=lambda kv: (kv[0] is None, kv[0])))
# duplicated names
name_cnt = collections.Counter(e.get("name") for e in mb.values())
dup_names = {k: v for k, v in name_cnt.items() if v > 1}
stats["nm_duplicate_names"] = dup_names
if dup_names: add("次要", "命名纪律", f"name_mapping 名称重复: {dup_names}")

# --- Lead 指定的 way_id↔名称 锚点核对（防止错位）
ANCHORS = {
    "HZ-S-10": (524374113, "树人礼堂"), "HZ-S-20": (524374069, "图信中心"), "HZ-S-31": (524345449, "A1"),
    "HZ-S-32": (524345448, "A2"), "HZ-S-13": (524374092, "树人之家"), "HZ-N-05": (524383324, "体育馆"),
}
bm = {x["id"]: x for x in bs}
anchor_res = []
for bid, (wid, kw) in ANCHORS.items():
    ok_w = bm.get(bid, {}).get("osm_way_id") == wid
    ok_n = kw in mb.get(bid, {}).get("name", "")
    anchor_res.append({"id": bid, "way_expected": wid, "way_actual": bm.get(bid, {}).get("osm_way_id"), "name": mb.get(bid, {}).get("name"), "ok": ok_w and ok_n})
    if not (ok_w and ok_n): add("阻断", "名称-几何对齐", f"{bid} 锚点不符: 期望 way {wid} + 名称含'{kw}'，实际 way {bm.get(bid,{}).get('osm_way_id')} / {mb.get(bid,{}).get('name')}")
stats["anchor_checks"] = anchor_res
# A1/A2/A3/A4/B1/B2 东西位置关系（局部 x 越大越东）
pos = {bid: bm[bid]["centroid_local_m"] for bid in ("HZ-S-31","HZ-S-32","HZ-S-28","HZ-S-27","HZ-S-26","HZ-S-25")}
stats["teaching_block_centroids"] = pos
# 中性名内嵌序号与稳定 ID 不一致（改名后遗留）与方位词粗检
num_mismatch = []
for bid, e in mb.items():
    mm = re.search(r"(\d+)\s*（待核）", e.get("name", ""))
    if mm and e.get("name_status") == "待核实" and f"-{int(mm.group(1)):02d}" != bid[-3:]:
        num_mismatch.append((bid, e["name"]))
stats["neutral_name_number_mismatch"] = num_mismatch
if num_mismatch: add("次要", "命名纪律", f"中性名内嵌序号与稳定ID不一致 {len(num_mismatch)} 栋（改名重排遗留，建议改为无序号或按新ID重编）", evidence=num_mismatch)
zone_odd = []
for bid, e in mb.items():
    x, y = bm[bid]["centroid_local_m"]; nm = e.get("name", "")
    if nm.startswith("西区") and x > -60: zone_odd.append((bid, nm, x, y))
    if nm.startswith("东区") and x < 60: zone_odd.append((bid, nm, x, y))
    if nm.startswith("北侧") and y < -80: zone_odd.append((bid, nm, x, y))
stats["neutral_name_zone_odd"] = zone_odd
if zone_odd: add("次要", "命名纪律", f"中性名方位词与质心位置存疑 {len(zone_odd)} 栋（仅为描述性中性名，不主张正式楼名）", evidence=zone_odd)

# --- naming risk list (待核实声称的 name evidence B/C)
claim = [(bid, e["name"], e["name_status"], e["evidence"].get("name"), e.get("sources")) for bid, e in mb.items() if e.get("evidence", {}).get("name") in ("B","C")]
stats["named_claims"] = claim
# names of interest: compare against official evidence to be reviewed manually once sources.json exists
if not os.path.exists(os.path.join(ROOT, "research/official/sources.json")):
    add("重要", "证据链待补", "research/official/sources.json 尚未落盘：name_mapping 的 S03/S06/S07/S09-S14 等来源 ID 目前无法解析（阶段性）")
if not os.path.exists(os.path.join(ROOT, "research/imagery/observations.md")):
    add("重要", "证据链待补", "research/imagery/observations.md 尚未落盘（阶段性）")

# --- contamination quick scan over data/ and research top-level md/json (not _work to avoid downloaded raw noise)
BANNED = ["杨汛桥", "杨讯桥", " Yangxun", "Yangxunqiao", "贺田", "越湖", "茂林园", "百草园", "尚学园", "尚德园", "求实园", "江夏路", "柯桥区", "绍兴"]
scan = {}
NEG = ["不含", "不包含", "不是", "不得", "禁止", "严禁", "不采用", "不使用", "未使用", "不混", "不与", "隔离", "仅用", "仅限", "不作为", "未移用", "不能", "切勿", "不将", "未把", "排除", "而非", "≠", "不复制", "未复制", "不可", "不写", "不用", "未列", "不进入", "不纳入", "只研究", "不涉及", "无关", "不存在"]
for sub in ("data/buildings.json", "data/buildings.csv", "data/campus_geography.json", "data/name_mapping.json", "data/schema.md"):
    p = os.path.join(ROOT, sub)
    if not os.path.exists(p): continue
    txt = open(p, encoding="utf-8-sig").read()
    hits = {}
    for w in BANNED:
        for m in re.finditer(re.escape(w), txt):
            win = txt[max(0, m.start() - 46):m.end() + 46].replace("\n", " ")
            if w == "绍兴" and txt[m.start():m.start() + 3] == "绍兴路": continue   # 杭州真实道路“绍兴路”，非校区污染
            cls = "免责/排除语境" if any(n in win for n in NEG) else "实质性提及"
            hits.setdefault(w, []).append({"class": cls, "ctx": win[:110]})
    scan[sub] = {w: {"count": len(v), "substantive": sum(1 for h in v if h["class"] != "免责/排除语境")} for w, v in hits.items()}
    stats["contamination_scan_baseline"] = scan
    stats.setdefault("contamination_contexts", {})[sub] = {w: v[:2] for w, v in hits.items()}
    for w, v in hits.items():
        if any(h["class"] != "免责/排除语境" for h in v): add("阻断", "校区隔离", f"{sub} 出现非免责语境的禁区词 '{w}' × {sum(1 for h in v if h['class'] != '免责/排除语境')}", [h["ctx"] for h in v if h["class"] != "免责/排除语境"][:3])

out = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "stats": stats, "findings": findings}
with open(os.path.join(QA, "baseline_audit.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

L = {"阻断": 0, "重要": 0, "次要": 0}
for f in findings: L[f["level"]] = L.get(f["level"], 0) + 1
print("=== BASELINE AUDIT ===")
print("findings by level:", L)
for f in findings:
    print(f"[{f['level']}] {f['area']} :: {f['message']}" + (f" :: {str(f['evidence'])[:160]}" if f.get("evidence") is not None else ""))
print("--- key stats ---")
for k in ("count_actual","unique_ids","counts_by_campus","geometry","geometry_issues","sort_rule_ok","polygon_overlap_pairs","raw_way_count","exclusions_way_ids","accepted_in_exclusions","raw_unaccounted","geo_buildings_equal_json","geo_stats","recalc_area_sum","recalc_area_mean","recalc_area_median","campus_area_recalc","campus_declared","csv_rows","csv_cols"):
    print(k, "=", json.dumps(stats.get(k), ensure_ascii=False)[:600])
print("nm off-schema cats:", stats.get("nm_off_schema_categories"), "| off-schema name_status:", stats.get("nm_off_schema_name_status"))
print("named claims:", len(stats.get("named_claims", [])))
