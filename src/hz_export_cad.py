# -*- coding: utf-8 -*-
"""Optional CAD deliverables for the Hangzhou Gongchen Bridge campus massing study.

Run:  python src/hz_export_cad.py
  model/hz_campus_massing.step — LOD200 massing: each of the 48 buildings is an independent
        OCC solid (prism from the untouched OSM footprint in local metres, extruded to the
        nominal height), millimetres, world XY = local east/north.  Assembly product names
        carry the stable HZ-* id, colours follow the modelling palette by style family.
  model/hz_campus_site.dxf     — 2D site plan (metres in drawing units), layers for campus
        boundaries, city/campus roads, sports, building outlines + id labels, plazas, trees.
Neither is a construction document: heights/names are schematic/tentative as in GLB/meta.
"""
import os
import sys
import json
import math
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
MODEL = os.path.join(ROOT, "model")
DATA = os.path.join(ROOT, "data")


def load_json(p, d=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _rgb(hx):
    hx = hx.lstrip("#")
    return tuple(int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


STYLE_HEX = {
    "library_landmark": "#cbbfa8", "auditorium": "#b88a78", "canteen": "#c19174", "office_stone": "#b9a98d",
    "office_modern": "#aeb8bd", "lab": "#b98570", "academic_modern": "#b9c2c3", "grandstand": "#dedbd0",
    "arena": "#8a4e40", "dorm_tower": "#d4c8b4", "connector": "#b9ada0",
    "academic_traditional": "#b9a690", "teaching_traditional": "#b58d7d", "dorm_service": "#c2b6a2",
    "ancillary": "#b4aa9c", "gatehouse": "#adb2b0",
}


def export_step(recs, path):
    import cadquery as cq
    assy = cq.Assembly(name="HZ_Campus_GongchenBridge_Massing_LOD200")
    ok = []
    for r in recs:
        bid = r["id"]
        poly = [(float(p[0]) * 1000.0, float(p[1]) * 1000.0) for p in r["footprint_local_m"]]
        if len(poly) >= 2 and abs(poly[0][0] - poly[-1][0]) < 1e-6 and abs(poly[0][1] - poly[-1][1]) < 1e-6:
            poly = poly[:-1]
        if len(poly) < 3:
            continue
        H = float(r.get("height_m") or 18.0) * 1000.0
        try:
            wire = cq.Wire.makePolygon([cq.Vector(x, y, 0.0) for x, y in poly], close=True)
            face = cq.Face.makeFromWires(wire)
            # ensure extruding upward from a properly oriented planar face
            try:
                if face.normalAt().z < 0:
                    face = face.reverse()
            except Exception:
                pass
            solid = cq.Solid.extrudeLinear(face, cq.Vector(0, 0, H))
            hx = STYLE_HEX.get(r.get("style"), "#b9ad9d")
            c = cq.Color(*_rgb(hx), 1.0)
            # ASCII-only PRODUCT name: CadQuery/OCP writes raw Python str to STEP
            # (ISO-10303-21) without \X2\ escaping, which mojibakes non-ASCII names
            # in CAD viewers. Keep the stable HZ id here; Chinese labels live in
            # DXF labels, GLB/meta, and the building schedule.
            assy.add(solid, name=str(bid), color=c)
            ok.append((bid, len(solid.Solids()), round(solid.Volume() / 1e9, 1)))
        except Exception as ex:
            print("[hz_export_cad] STEP skip", bid, ex)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    assy.save(path, exportType="STEP")
    print("[hz_export_cad] STEP wrote", path, os.path.getsize(path), "bytes; solids", len(ok), "all_single_solid", all(n == 1 for _, n, _ in ok))
    return ok


def export_dxf(recs, site, tree_instances, path):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 6  # metres
    msp = doc.modelspace()
    layers = [
        ("00_BOUNDARY", 8), ("01_ROADS_CITY", 8), ("02_ROADS_CAMPUS", 9), ("03_SPORTS", 30), ("04_BUILDINGS", 7),
        ("05_BUILDING_LABELS", 2), ("06_PLAZAS", 42), ("07_TREES", 3), ("08_TRACK", 1), ("09_GATES", 6),
    ]
    for nm, col in layers:
        if nm not in doc.layers:
            doc.layers.add(nm, color=col)
    # campus boundaries
    for nm, b in site.get("boundaries", {}).items():
        ring = b.get("ring_local_m", [])
        if len(ring) >= 3:
            msp.add_lwpolyline([(p[0], p[1]) for p in ring], close=True, dxfattribs={"layer": "00_BOUNDARY"})
    # roads as wide polylines (constant width displayed) + centreline
    major = {"舟山东路", "湖州街", "沈半路", "树人街", "东教路", "衢州东街", "台州路", "景宁巷"}
    for rd in site.get("roads", []):
        pts = rd.get("centerline_local_m") or []
        if len(pts) < 2:
            continue
        nm = rd.get("name") or ""
        w = float(rd.get("width_m") or 4.0)
        hw = rd.get("highway", "")
        if rd.get("inside_campus"):
            layer = "02_ROADS_CAMPUS"
            # draw as two edge polylines for plan readability
            _offset_polyline(msp, pts, w / 2.0, layer)
        else:
            if not (nm in major or (hw in ("primary", "secondary", "tertiary") and w >= 12.0)):
                continue
            _offset_polyline(msp, pts, w / 2.0, "01_ROADS_CITY")
    # sports grounds
    for sp in site.get("sports", []):
        ol = sp.get("outline_local_m")
        if ol and len(ol) >= 3:
            msp.add_lwpolyline([(p[0], p[1]) for p in ol], close=True, dxfattribs={"layer": "03_SPORTS"})
    # explicit north stadium track outline + pitch
    cx, cy, R, h = 306.55, 216.95, 49.05, 40.3
    pts = []
    for k in range(33):
        a = math.pi * k / 32
        pts.append((cx + R * math.cos(a), cy + h + R * math.sin(a)))
    for k in range(33):
        a = math.pi + math.pi * k / 32
        pts.append((cx + R * math.cos(a), cy - h + R * math.sin(a)))
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "08_TRACK"})
    msp.add_lwpolyline([(cx - 34, cy - 52.5), (cx + 34, cy - 52.5), (cx + 34, cy + 52.5), (cx - 34, cy + 52.5)], close=True, dxfattribs={"layer": "08_TRACK"})
    # schematic plazas & axis
    for nm, mat, pts2 in _schematic_plazas():
        msp.add_lwpolyline(pts2, close=True, dxfattribs={"layer": "06_PLAZAS"})
    # gates
    for x, y in ((-33.6, -377.1), (179.6, -11.5)):
        msp.add_circle((x, y), 3.5, dxfattribs={"layer": "09_GATES"})
    # buildings: closed outlines + labels
    for r in recs:
        poly = [(float(p[0]), float(p[1])) for p in r["footprint_local_m"]]
        if len(poly) >= 2 and abs(poly[0][0] - poly[-1][0]) < 1e-6 and abs(poly[0][1] - poly[-1][1]) < 1e-6:
            poly = poly[:-1]
        msp.add_lwpolyline(poly, close=True, dxfattribs={"layer": "04_BUILDINGS"})
        c = r.get("centroid_local_m") or (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
        txt = "%s %s\nL%s H%sm" % (r["id"], r.get("name") or "", r.get("levels"), r.get("height_m"))
        t = msp.add_text(txt.replace("\n", " / "), height=2.6, dxfattribs={"layer": "05_BUILDING_LABELS", "rotation": 0.0})
        try:
            t.set_placement((c[0], c[1]), align=TextEntityAlignment.MIDDLE_CENTER)
        except Exception:
            t.dxf.insert = (c[0], c[1], 0)
    # tree canopies as small circles, colour layer
    for t in tree_instances or []:
        msp.add_circle((float(t["x"]), float(t["y"])), float(t.get("canopy_radius_m") or t.get("canopy_radius") or 2.5), dxfattribs={"layer": "07_TREES"})
    # title block text
    tt = msp.add_text("杭州拱宸桥校区 2D 总平面示意（OSM轮廓 + 资料复原；非测绘/非施工图）  units: metres  north = +Y", height=4.0, dxfattribs={"layer": "05_BUILDING_LABELS"})
    tt.dxf.insert = (-330, -450, 0)
    doc.saveas(path)
    print("[hz_export_cad] DXF wrote", path, os.path.getsize(path), "bytes")


def _offset_polyline(msp, pts, half, layer):
    # draw both edges as simple shifted polylines computed per-vertex miter
    n = len(pts)
    left, right = [], []
    for i in range(n):
        p = pts[i]
        if i == 0:
            dx, dy = pts[1][0] - p[0], pts[1][1] - p[1]
            L = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / L, dx / L
        elif i == n - 1:
            dx, dy = p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]
            L = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / L, dx / L
        else:
            ax, ay = p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]
            bx, by = pts[i + 1][0] - p[0], pts[i + 1][1] - p[1]
            la, lb = math.hypot(ax, ay) or 1.0, math.hypot(bx, by) or 1.0
            n1, n2 = (-ay / la, ax / la), (-by / lb, bx / lb)
            nx, ny = n1[0] + n2[0], n1[1] + n2[1]
            nl = math.hypot(nx, ny) or 1.0
            nx, ny = nx / nl, ny / nl
        left.append((p[0] + nx * half, p[1] + ny * half)); right.append((p[0] - nx * half, p[1] - ny * half))
    msp.add_lwpolyline(left, dxfattribs={"layer": layer})
    msp.add_lwpolyline(right, dxfattribs={"layer": layer})


