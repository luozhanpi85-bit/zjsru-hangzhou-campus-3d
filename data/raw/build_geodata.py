# -*- coding: utf-8 -*-
"""
杭州拱宸桥校区（OSM: 浙江树人大学南/北校区）地理基线构建脚本
仅使用 data/raw/osm_*.json 中的杭州校区 OSM 数据，绝不引用杨汛桥数据。
运行：python data/raw/build_geodata.py
输出：data/buildings.json, data/buildings.csv, data/campus_geography.json,
      data/raw/building_exclusions.json
"""
from __future__ import annotations
import csv
import json
import math
import statistics
from datetime import datetime
from pathlib import Path

RAW = Path(__file__).resolve().parent
DATA = RAW.parent
ROOT = DATA.parent

ACCESS_DATE = "2026-12-24"
MIN_BUILDING_AREA_M2 = 20.0          # 合理面积下限（仅剔除极小噪声；校内最小 49.58 m²，无一触发）
DUP_CENTROID_M = 1.5                 # 重复判定：质心距离 < 1.5 m 且 面积比 > 0.97
DUP_AREA_RATIO = 0.97
SOUTH_WAY = 331503475
NORTH_WAY = 331503477
CAMPUS_META = {
    SOUTH_WAY: {"code": "S", "id": "HZ-S", "name": "南校区", "zh_short": "南"},
    NORTH_WAY: {"code": "N", "id": "HZ-N", "name": "北校区", "zh_short": "北"},
}


def load_raw(name: str) -> dict:
    with open(RAW / name, "r", encoding="utf-8") as f:
        return json.load(f)


def r2(x): return round(x + 0.0, 2)
def r3(x): return round(x + 0.0, 3)
def r8(x): return round(x + 0.0, 8)


# ----------------------------------------------------------------------------
# 1. 原始数据与校区边界
# ----------------------------------------------------------------------------
campus_raw = load_raw("osm_campus_ways.json")
buildings_raw = load_raw("osm_buildings.json")
roads_raw = load_raw("osm_roads.json")
landscape_raw = load_raw("osm_landscape.json")
amenities_raw = load_raw("osm_amenities.json")
named_raw = load_raw("osm_named.json")

campus_ways = {e["id"]: e for e in campus_raw["elements"] if e["id"] in (SOUTH_WAY, NORTH_WAY)}
assert set(campus_ways) == {SOUTH_WAY, NORTH_WAY}

# WGS84 总体包围盒中心作为局部切平面原点（schema.md 冻结公式）
_all_pts = [(p["lon"], p["lat"]) for e in campus_ways.values() for p in e["geometry"]]
MINLON = min(p[0] for p in _all_pts); MAXLON = max(p[0] for p in _all_pts)
MINLAT = min(p[1] for p in _all_pts); MAXLAT = max(p[1] for p in _all_pts)
LON0 = (MINLON + MAXLON) / 2.0
LAT0 = (MINLAT + MAXLAT) / 2.0
COS_LAT0 = math.cos(math.radians(LAT0))


def project(lon: float, lat: float):
    """WGS84 -> 局部切平面米制：+X 东，+Y 北。"""
    return ((lon - LON0) * 111320.0 * COS_LAT0, (lat - LAT0) * 110540.0)


def unproject(x: float, y: float):
    return (LON0 + x / (111320.0 * COS_LAT0), LAT0 + y / 110540.0)


# ----------------------------------------------------------------------------
# 2. 几何工具（纯 Python，无第三方依赖）
# ----------------------------------------------------------------------------
def open_ring(pts):
    """去掉闭合重复末点，返回首尾不重复的环。"""
    if len(pts) > 1 and pts[0] == pts[-1]:
        return list(pts[:-1])
    return list(pts)


def signed_area(ring):
    s = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]; x2, y2 = ring[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def polygon_props(ring):
    """返回 (面积, 质心, 带符号面积)；ring 可闭合也可不闭合。"""
    r = open_ring(ring)
    s = cx = cy = 0.0
    n = len(r)
    for i in range(n):
        x1, y1 = r[i]; x2, y2 = r[(i + 1) % n]
        c = x1 * y2 - x2 * y1
        s += c; cx += (x1 + x2) * c; cy += (y1 + y2) * c
    if abs(s) < 1e-15:
        return 0.0, (float("nan"), float("nan")), 0.0
    return abs(s) / 2.0, (cx / (3.0 * s), cy / (3.0 * s)), s


def point_in_polygon(pt, ring):
    """射线法，pt/ring 为 (x,y)；ring 可为闭合首尾重复。返回 bool（边界点结果不定义，业务上无边界质心）。"""
    r = open_ring(ring)
    x, y = pt
    inside = False
    n = len(r); j = n - 1
    for i in range(n):
        xi, yi = r[i]; xj, yj = r[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _onseg(a, b, c):
    return (_orient(a, b, c) == 0
            and min(a[0], b[0]) - 1e-9 <= c[0] <= max(a[0], b[0]) + 1e-9
            and min(a[1], b[1]) - 1e-9 <= c[1] <= max(a[1], b[1]) + 1e-9)


def segments_intersect(a, b, c, d, include_touch=False):
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and ((o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)):
        return True
    if include_touch:
        return _onseg(a, b, c) or _onseg(a, b, d) or _onseg(c, d, a) or _onseg(c, d, b)
    return False


def is_simple_polygon(ring):
    r = open_ring(ring); n = len(r)
    if n < 3:
        return False
    for i in range(n):
        a, b = r[i], r[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if segments_intersect(a, b, r[j], r[(j + 1) % n]):
                return False
    return True


def dist_point_segment(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    L2 = vx * vx + vy * vy
    if L2 == 0:
        return math.hypot(wx, wy)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / L2))
    return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))


def dist_point_polygon_boundary(p, ring):
    r = open_ring(ring); n = len(r)
    return min(dist_point_segment(p, r[i], r[(i + 1) % n]) for i in range(n))


def dist_point_polyline(p, line):
    return min(dist_point_segment(p, line[i], line[i + 1]) for i in range(len(line) - 1))


def line_length(line):
    return sum(math.hypot(line[i + 1][0] - line[i][0], line[i + 1][1] - line[i][1]) for i in range(len(line) - 1))


def polyline_touches_polygon(line, ring):
    """线段是否与多边形边界相交或任一端点位于多边形内部。"""
    if any(point_in_polygon(p, ring) for p in line):
        return True
    n = len(ring)
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        for j in range(n):
            if segments_intersect(a, b, ring[j], ring[(j + 1) % n], include_touch=False):
                return True
    return False


def ccw_closed(ring_ll):
    """将多边形规范为逆时针（局部坐标面积>0），返回闭合的 WGS84 环。"""
    r = open_ring(ring_ll)
    xy = [project(*p) for p in r]
    if signed_area(xy) < 0:
        r = r[::-1]
    return r + [r[0]]


def spherical_polygon_area_m2(ring_ll, R=6371008.8):
    """球面多边形面积（仅用于与切平面近似交叉核对）。"""
    r = open_ring(ring_ll); n = len(r); s = 0.0
    for i in range(n):
        lon1, lat1 = r[i]; lon2, lat2 = r[(i + 1) % n]
        s += math.radians(lon2 - lon1) * (2 + math.sin(math.radians(lat1)) + math.sin(math.radians(lat2)))
    return abs(s * R * R / 2.0)


def bbox_wgs84(ring):
    return {"min_lon": min(p[0] for p in ring), "min_lat": min(p[1] for p in ring),
            "max_lon": max(p[0] for p in ring), "max_lat": max(p[1] for p in ring)}


def bbox_local(ring_xy):
    return {"min_x": r3(min(p[0] for p in ring_xy)), "min_y": r3(min(p[1] for p in ring_xy)),
            "max_x": r3(max(p[0] for p in ring_xy)), "max_y": r3(max(p[1] for p in ring_xy))}


# ----------------------------------------------------------------------------
# 3. 校区边界多边形
# ----------------------------------------------------------------------------
campuses = []
campus_polys = {}      # code -> local ring (unclosed)
campus_polys_ll = {}   # code -> wgs84 ring (closed, ccw)
for way_id in (SOUTH_WAY, NORTH_WAY):
    meta = CAMPUS_META[way_id]
    e = campus_ways[way_id]
    raw_ll = [(p["lon"], p["lat"]) for p in e["geometry"]]
    assert raw_ll[0] == raw_ll[-1], f"campus {way_id} boundary not closed"
    simple = is_simple_polygon(raw_ll)
    assert simple
    src_signed = signed_area(raw_ll)
    ll_closed = ccw_closed(raw_ll)
    r_ll = open_ring(ll_closed)
    r_xy = [project(*p) for p in r_ll]
    area, cent_xy, sgn = polygon_props(r_xy)
    assert sgn > 0
    cent_ll = unproject(*cent_xy)
    per = sum(math.hypot(r_xy[i][0] - r_xy[(i + 1) % len(r_xy)][0], r_xy[i][1] - r_xy[(i + 1) % len(r_xy)][1]) for i in range(len(r_xy)))
    campus_polys[meta["code"]] = r_xy
    campus_polys_ll[meta["code"]] = ll_closed
    item = {
        "id": meta["id"],
        "code": meta["code"],
        "name": meta["name"],
        "osm_name": e["tags"].get("name"),
        "display_name": f'{meta["name"]}（OSM 名称：{e["tags"].get("name")}）',
        "campus": meta["name"],
        "osm_type": e["type"],
        "osm_way_id": way_id,
        "osm_url": f"https://www.openstreetmap.org/way/{way_id}",
        "osm_tags": e["tags"],
        "area_m2": r2(area),
        "area_ha": round(area / 10000.0, 4),
        "area_spherical_m2": r2(spherical_polygon_area_m2(raw_ll)),
        "perimeter_m": r2(per),
        "vertex_count": len(r_ll),
        "centroid": [r8(cent_ll[0]), r8(cent_ll[1])],
        "centroid_local_m": [r3(cent_xy[0]), r3(cent_xy[1])],
        "bbox_wgs84": bbox_wgs84(r_ll),
        "bbox_local_m": bbox_local(r_xy),
        "polygon_wgs84": [[p[0], p[1]] for p in ll_closed],
        "polygon_local_m": [[r3(x), r3(y)] for x, y in r_xy + [r_xy[0]]],
        "ring_closed": True,
        "orientation": "ccw",
        "source_ring_orientation": "cw" if src_signed < 0 else "ccw",
        "geometry_valid": {"closed": True, "simple": simple},
        "source_id": f"OSM-WAY-{way_id}",
        "notes": "OSM amenity=university 边界；仅作为校园范围基线，非测绘红线。OSM 名称保留原文（旧校名）。",
    }
    campuses.append(item)

CAMPUS_BY_CODE = {c["code"]: c for c in campuses}

# ----------------------------------------------------------------------------
# 4. 建筑：解析、QC、筛选、稳定编号
# ----------------------------------------------------------------------------
records = []
for e in buildings_raw["elements"]:
    wid = e["id"]
    tags = e.get("tags", {})
    raw_ll = [(p["lon"], p["lat"]) for p in e.get("geometry", [])]
    closed = len(raw_ll) > 2 and raw_ll[0] == raw_ll[-1]
    r_ll = open_ring(raw_ll)
    # 去连续重复点后判有效
    dedup_ll = []
    for p in r_ll:
        if not dedup_ll or dedup_ll[-1] != p:
            dedup_ll.append(p)
    r_xy = [project(*p) for p in dedup_ll]
    area, cent_xy, src_sgn = polygon_props(r_xy) if len(r_xy) >= 3 else (0.0, (float("nan"), float("nan")), 0.0)
    simple = is_simple_polygon(r_xy) if len(r_xy) >= 3 else False
    valid = bool(len(dedup_ll) >= 3 and area > 0.0 and simple)
    in_s = point_in_polygon(cent_xy, campus_polys["S"]) if valid else False
    in_n = point_in_polygon(cent_xy, campus_polys["N"]) if valid else False
    records.append(dict(e=e, wid=wid, tags=tags, raw_ll=raw_ll, closed=closed, r_ll=dedup_ll, r_xy=r_xy,
                        area=area, cent_xy=cent_xy, src_sgn=src_sgn, valid=valid, simple=simple,
                        in_s=in_s, in_n=in_n))

# 重复检测（全量 243 条）：质心 <1.5 m 且 面积比 >0.97
records_sorted_by_id = sorted(records, key=lambda r: r["wid"])
for i, a in enumerate(records_sorted_by_id):
    a["duplicate_of"] = None
    if not a["valid"]:
        continue
    for b in records_sorted_by_id[:i]:
        if not b["valid"] or b.get("duplicate_of"):
            continue
        dc = math.hypot(a["cent_xy"][0] - b["cent_xy"][0], a["cent_xy"][1] - b["cent_xy"][1])
        if max(a["area"], b["area"]) == 0:
            continue
        ratio = min(a["area"], b["area"]) / max(a["area"], b["area"])
        if dc < DUP_CENTROID_M and ratio > DUP_AREA_RATIO:
            a["duplicate_of"] = b["wid"]
            break

# 边界接触检查（对质心在外的建筑，用于说明是否有跨界/贴边）
def boundary_contacts(rec):
    """返回 {'S': {'vertices_inside': n, 'boundary_touch_edges': m}, 'N': ...} 仅统计非零。"""
    out = {}
    g = rec["r_xy"]; n = len(g)
    for code in ("S", "N"):
        ring = campus_polys[code]
        vins = sum(1 for p in g if point_in_polygon(p, ring))
        touches = 0
        for i in range(n):
            a1, b1 = g[i], g[(i + 1) % n]
            m = len(ring)
            for j in range(m):
                if segments_intersect(a1, b1, ring[j], ring[(j + 1) % m], include_touch=True):
                    touches += 1
        if vins or touches:
            out[code] = {"vertices_inside": vins, "edge_boundary_contacts": touches}
    return out