def _schematic_plazas():
    def ellipse(cx, cy, rx, ry, n=32):
        return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]
    return [
        ("shuren", "plaza", ellipse(-22.0, -172.0, 27.5, 22.5)),
        ("oval", "plaza", ellipse(-37.0, -294.0, 24.0, 10.0)),
        ("canteen", "plaza", ellipse(-199.0, -82.0, 42.0, 15.0)),
        ("arena_plaza", "plaza", [(168, 108), (242, 108), (242, 133.5), (232, 138), (174, 138), (163, 131)]),
        ("south_forecourt", "plaza", [(-62, -379), (-6, -379), (-4, -364), (-10, -352), (-57, -352), (-64, -364)]),
    ]


def main():
    bj = load_json(os.path.join(DATA, "buildings.json"), {})
    nm = load_json(os.path.join(DATA, "name_mapping.json"), {}) or {}
    nmap = nm.get("buildings", {})
    if isinstance(nmap, list):
        nmap = {e.get("id"): e for e in nmap if isinstance(e, dict)}
    recs = []
    for b in bj.get("buildings", []):
        r = dict(b)
        m = nmap.get(b["id"], {}) or {}
        for k in ("name", "category", "levels", "height_m", "style", "status"):
            if m.get(k) is not None:
                r[k] = m[k]
        recs.append(r)
    site = load_json(os.path.join(DATA, "site", "site_features.json"), {}) or {}
    t0 = time.time()
    try:
        res = export_step(recs, os.path.join(MODEL, "hz_campus_massing.step"))
    except Exception as ex:
        import traceback
        print("[hz_export_cad] STEP export failed:", ex)
        traceback.print_exc()
    tree_instances = []
    try:
        meta = load_json(os.path.join(MODEL, "hz_campus_meta.json"), {}) or {}
        tree_instances = meta.get("tree_instances", [])
    except Exception:
        pass
    try:
        export_dxf(recs, site, tree_instances, os.path.join(MODEL, "hz_campus_site.dxf"))
    except Exception as ex:
        import traceback
        print("[hz_export_cad] DXF export failed:", ex)
        traceback.print_exc()
    print("[hz_export_cad] done in", round(time.time() - t0, 2), "s")


if __name__ == "__main__":
    main()