# 质心在校内者按校区归集；ID 排序：纬度从北到南（降序），同纬度经度从西到东（升序），way id 兜底
accepted_by_code = {"S": [], "N": []}
for rec in records:
    if rec["valid"] and (rec["in_s"] or rec["in_n"]):
        code = "S" if rec["in_s"] else "N"
        rec["code"] = code
        accepted_by_code[code].append(rec)

for code in ("S", "N"):
    accepted_by_code[code].sort(key=lambda r: (-unproject(*r["cent_xy"])[1], unproject(*r["cent_xy"])[0], r["wid"]))

buildings = []
id_map = {}
seq = 0
for code in ("S", "N"):
    for idx, rec in enumerate(accepted_by_code[code], start=1):
        seq += 1
        meta = CAMPUS_META[SOUTH_WAY if code == "S" else NORTH_WAY]
        bid = f'HZ-{code}-{idx:02d}'
        rec["id"] = bid
        id_map[rec["wid"]] = bid
        # 规范化为逆时针闭合环（WGS84 与局部米制同向）
        ll_ccw = ccw_closed(rec["raw_ll"])
        r_ll_u = open_ring(ll_ccw)
        r_xy_u = [project(*p) for p in r_ll_u]
        area, cent_xy, sgn = polygon_props(r_xy_u)
        assert sgn > 0
        cent_ll = unproject(*cent_xy)
        per = sum(math.hypot(r_xy_u[i][0] - r_xy_u[(i + 1) % len(r_xy_u)][0], r_xy_u[i][1] - r_xy_u[(i + 1) % len(r_xy_u)][1]) for i in range(len(r_xy_u)))
        xy_closed = [[r3(x), r3(y)] for x, y in r_xy_u] + [[r3(r_xy_u[0][0]), r3(r_xy_u[0][1])]]
        ll_closed = [[p[0], p[1]] for p in ll_ccw]
        b = {
            "id": bid,
            "name": f'{meta["name"]}建筑 {bid}（待核名）',
            "name_status": "待核实",
            "category": "其他",
            "campus": meta["name"],
            "zone": None,
            "footprint": ll_closed,
            "centroid": [r8(cent_ll[0]), r8(cent_ll[1])],
            "area_m2": r2(area),
            "levels": None,
            "height_m": None,
            "evidence": {"name": "D", "footprint": "D", "levels": None, "height": None, "facade": None},
            "sources": [f"OSM-WAY-{rec['wid']}", "OSM-2026-12-24"],
            "clues": "OSM 建筑轮廓（building=yes）；无 name / building:levels / height / amenity 标签；质心位于 OSM 校区边界内；编号为中性待核名。",
            "notes": "仅几何与面积基线；正式楼名、分类、层数、高度、立面证据待核。轮廓来源 OSM，规范为逆时针闭合环。",
            "status": "待核实",
            "floor_height_logic": None,
            # ---- 几何/来源扩展字段 ----
            "way_id": rec["wid"],   # 与 osm_way_id 同值（E 建模接口别名）
            "osm_type": "way",
            "osm_way_id": rec["wid"],
            "osm_url": f"https://www.openstreetmap.org/way/{rec['wid']}",
            "osm_tags": rec["tags"],
            "perimeter_m": r2(per),
            "vertex_count": len(r_ll_u),
            "bbox_wgs84": bbox_wgs84(r_ll_u),
            "bbox_local_m": bbox_local(r_xy_u),
            "centroid_local_m": [r3(cent_xy[0]), r3(cent_xy[1])],
            "footprint_local_m": xy_closed,
            "local_centroid": [r3(cent_xy[0]), r3(cent_xy[1])],  # 别名：同 centroid_local_m
            "local_polygon": xy_closed,                          # 别名：同 footprint_local_m（闭合、逆时针、米）
            "ring_closed": True,
            "orientation": "ccw",
            "source_ring_orientation": "cw" if rec["src_sgn"] < 0 else "ccw",
        }
        buildings.append(b)

assert len(buildings) == 48, len(buildings)
assert len({b["id"] for b in buildings}) == 48
assert len({b["osm_way_id"] for b in buildings}) == 48

# ----------------------------------------------------------------------------
# 5. 剔除清单 / QC
# ----------------------------------------------------------------------------
rejected_inside = []
rejected_outside = []
for rec in sorted(records, key=lambda r: r["wid"]):
    if rec.get("id") is not None:
        continue
    cent_ll = unproject(*rec["cent_xy"]) if rec["valid"] else [None, None]
    item = {
        "osm_type": "way",
        "osm_way_id": rec["wid"],
        "osm_url": f"https://www.openstreetmap.org/way/{rec['wid']}",
        "area_m2": r2(rec["area"]),
        "centroid": [r8(cent_ll[0]), r8(cent_ll[1])] if rec["valid"] else None,
        "centroid_local_m": [r3(rec["cent_xy"][0]), r3(rec["cent_xy"][1])] if rec["valid"] else None,
        "osm_tags": rec["tags"],
    }
    if not rec["valid"]:
        item["reason"] = "invalid_geometry"
        item["detail"] = "少于3个有效顶点、面积<=0或自相交"
        rejected_inside.append(item)
    elif rec["area"] < MIN_BUILDING_AREA_M2:
        item["reason"] = "too_small"
        item["detail"] = f"面积 {rec['area']:.2f} m² < 下限 {MIN_BUILDING_AREA_M2} m²"
        rejected_inside.append(item)
    elif rec["duplicate_of"] is not None:
        item["reason"] = "duplicate"
        item["detail"] = f"与 way {rec['duplicate_of']} 质心距离<{DUP_CENTROID_M} m 且面积比>{DUP_AREA_RATIO}"
        rejected_inside.append(item)
    elif not (rec["in_s"] or rec["in_n"]):
        item["reason"] = "outside_campus_boundary"
        item["detail"] = "建筑质心不位于 OSM 南/北校区任一闭合多边形内（OSM bbox 查询含周边建筑）"
        dist = min(dist_point_polygon_boundary(rec["cent_xy"], campus_polys["S"]),
                   dist_point_polygon_boundary(rec["cent_xy"], campus_polys["N"]))
        item["centroid_to_nearest_campus_boundary_m"] = r2(dist)
        contacts = boundary_contacts(rec)
        if contacts:
            item["boundary_contact"] = contacts
            if any(v["vertices_inside"] > 0 for v in contacts.values()):
                item["detail"] += "；该轮廓贴/跨界（见 boundary_contact），但质心在界外且标签为非校园设施，按统一规则剔除并保留待复核"
        rejected_outside.append(item)
    else:
        raise AssertionError(f"unexpected non-accepted inside record {rec['wid']}")

assert not rejected_inside, rejected_inside
assert len(rejected_outside) == 195, len(rejected_outside)
assert len(buildings) + len(rejected_outside) + len(rejected_inside) == len(records) == 243

near_outside = sorted([x for x in rejected_outside if x["centroid_to_nearest_campus_boundary_m"] < 25.0],
                      key=lambda x: x["centroid_to_nearest_campus_boundary_m"])
boundary_touching_outside = [x for x in rejected_outside if "boundary_contact" in x]

exclusions = {
    "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    "access_date": ACCESS_DATE,
    "total_input_buildings": len(records),
    "accepted": len(buildings),
    "rejected_total": len(rejected_inside) + len(rejected_outside),
    "rejected_inside_campus": rejected_inside,
    "rejected_outside_campus": rejected_outside,
    "rules": {
        "geometry": "OSM way 闭合、去重后>=3顶点、面积>0、简单多边形（无自相交）",
        "min_area_m2": MIN_BUILDING_AREA_M2,
        "duplicate": f"质心距离 < {DUP_CENTROID_M} m 且 面积比 > {DUP_AREA_RATIO} 视为重复",
        "campus_membership": "建筑质心（多边形面积质心）落在 OSM way 331503475 或 331503477 闭合多边形内；两边界无重叠",
        "sort_key": "centroid.lat 降序（北→南），同纬度 centroid.lon 升序（西→东），osm_way_id 升序兜底",
    },
    "summary": {
        "invalid": sum(1 for x in rejected_inside if x["reason"] == "invalid_geometry"),
        "too_small": sum(1 for x in rejected_inside if x["reason"] == "too_small"),
        "duplicate": sum(1 for x in rejected_inside if x["reason"] == "duplicate"),
        "outside_campus_boundary": len(rejected_outside),
        "outside_touching_boundary": len(boundary_touching_outside),
        "outside_within_25m_of_boundary": len(near_outside),
    },
}

# ----------------------------------------------------------------------------
# 6. 道路
# ----------------------------------------------------------------------------
def road_kind(hw):
    if hw in ("service",):
        return "service"
    if hw in ("footway", "pedestrian", "path", "steps"):
        return "footway"
    if hw in ("cycleway",):
        return "cycleway"
    return "vehicular"


def strip_tags(tags, drop=()):
    return {k: v for k, v in tags.items() if k not in drop}


roads_relevant = []
roads_named_context = []
for e in roads_raw["elements"]:
    tags = e.get("tags", {})
    if e.get("type") != "way" or not e.get("geometry"):
        continue
    wll = [(p["lon"], p["lat"]) for p in e["geometry"]]
    wxy = [project(*p) for p in wll]
    in_s = [point_in_polygon(p, campus_polys["S"]) for p in wxy]
    in_n = [point_in_polygon(p, campus_polys["N"]) for p in wxy]
    touch_s = any(in_s) or polyline_touches_polygon(wxy, campus_polys["S"])
    touch_n = any(in_n) or polyline_touches_polygon(wxy, campus_polys["N"])
    if not (touch_s or touch_n):
        if tags.get("name"):
            roads_named_context.append({
                "id": f"OSM-WAY-{e['id']}",
                "osm_type": "way", "osm_way_id": e["id"],
                "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
                "highway": tags.get("highway"), "name": tags.get("name"),
                "name_en": tags.get("name:en"),
                "length_m": r2(line_length(wxy)),
                "geometry_wgs84": [[p[0], p[1]] for p in wll],
                "geometry_local_m": [[r3(x), r3(y)] for x, y in wxy],
                "osm_tags": tags,
                "in_campus": False, "scope": "named_road_context_outside",
                "source_id": f"OSM-WAY-{e['id']}",
                "note": "仅作周边道路方位参考；不穿过/不进入 OSM 校区多边形，不计入校内道路。",
            })
        continue
    n = len(wxy)
    if touch_s and (all(in_s) if touch_s else False):
        scope = "inside"; camp_codes = ["S"]
    elif touch_n and all(in_n):
        scope = "inside"; camp_codes = ["N"]
    else:
        camp_codes = [c for c, flag in (("S", touch_s), ("N", touch_n)) if flag]
        any_in = any(in_s) or any(in_n)
        scope = "partially_inside" if any_in else "crossing_boundary"
    campus_names = ["南校区" if c == "S" else "北校区" for c in camp_codes]
    # 归属（若仅一侧接触；若两侧则取顶点在内较多者，实际道路不应跨两校区）
    if len(camp_codes) == 1:
        campus_name = campus_names[0]
    else:
        cnt_s, cnt_n = sum(in_s), sum(in_n)
        campus_name = "南校区" if cnt_s >= cnt_n else "北校区"
        if cnt_s == cnt_n == 0:
            campus_name = None
    roads_relevant.append({
        "id": f"OSM-WAY-{e['id']}",
        "osm_type": "way", "osm_way_id": e["id"],
        "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
        "highway": tags.get("highway"), "kind": road_kind(tags.get("highway")),
        "name": tags.get("name"), "name_en": tags.get("name:en"),
        "campus": campus_name, "campuses_touched": campus_names,
        "scope": scope,
        "length_m": r2(line_length(wxy)),
        "vertex_count": n,
        "inside_vertex_count": sum(in_s) + sum(in_n),
        "inside_vertex_fraction": round((sum(in_s) + sum(in_n)) / n, 3),
        "geometry_wgs84": [[p[0], p[1]] for p in wll],
        "geometry_local_m": [[r3(x), r3(y)] for x, y in wxy],
        "osm_tags": tags,
        "in_campus": scope == "inside",
        "source_id": f"OSM-WAY-{e['id']}",
        "note": "length_m 为整条 OSM way 折线长度；partially_inside/crossing_boundary 者含界外延伸段。",
    })
roads_relevant.sort(key=lambda r: (0 if r["kind"] == "vehicular" else 1 if r["kind"] == "footway" else 2, r["osm_way_id"]))

# ----------------------------------------------------------------------------
# 7. 景观（leisure / natural / water）
# ----------------------------------------------------------------------------
leisure_inside, water_inside, waterways_inside, natural_inside = [], [], [], []
ctx_leisure, ctx_water, ctx_waterways, ctx_natural = [], [], [], []


def landscape_item(e, wll):
    wxy = [project(*p) for p in wll]
    tags = e.get("tags", {})
    closed = len(wll) > 3 and wll[0] == wll[-1]
    item = {
        "id": f"OSM-WAY-{e['id']}", "osm_type": "way", "osm_way_id": e["id"],
        "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
        "osm_tags": tags, "source_id": f"OSM-WAY-{e['id']}",
    }
    if closed:
        ll_ccw = ccw_closed(wll)
        r_xy = [project(*p) for p in open_ring(ll_ccw)]
        area, cent_xy, sgn = polygon_props(r_xy)
        cent_ll = unproject(*cent_xy)
        return item, wxy, True, ll_ccw, r_xy, area, cent_xy, cent_ll
    return item, wxy, False, None, None, None, None, None


for e in landscape_raw["elements"]:
    if e.get("type") != "way" or not e.get("geometry"):
        continue
    tags = e.get("tags", {})
    wll = [(p["lon"], p["lat"]) for p in e["geometry"]]
    wxy = [project(*p) for p in wll]
    item, wxy, closed, ll_ccw, r_xy, area, cent_xy, cent_ll = landscape_item(e, wll)
    # 是否位于校区内：闭合面用质心，线用任一点/相交
    if closed:
        code = "S" if point_in_polygon(cent_xy, campus_polys["S"]) else ("N" if point_in_polygon(cent_xy, campus_polys["N"]) else None)
        inside = code is not None
    else:
        code = "S" if polyline_touches_polygon(wxy, campus_polys["S"]) else ("N" if polyline_touches_polygon(wxy, campus_polys["N"]) else None)
        inside = code is not None

    def enrich(d):
        d["campus"] = (CAMPUS_META[SOUTH_WAY if code == "S" else NORTH_WAY]["name"] if inside else None)
        d["in_campus"] = inside
        if closed:
            d["area_m2"] = r2(area)
            d["centroid"] = [r8(cent_ll[0]), r8(cent_ll[1])]
            d["centroid_local_m"] = [r3(cent_xy[0]), r3(cent_xy[1])]
            d["bbox_wgs84"] = bbox_wgs84(open_ring(ll_ccw))
            d["bbox_local_m"] = bbox_local(r_xy)
            d["polygon_wgs84"] = [[p[0], p[1]] for p in ll_ccw]
            d["polygon_local_m"] = [[r3(x), r3(y)] for x, y in r_xy] + [[r3(r_xy[0][0]), r3(r_xy[0][1])]]
            d["ring_closed"] = True
            d["orientation"] = "ccw"
        else:
            d["length_m"] = r2(line_length(wxy))
            d["geometry_wgs84"] = [[p[0], p[1]] for p in wll]
            d["geometry_local_m"] = [[r3(x), r3(y)] for x, y in wxy]
        return d

    d = enrich(item)
    if "leisure" in tags:
        if inside: leisure_inside.append(d)
        else: ctx_leisure.append(d)
    elif tags.get("natural") == "water" or tags.get("water") or tags.get("waterway"):
        if tags.get("waterway") and not closed:
            if inside: waterways_inside.append(d)
            else: ctx_waterways.append(d)
        else:
            if inside: water_inside.append(d)
            else: ctx_water.append(d)
    elif tags.get("natural"):
        if inside: natural_inside.append(d)
        else: ctx_natural.append(d)
    else:
        # 未知类型，按上下文保留
        ctx_natural.append(d)

for lst in (leisure_inside, ctx_leisure, ctx_water, ctx_waterways, ctx_natural):
    lst.sort(key=lambda x: x["osm_way_id"])

# ----------------------------------------------------------------------------
# 8.  amenities / POI  (amenities.json 中带 leisure 的 way 与 landscape 重复，统一由 landscape 段承载)
# ----------------------------------------------------------------------------
amenities_inside, amenities_outside = [], []
for e in amenities_raw["elements"]:
    tags = e.get("tags", {})
    if "leisure" in tags:
        continue
    if e["type"] == "way" and e["id"] in (SOUTH_WAY, NORTH_WAY):
        continue  # 校区边界已单列
    item = {
        "id": f"OSM-{e['type'].upper()}-{e['id']}", "osm_type": e["type"], "osm_id": e["id"],
        "osm_url": f"https://www.openstreetmap.org/{e['type']}/{e['id']}",
        "tags": tags,
    }
    if e["type"] == "node":
        lon, lat = e["lon"], e["lat"]
        xy = project(lon, lat)
        item["lon"] = lon; item["lat"] = lat
        item["local_m"] = [r3(xy[0]), r3(xy[1])]
        code = "S" if point_in_polygon(xy, campus_polys["S"]) else ("N" if point_in_polygon(xy, campus_polys["N"]) else None)
        if code:
            item["campus"] = CAMPUS_META[SOUTH_WAY if code == "S" else NORTH_WAY]["name"]
            item["in_campus"] = True
            amenities_inside.append(item)
        else:
            item["campus"] = None; item["in_campus"] = False
            amenities_outside.append(item)
    else:
        if e.get("geometry"):
            wll = [(p["lon"], p["lat"]) for p in e["geometry"]]
            wxy = [project(*p) for p in wll]
            closed = len(wll) > 3 and wll[0] == wll[-1]
            item["geometry_wgs84"] = [[p[0], p[1]] for p in wll]
            item["geometry_local_m"] = [[r3(x), r3(y)] for x, y in wxy]
            if closed:
                ar, cxy, sg = polygon_props(wxy)
                item["area_m2"] = r2(ar)
                item["centroid"] = [r8(unproject(*cxy)[0]), r8(unproject(*cxy)[1])]
                item["centroid_local_m"] = [r3(cxy[0]), r3(cxy[1])]
                code = "S" if point_in_polygon(cxy, campus_polys["S"]) else ("N" if point_in_polygon(cxy, campus_polys["N"]) else None)
            else:
                code = None
            if code:
                item["campus"] = CAMPUS_META[SOUTH_WAY if code == "S" else NORTH_WAY]["name"]
                item["in_campus"] = True
                amenities_inside.append(item)
            else:
                item["campus"] = None; item["in_campus"] = False
                amenities_outside.append(item)
        else:
            item["geometry_available"] = False
            item["campus"] = None; item["in_campus"] = False
            item["note"] = "该 relation 未随本次 Overpass 提取返回几何，仅保留标签与 OSM 引用。"
            amenities_outside.append(item)

# named 地理要素（原始标签摘录，供门口/边界名称溯源）
named_features = []
for e in named_raw["elements"]:
    it = {"osm_type": e["type"], "osm_id": e["id"], "osm_url": f"https://www.openstreetmap.org/{e['type']}/{e['id']}", "tags": e.get("tags", {})}
    if "lon" in e:
        it["lon"] = e["lon"]; it["lat"] = e["lat"]
        xy = project(e["lon"], e["lat"])
        it["local_m"] = [r3(xy[0]), r3(xy[1])]
        it["in_campus"] = bool(point_in_polygon(xy, campus_polys["S"]) or point_in_polygon(xy, campus_polys["N"]))
    elif e["id"] in campus_ways:
        it["in_campus"] = True; it["referenced_as"] = "campus_boundary"
    named_features.append(it)

# ----------------------------------------------------------------------------
# 9. 统计
# ----------------------------------------------------------------------------
def subset(code):
    return [b for b in buildings if b["campus"] == CAMPUS_META[SOUTH_WAY if code == "S" else NORTH_WAY]["name"]]

stats_by_campus = {}
for code in ("S", "N"):
    bl = subset(code); areas = [b["area_m2"] for b in bl]; ca = CAMPUS_BY_CODE[code]["area_m2"]
    stats_by_campus[code] = {
        "campus": CAMPUS_BY_CODE[code]["name"],
        "boundary_area_m2": ca,
        "building_count": len(bl),
        "building_footprint_sum_m2": r2(sum(areas)),
        "building_footprint_mean_m2": r2(statistics.mean(areas)),
        "building_footprint_median_m2": r2(statistics.median(areas)),
        "building_footprint_min_m2": r2(min(areas)),
        "building_footprint_max_m2": r2(max(areas)),
        "footprint_coverage_ratio": round(sum(areas) / ca, 4),
        "id_range": [bl[0]["id"], bl[-1]["id"]] if bl else [],
    }
all_areas = [b["area_m2"] for b in buildings]
stats = {
    "boundary_area_m2_local_projection": r2(sum(c["area_m2"] for c in campuses)),
    "boundary_area_ha_local_projection": round(sum(c["area_m2"] for c in campuses) / 10000.0, 4),
    "boundary_area_m2_spherical_check": r2(sum(c["area_spherical_m2"] for c in campuses)),
    "boundary_area_ha_spherical_check": round(sum(c["area_spherical_m2"] for c in campuses) / 10000.0, 4),
    "building_count_total": len(buildings),
    "building_count_north": stats_by_campus["N"]["building_count"],
    "building_count_south": stats_by_campus["S"]["building_count"],
    "building_footprint_sum_m2": r2(sum(all_areas)),
    "building_footprint_mean_m2": r2(statistics.mean(all_areas)),
    "building_footprint_median_m2": r2(statistics.median(all_areas)),
    "building_footprint_min_m2": r2(min(all_areas)),
    "building_footprint_max_m2": r2(max(all_areas)),
    "overall_footprint_coverage_ratio": round(sum(all_areas) / sum(c["area_m2"] for c in campuses), 4),
    "by_campus": stats_by_campus,
    "roads_relevant_count": len(roads_relevant),
    "roads_fully_inside_count": sum(1 for r in roads_relevant if r["scope"] == "inside"),
    "roads_named_context_outside_count": len(roads_named_context),
    "leisure_inside_count": len(leisure_inside),
    "water_inside_count": len(water_inside) + len(waterways_inside),
    "natural_vegetation_inside_count": len(natural_inside),
    "amenities_inside_count": len(amenities_inside),
    "amenities_context_outside_count": len(amenities_outside),
    "leisure_context_outside_count": len(ctx_leisure),
    "water_context_outside_count": len(ctx_water) + len(ctx_waterways),
    "natural_context_outside_count": len(ctx_natural),
    "large_footprints_ge_5000m2": [{"id": b["id"], "osm_way_id": b["osm_way_id"], "area_m2": b["area_m2"]} for b in sorted(buildings, key=lambda b: -b["area_m2"]) if b["area_m2"] >= 5000],
    "small_footprints_lt_100m2": [{"id": b["id"], "osm_way_id": b["osm_way_id"], "area_m2": b["area_m2"]} for b in sorted(buildings, key=lambda b: b["area_m2"]) if b["area_m2"] < 100],
}

# ----------------------------------------------------------------------------
# 10. 异常与观察（只陈述可核查事实）
# ----------------------------------------------------------------------------
anomalies = [
    {
        "code": "AREA_BELOW_EXPECTED_RANGE",
        "severity": "medium",
        "finding": f"按 schema 切平面近似公式，两校区 OSM 边界面积合计 {stats['boundary_area_m2_local_projection']:.1f} m² = {stats['boundary_area_ha_local_projection']:.2f} ha（南 {CAMPUS_BY_CODE['S']['area_m2']:.1f} m² + 北 {CAMPUS_BY_CODE['N']['area_m2']:.1f} m²）；球面面积交叉核对为 {stats['boundary_area_ha_spherical_check']:.2f} ha。略低于任务给出的参考区间 25–29 ha 下限（切平面值低约 0.95 ha / 3.8%）。",
        "implication": "OSM way 331503475/331503477 构成的实际边界面积即约 24.1 ha；可能未涵盖校园外围体育场地或其它用地，或参考区间本身较宽。建议 Lead 用官方/招标资料核对；本基线未人为放大边界以凑面积。",
    },
    {
        "code": "OSM_BOUNDARY_EXCLUDES_SOME_ADJACENT_SPORTS_GROUNDS",
        "severity": "info",
        "finding": "osm_landscape.json 中多块田径场/球场（如 way 524379991 田径跑道 14,085 m²、way 524339821 pitch 8,598 m²、way 1503881531 pitch 8,168 m² 等）的质心位于 OSM 校区多边形之外，未纳入校内 leisure；其中可能邻接校园但不属于 OSM amenity=university 范围。",
        "implication": "本基线严格按 OSM 边界筛选，不将这些场地归为校内设施；若后续证据证明属于杭州校区，应将边界修订作为单独变更并记录来源。",
    },
    {
        "code": "OSM_OLD_UNIVERSITY_NAME",
        "severity": "info",
        "finding": "OSM 边界 tag name 为“浙江树人大学南校区/北校区”（旧校名），界面/报告使用“杭州拱宸桥校区”与南/北校区中性称呼；osm_name 原样保留。",
        "implication": "不与杨汛桥校区数据混用；正式校名以官方为准。",
    },
    {
        "code": "BUILDINGS_NO_NAME_LEVEL_HEIGHT_TAGS",
        "severity": "info",
        "finding": "48 个入选建筑 way 的标签全部只有 building=yes；无 name、building:levels、height、amenity、building:use 等。",
        "implication": "正式楼名、类别、层数、高度在本基线全部为 null/“其他”，需 Agent A/Lead 证据补充；禁止从其他校区或第三方项目迁入楼名。",
    },
    {
        "code": "NO_WATER_INSIDE_CAMPUS",
        "severity": "info",
        "finding": "OSM 数据中没有任何 natural=water / waterway 要素的质心或节点位于两校区边界内；最近的河流/水体均为界外上下文。",
        "implication": "校内 water 列表为空；不得据其它校区资料虚构湖体。界外水体另放 context_outside，仅作方位参考。",
    },
    {
        "code": "OUTSIDE_BUILDINGS_EXCLUDED",
        "severity": "info",
        "finding": f"osm_buildings.json 共 {len(records)} 条 way；按质心不在两校区边界内剔除 {len(rejected_outside)} 条（含 2 条边界贴靠对象：善贤地铁站 way 966906723（building=train_station, layer=-1，地下站体/大面积轮廓）与 way 1009287033（building=transportation，name=C））。校内 48 条无无效几何、无重复、无低于 {MIN_BUILDING_AREA_M2:.0f} m² 者。",
        "implication": "48 个候选全部保留（含 2 个小于 100 m² 的小体量附属：HZ-N-06 49.58 m² 与 HZ-S-33 63.38 m²）；剔除明细见 building_exclusions.json 与 campus_geography.building_qc。",
    },
    {
        "code": "LARGE_CONNECTED_FOOTPRINTS",
        "severity": "info",
        "finding": "南校区 way 524374069 面积 7,621.15 m²、北校区 way 524383324 面积 6,821.71 m²，均为多折点（15/17 顶点）单一 OSM way；另有南校区 524374126 2,139.66 m²、524374113 2,632.85 m² 等较大体量。",
        "implication": "OSM 将其作为一个连通轮廓，基线不擅自拆分成多栋；建模时宜作为连体/大体量综合楼处理，待影像与官方资料确认内部构成。",
    },
    {
        "code": "ROAD_COVERAGE_SPARSE",
        "severity": "info",
        "finding": f"osm_roads.json 共 {len(roads_raw['elements'])} 条，其中仅 {len(roads_relevant)} 条进入/接触校区（全在界内 {sum(1 for r in roads_relevant if r['scope']=='inside')} 条）；校内以 highway=service 为主（{sum(1 for r in roads_relevant if r['highway']=='service')} 条），footway 仅 {sum(1 for r in roads_relevant if r['highway']=='footway')} 条。",
        "implication": "OSM 校内步道/广场/绿化未完整测绘；Agent D 如需补充步行路网，应基于影像或官方总图另行建档并标注证据等级，不能当作 OSM 原始数据。",
    },
    {
        "code": "BOUNDARIES_DISJOINT",
        "severity": "info",
        "finding": "南、北校区边界均闭合且简单（南 23 个独立顶点/闭合环 24 点，北 13 个独立顶点/闭合环 14 点）；0.5 m 栅格抽查无重叠像元；两多边形最近处相邻但不相交。",
        "implication": "建筑归属唯一；没有同时落入两校区的建筑。",
    },
]

generated_at = datetime.now().astimezone().isoformat(timespec="seconds")

# ----------------------------------------------------------------------------
# 11. 写出：buildings.json / buildings.csv / campus_geography.json / exclusions
# ----------------------------------------------------------------------------
buildings_doc = {
    "schema_version": "hz-buildings-1.0",
    "title": "浙江树人学院杭州拱宸桥校区 OSM 建筑轮廓基线（南/北校区）",
    "access_date": ACCESS_DATE,
    "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    "disclaimer": "资料复原示意（非测绘）。仅 OSM 几何基线：楼名、类别、层数、高度均待核实。",
    "origin": {"lon": LON0, "lat": LAT0, "local_m": [0.0, 0.0]},
    "coordinate_system": {
        "name": "local_tangent_plane_equirectangular_approx",
        "axes": "+X east, +Y north, +Z up",
        "units": "m",
        "origin_lon": LON0,
        "origin_lat": LAT0,
        "formulas": {
            "x_m": "(lon - origin_lon) * 111320 * cos(radians(origin_lat))",
            "y_m": "(lat - origin_lat) * 110540",
            "inverse_lon": "origin_lon + x_m / (111320 * cos(radians(origin_lat)))",
            "inverse_lat": "origin_lat + y_m / 110540",
        },
    },
    "count": len(buildings),
    "counts_by_campus": {"北校区": sum(1 for b in buildings if b["id"].startswith("HZ-N")), "南校区": sum(1 for b in buildings if b["id"].startswith("HZ-S"))},
    "sort_rule": "各校区独立编号：centroid.lat 降序（北→南），同纬度 centroid.lon 升序（西→东），osm_way_id 升序兜底",
    "ring_convention": "footprint/footprint_local_m/local_polygon 均为闭合环（first==last）、逆时针（CCW）；[lon,lat] 或 [x_m,y_m]",
    "field_aliases": {
        "way_id": "osm_way_id",
        "local_polygon": "footprint_local_m（局部米制闭合环）",
        "local_centroid": "centroid_local_m（局部米制质心 [x,y]）",
        "footprint": "WGS84 闭合环 [[lon,lat],...]",
        "centroid": "WGS84 质心 [lon,lat]",
    },
    "buildings": buildings,
}
with open(DATA / "buildings.json", "w", encoding="utf-8") as f:
    json.dump(buildings_doc, f, ensure_ascii=False, indent=2)
    f.write("\n")

csv_cols = ["id", "name", "name_status", "campus", "category", "osm_way_id", "area_m2", "perimeter_m",
            "levels", "height_m", "centroid_lon", "centroid_lat", "centroid_x_m", "centroid_y_m",
            "bbox_min_lon", "bbox_min_lat", "bbox_max_lon", "bbox_max_lat",
            "bbox_min_x_m", "bbox_min_y_m", "bbox_max_x_m", "bbox_max_y_m",
            "vertex_count", "orientation", "status", "source_url"]
with open(DATA / "buildings.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(csv_cols)
    for b in buildings:
        row = [
            b["id"], b["name"], b["name_status"], b["campus"], b["category"], b["osm_way_id"], b["area_m2"], b["perimeter_m"],
            "" if b["levels"] is None else b["levels"], "" if b["height_m"] is None else b["height_m"],
            b["centroid"][0], b["centroid"][1], b["centroid_local_m"][0], b["centroid_local_m"][1],
            b["bbox_wgs84"]["min_lon"], b["bbox_wgs84"]["min_lat"], b["bbox_wgs84"]["max_lon"], b["bbox_wgs84"]["max_lat"],
            b["bbox_local_m"]["min_x"], b["bbox_local_m"]["min_y"], b["bbox_local_m"]["max_x"], b["bbox_local_m"]["max_y"],
            b["vertex_count"], b["orientation"], b["status"], b["osm_url"],
        ]
        w.writerow(row)

geography = {
    "schema_version": "hz-campus-geography-1.0",
    "title": "浙江树人学院杭州拱宸桥校区（OSM：浙江树人大学南/北校区）地理基线",
    "project": "hangzhou_campus",
    "access_date": ACCESS_DATE,
    "generated_at": generated_at,
    "disclaimer": "资料复原示意（非测绘）。OSM 为开放众包地图，轮廓与面积存在概括/滞后；卫星影像仅用于套合核对，不用于提取或修改几何。",
    "origin_lon": LON0,
    "origin_lat": LAT0,
    "crs": {
        "name": "local_tangent_plane_equirectangular_approx",
        "axes": "+X east, +Y north, +Z up",
        "units": "m",
        "origin_wgs84": {"lon": LON0, "lat": LAT0},
        "origin_local_m": [0.0, 0.0],
        "origin_definition": "两校区 OSM 边界全部顶点的 WGS84 总体包围盒中心（min+max）/2",
        "formulas": {
            "x_m": "(lon - origin_lon) * 111320 * cos(radians(origin_lat))",
            "y_m": "(lat - origin_lat) * 110540",
            "inverse_lon": "origin_lon + x_m / (111320 * cos(radians(origin_lat)))",
            "inverse_lat": "origin_lat + y_m / 110540",
        },
        "notes": "按 data/schema.md 冻结公式；相对精度足够校园级展示，非测绘；OSM 输入经纬度约 1e-7° 分辨率。",
    },
    "bbox_wgs84_all": {"min_lon": MINLON, "min_lat": MINLAT, "max_lon": MAXLON, "max_lat": MAXLAT},
    "stats": stats,
    "sources": [
        {
            "sid": "OSM-2026-12-24",
            "title": "OpenStreetMap Overpass API 提取：杭州校区边界/建筑/道路/景观/设施/命名要素",
            "url": "https://www.openstreetmap.org/",
            "publisher": "OpenStreetMap contributors",
            "access_date": ACCESS_DATE,
            "type": "open_map_data",
            "license": "ODbL 1.0 (© OpenStreetMap contributors)",
            "osm_base_timestamps_utc": {
                "osm_campus_ways.json": campus_raw["osm3s"]["timestamp_osm_base"],
                "osm_buildings.json": buildings_raw["osm3s"]["timestamp_osm_base"],
                "osm_roads.json": roads_raw["osm3s"]["timestamp_osm_base"],
                "osm_landscape.json": landscape_raw["osm3s"]["timestamp_osm_base"],
                "osm_amenities.json": amenities_raw["osm3s"]["timestamp_osm_base"],
                "osm_named.json": named_raw["osm3s"]["timestamp_osm_base"],
            },
            "generator": campus_raw.get("generator"),
            "notes": "原始 JSON 完整保留于 data/raw/osm_*.json；几何仅来自杭州校区范围，不存在杨汛桥数据。",
        },
        {
            "sid": "ESRI-WORLD-IMAGERY-2026-12-24",
            "title": "Esri World Imagery 瓦片底图（z19），仅作 OSM 轮廓套合核对",
            "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer",
            "publisher": "Esri, Vantor, Earthstar Geographics, and the GIS User Community",
            "access_date": ACCESS_DATE,
            "type": "basemap_imagery_for_verification_only",
            "license": "Esri World Imagery 服务条款；版权归原作者/提供方",
            "notes": "仅用于 research/maps/02_satellite_overlay.jpg 核查 OSM 边界和建筑位置；未从影像提取任何坐标或几何，不改变本文件任何 OSM 数值。",
        },
    ],
    "campuses": campuses,
    "buildings": buildings,
    "roads": roads_relevant,
    "roads_named_context_outside": sorted(roads_named_context, key=lambda r: r["osm_way_id"]),
    "leisure": leisure_inside,
    "water": water_inside,
    "waterways": waterways_inside,
    "natural_vegetation": natural_inside,
    "amenities": amenities_inside,
    "named_features": named_features,
    "context_outside": {
        "note": "以下要素均位于 OSM 校区边界之外，仅作方位/环境参考，in_campus=false，不得当成校内设施建模。",
        "leisure": ctx_leisure,
        "water": ctx_water,
        "waterways": ctx_waterways,
        "natural_vegetation": ctx_natural,
        "amenities": sorted(amenities_outside, key=lambda x: (x["osm_type"], x["osm_id"])),
    },
    "building_qc": {
        "rules": exclusions["rules"],
        "summary": exclusions["summary"],
        "accepted_ids": [b["id"] for b in buildings],
        "rejected_inside_campus": rejected_inside,
        "outside_buildings_near_boundary_lt_25m": near_outside,
        "outside_buildings": rejected_outside,
        "exclusions_file": "data/raw/building_exclusions.json",
    },
    "anomalies": anomalies,
    "files": {
        "buildings_json": "data/buildings.json",
        "buildings_csv": "data/buildings.csv",
        "campus_geography_json": "data/campus_geography.json",
        "building_exclusions": "data/raw/building_exclusions.json",
        "raw_osm_dir": "data/raw/",
        "maps_dir": "research/maps/",
    },
    "maps": {
        "01_osm_campus_buildings": {
            "path": "research/maps/01_osm_campus_buildings.png",
            "format": "PNG",
            "size_px": [3960, 4290],
            "generated_by": "data/raw/build_maps.py 01",
            "content": "OSM 南北校区边界、48 栋建筑轮廓及 HZ-N-xx/HZ-S-xx 稳定编号；叠加校内道路与 leisure=pitch 作空间参照；含图例、比例尺、指北针、面积统计。",
            "access_date": ACCESS_DATE,
        },
        "02_satellite_overlay": {
            "path": "research/maps/02_satellite_overlay.jpg",
            "format": "JPEG",
            "size_px": [3400, 3900],
            "generated_by": "data/raw/build_maps.py 02",
            "basemap": "Esri World Imagery, zoom 19, 156 tiles (x 437122–437133, y 215761–215773)",
            "attribution_as_retrieved": "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
            "access_date": ACCESS_DATE,
            "purpose": "仅作 OSM 边界/建筑轮廓位置与形状核对；不从影像提取或修改几何。",
            "notes": "影像先按 Web Mercator 像素定位重采样到与 OSM 相同的局部等距圆柱网格（[-394,394]×[-405,405] m，4 px/m），再叠加 OSM 矢量；日期均为 2026-12-24。",
        },
    },
}
with open(DATA / "campus_geography.json", "w", encoding="utf-8") as f:
    json.dump(geography, f, ensure_ascii=False, indent=2)
    f.write("\n")
with open(RAW / "building_exclusions.json", "w", encoding="utf-8") as f:
    json.dump(exclusions, f, ensure_ascii=False, indent=2)
    f.write("\n")

# ----------------------------------------------------------------------------
# 12. 控制台摘要
# ----------------------------------------------------------------------------
print("origin", LON0, LAT0)
for c in campuses:
    print(f'{c["code"]} {c["name"]} way {c["osm_way_id"]}: area {c["area_m2"]} m2 ({c["area_ha"]} ha), perim {c["perimeter_m"]} m, bbox {c["bbox_wgs84"]}, centroid {c["centroid"]}')
print("buildings", len(buildings), "S", sum(1 for b in buildings if b["id"].startswith("HZ-S")), "N", sum(1 for b in buildings if b["id"].startswith("HZ-N")))
print("areas: total footprint", stats["building_footprint_sum_m2"], "mean", stats["building_footprint_mean_m2"], "median", stats["building_footprint_median_m2"], "min", stats["building_footprint_min_m2"], "max", stats["building_footprint_max_m2"])
for code in ("N", "S"):
    print(f'-- {code} sequence')
    for b in subset(code):
        print(f'  {b["id"]} way {b["osm_way_id"]} area {b["area_m2"]:8.2f} centroid {b["centroid"]} local {b["centroid_local_m"]} verts {b["vertex_count"]}')
print("QC", exclusions["summary"])
print("boundary-touching outside:", [(x["osm_way_id"], list(x["boundary_contact"].keys())) for x in boundary_touching_outside])
print("near outside (<25m from boundary):", [(x["osm_way_id"], x["centroid_to_nearest_campus_boundary_m"]) for x in near_outside])
print("roads relevant", len(roads_relevant), "inside", stats["roads_fully_inside_count"], "named context", len(roads_named_context))
print("leisure inside", len(leisure_inside), "water inside", len(water_inside) + len(waterways_inside), "natural inside", len(natural_inside), "amenities inside", len(amenities_inside))
print("context outside: leisure", len(ctx_leisure), "water", len(ctx_water), "waterways", len(ctx_waterways), "natural", len(ctx_natural), "amenities", len(amenities_outside))
print("done", generated_at)
