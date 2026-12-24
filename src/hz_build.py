# -*- coding: utf-8 -*-
"""Procedural, evidence-aware 3D reconstruction of the Zhejiang Shuren
University Gongchenqiao (Hangzhou) campus — model builder.

All geometry is generated from the project's own baseline files:
  data/buildings.json            (Agent B, OSM-derived footprints, local metres)
  data/name_mapping.json         (Lead, names / levels / height / style)
  data/site/site_features.json   (Agent D, roads / sports / entrances / tree candidates)
No geometry, names or coordinates of any other campus project are used.

World frame: +X east, +Y north, +Z up, metres; ground z = 0.
The scene keeps the lightweight Scene/Object3D/Face structure expected by the
CPU preview renderer and GLB exporter (see hz_scene.py).
"""
from __future__ import annotations
import json
import math
import os
import random
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from hz_scene import (  # noqa: E402
    Scene, Object3D, Face, hex_rgb, srgb_to_linear, vadd, vsub, vmul, vdot, vcross, vlen, vnorm,
    signed_area_2d, area_2d, point_in_poly, point_to_poly_dist, dist_point_segment,
    ear_clip, is_convex, oriented_frame,
)

MODEL_DIR = ROOT / "model"
DATA_DIR = ROOT / "data"

ORIGIN_LON = 120.15196745
ORIGIN_LAT = 30.3209689
METERS_PER_DEG_LAT = 110540.0
METERS_PER_DEG_LON = 111320.0 * math.cos(math.radians(ORIGIN_LAT))

# ---------------------------------------------------------------------------
# Material palette — low-saturation realistic architectural visualisation,
# flat PBR metallic-roughness colours only (no external textures).
# ---------------------------------------------------------------------------
PALETTE = [
    # walls / stone
    ("wall_cream", "#ddd4c1", 0.0, 0.88), ("wall_ivory", "#e4ddcf", 0.0, 0.88),
    ("wall_warmstone", "#c8bca5", 0.0, 0.86), ("wall_lightstone", "#d6cdb9", 0.0, 0.86),
    ("wall_lightgrey", "#d2d4d1", 0.0, 0.86), ("wall_white", "#e7e3da", 0.0, 0.88),
    ("wall_sand", "#d0c1a6", 0.0, 0.86), ("wall_terracotta", "#c19174", 0.0, 0.88),
    ("wall_brickrose", "#a8695a", 0.0, 0.88), ("wall_gray", "#aeb2b0", 0.0, 0.86),
    ("wall_coolgray", "#b9c0c2", 0.0, 0.84), ("wall_taupe", "#b2a796", 0.0, 0.86),
    ("wall_redbrick", "#905749", 0.0, 0.88),
    ("stone_base_darkbrown", "#693f35", 0.0, 0.84), ("stone_base_red", "#74443a", 0.0, 0.84),
    ("stone_base_deep", "#583731", 0.0, 0.84), ("brick_red_brown", "#8a4e40", 0.0, 0.86),
    ("brick_red", "#9c5a49", 0.0, 0.86), ("brick_dark", "#6f4037", 0.0, 0.86),
    ("stone_trim", "#d9cfba", 0.0, 0.82), ("stone_trim_light", "#e6ddcb", 0.0, 0.82),
    ("stone_trim_warm", "#c7b89e", 0.0, 0.82), ("stone_trim_red", "#9a5a49", 0.0, 0.84),
    ("stone_pilaster", "#d2c6ad", 0.0, 0.82), ("stone_rib", "#ded5c2", 0.0, 0.80),
    ("stone_spandrel", "#b9ad96", 0.0, 0.82), ("stone_bronze", "#8a6a4c", 0.15, 0.68),
    ("stone_steps", "#c1b8a6", 0.0, 0.86), ("stone_landing", "#d2c8b4", 0.0, 0.86),
    ("stone_coping", "#d8cfbd", 0.0, 0.82), ("stone_plinth", "#8e8474", 0.0, 0.88),
    ("concrete", "#a9a79f", 0.0, 0.90), ("concrete_light", "#c3bfb3", 0.0, 0.90),
    ("concrete_dark", "#85837c", 0.0, 0.90), ("gate_stone", "#b8a88e", 0.0, 0.86),
    ("gate_dark", "#5f4b3e", 0.0, 0.84),
    # roofs
    ("roof_tile", "#4c4f54", 0.0, 0.76), ("roof_tile_alt", "#575a5f", 0.0, 0.76),
    ("roof_tile_2", "#52555a", 0.0, 0.76), ("roof_tile_ridge", "#34373b", 0.0, 0.74),
    ("roof_tile_dark", "#3f4247", 0.0, 0.76), ("roof_slate", "#474b51", 0.0, 0.74),
    ("roof_metal_red", "#7f4036", 0.55, 0.44), ("roof_metal_red_alt", "#8d4a3d", 0.55, 0.44),
    ("roof_metal_red_ridge", "#984f40", 0.55, 0.42), ("roof_metal_dark", "#4a5057", 0.55, 0.46),
    ("roof_silver", "#c2c6c6", 0.60, 0.38), ("roof_silver_dark", "#9ea5a8", 0.55, 0.42),
    ("roof_membrane", "#70767a", 0.0, 0.88), ("roof_gravel", "#98958c", 0.0, 0.92),
    ("roof_terrace", "#a8a297", 0.0, 0.90), ("roof_equipment", "#a1a8aa", 0.45, 0.48),
    ("tank_metal", "#b7c0c3", 0.45, 0.48), ("louver_gray", "#7d868a", 0.25, 0.55),
    ("solar_panel", "#2f4355", 0.35, 0.28), ("solar_frame", "#aab0b3", 0.4, 0.5),
    # glazing / metal / joinery
    ("glass_teal", "#3f7079", 0.10, 0.22), ("glass_teal_light", "#55848a", 0.10, 0.22),
    ("glass_bluegreen", "#4b7d7d", 0.10, 0.22), ("glass_bluegrey", "#5b7485", 0.10, 0.22),
    ("glass_dark", "#31454e", 0.10, 0.24), ("glass_blue_dark", "#2f4654", 0.10, 0.24),
    ("glass_light", "#89adb3", 0.08, 0.20), ("glass_sky", "#b7cfd7", 0.05, 0.20),
    ("glass_door", "#36535e", 0.10, 0.20), ("glass_atrium_alt", "#6f9aa0", 0.08, 0.22),
    ("frame_cream", "#ded8ca", 0.0, 0.72), ("frame_white", "#e8e5dc", 0.0, 0.72),
    ("frame_dark", "#4b5053", 0.2, 0.55), ("frame_bronze", "#6c5b49", 0.35, 0.48),
    ("frame_silver", "#b5b9b6", 0.5, 0.42), ("mullion_silver", "#c3c8c8", 0.5, 0.40),
    ("metal_bronze", "#8f775b", 0.55, 0.42), ("metal_dark", "#4c5155", 0.5, 0.48),
    ("metal_gray", "#8c9498", 0.5, 0.46), ("metal_light", "#b3b9bb", 0.5, 0.44),
    ("metal_galv", "#9fa6aa", 0.5, 0.46), ("ac_unit", "#d3d4ce", 0.0, 0.62),
    ("ac_grille", "#70777a", 0.15, 0.6), ("door_dark", "#3d3834", 0.15, 0.55),
    ("door_wood", "#6a4d3a", 0.0, 0.68), ("railing_panel", "#c6cbca", 0.1, 0.55),
    ("railing_dark", "#565e63", 0.35, 0.48), ("canopy_fabric", "#d6ceba", 0.0, 0.85),
    ("awning_red", "#9c5447", 0.0, 0.8), ("lamp_post", "#4a5054", 0.45, 0.50),
    ("lamp_head", "#3b4044", 0.45, 0.48), ("lamp_glass", "#f0e4c0", 0.0, 0.35),
    ("bench_wood", "#9a7a58", 0.0, 0.78), ("bench_metal", "#4b5054", 0.45, 0.5),
    ("bin_body", "#6b7477", 0.25, 0.6), ("sign_brown", "#6e5040", 0.15, 0.6),
    ("sign_blue", "#3f5f7c", 0.15, 0.55), ("sign_text", "#e5e1d6", 0.0, 0.7),
    ("flag_red", "#b33a31", 0.0, 0.75), ("flag_gold", "#d5aa3a", 0.25, 0.5),
    ("fence_metal", "#7d8589", 0.45, 0.48), ("rock_gray", "#7c7b74", 0.0, 0.9),
    ("rock_dark", "#66645e", 0.0, 0.9),
    # terrain / paving
    ("terrain_urban", "#b3ad9f", 0.0, 0.94), ("terrain_campus", "#93a17c", 0.0, 0.94),
    ("ground_campus", "#9aa77f", 0.0, 0.94), ("ground_campus_pave", "#c4bcaa", 0.0, 0.92),
    ("lawn_green", "#81976b", 0.0, 0.95), ("lawn_green_alt", "#8ea278", 0.0, 0.95),
    ("hedge_green", "#546e4e", 0.0, 0.95), ("hedge_light", "#64805a", 0.0, 0.95),
    ("soil_brown", "#8e7a62", 0.0, 0.95),
    ("road_sidewalk", "#b8b2a5", 0.0, 0.92), ("road_curb", "#9a958a", 0.0, 0.9),
    ("road_asphalt", "#5d6165", 0.0, 0.9), ("road_asphalt_dark", "#52565b", 0.0, 0.9),
    ("road_campus_asphalt", "#6c6e6c", 0.0, 0.9), ("road_campus_path", "#c9bda4", 0.0, 0.9),
    ("road_marking_white", "#dedbd0", 0.0, 0.8), ("road_marking_yellow", "#c7a657", 0.0, 0.8),
    ("plaza_stone", "#c8c0ad", 0.0, 0.9), ("plaza_stone_light", "#d5cebd", 0.0, 0.9),
    ("plaza_accent", "#ac9d84", 0.0, 0.9), ("plaza_dark", "#8f8778", 0.0, 0.9),
    ("plaza_bronze", "#8b7457", 0.1, 0.8), ("paving_walk", "#cbbfa7", 0.0, 0.9),
    ("path_paving", "#c2b397", 0.0, 0.9), ("sports_apron", "#b8b3a4", 0.0, 0.92),
    ("sports_tartan_red", "#b15e52", 0.0, 0.86), ("sports_tartan_red_alt", "#a9554a", 0.0, 0.86),
    ("sports_track_line", "#e7e0d4", 0.0, 0.8), ("sports_green", "#5e8c5b", 0.0, 0.92),
    ("sports_green_alt", "#568252", 0.0, 0.92), ("sports_green_light", "#6e9a68", 0.0, 0.92),
    ("sports_court_blue", "#6689a0", 0.0, 0.86), ("sports_court_green", "#5f8e80", 0.0, 0.86),
    ("sports_court_red", "#aa6559", 0.0, 0.86), ("sports_line", "#ebe6da", 0.0, 0.8),
    ("sports_gray", "#8d9390", 0.0, 0.9),
    # vegetation
    ("leaf_dark", "#415c42", 0.0, 0.92), ("leaf_mid", "#56744b", 0.0, 0.92),
    ("leaf_light", "#6f8d56", 0.0, 0.92), ("leaf_teal", "#4c6e58", 0.0, 0.92),
    ("leaf_olive", "#7e915c", 0.0, 0.92), ("leaf_gold", "#9a9a5c", 0.0, 0.92),
    ("flower_red", "#a5524b", 0.0, 0.9), ("flower_yellow", "#c8aa55", 0.0, 0.9),
    ("trunk", "#6b5846", 0.0, 0.92), ("trunk_dark", "#554638", 0.0, 0.92),
    ("branch", "#6e5947", 0.0, 0.9),
]

MAT_ABSENT = object()


def init_materials(S: Scene):
    for name, hx, metal, rough in PALETTE:
        S.mat(name, hx, metallic=metal, roughness=rough)


def GZ(order: int) -> float:
    """Physical z of a flat semantic layer.  Must be monotonic with `order`
    so that the GPU depth buffer and the painter's-algorithm renderer agree."""
    return round(0.014 * order, 4)


# ---------------------------------------------------------------------------
# Low-level geometry helpers
# ---------------------------------------------------------------------------
def emit(obj: Object3D, mat: str, pts, outline=False):
    """Append a polygon face.  `pts` are world (x,y,z).  Degenerate faces skipped."""
    if len(pts) < 3:
        return
    P = []
    for p in pts:
        q = (float(p[0]), float(p[1]), float(p[2]))
        if not P or (abs(q[0] - P[-1][0]) + abs(q[1] - P[-1][1]) + abs(q[2] - P[-1][2])) > 1e-9:
            P.append(q)
    if len(P) > 3 and (abs(P[0][0] - P[-1][0]) + abs(P[0][1] - P[-1][1]) + abs(P[0][2] - P[-1][2])) < 1e-9:
        P.pop()
    if len(P) < 3:
        return
    # skip zero-area polygons
    n = vcross(vsub(P[1], P[0]), vsub(P[2], P[0]))
    if vlen(n) < 1e-10:
        # test other vertices for collinearity
        ok = False
        for k in range(3, len(P)):
            if vlen(vcross(vsub(P[1], P[0]), vsub(P[k], P[0]))) > 1e-10:
                ok = True
                break
        if not ok:
            return
    obj.faces.append(Face(tuple(P), mat, outline))


def prep_poly(poly, ccw=True):
    pts = [(float(p[0]), float(p[1])) for p in poly]
    # drop closing duplicate
    if len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        pts = pts[:-1]
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-5:
            out.append(p)
    if len(out) > 3 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 1e-5:
        out.pop()
    if ccw and signed_area_2d(out) < 0:
        out.reverse()
    return out


def poly_perimeter(poly):
    return sum(math.hypot(poly[(i + 1) % len(poly)][0] - poly[i][0],
                          poly[(i + 1) % len(poly)][1] - poly[i][1]) for i in range(len(poly)))


def poly_centroid(poly):
    """Area-weighted centroid."""
    a = 0.0
    cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i][0], poly[i][1]
        x1, y1 = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        cr = x0 * y1 - x1 * y0
        a += cr
        cx += (x0 + x1) * cr
        cy += (y0 + y1) * cr
    if abs(a) < 1e-12:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return (cx / (3 * a), cy / (3 * a))


def offset_poly(poly, d):
    """Miter offset of a CCW polygon. d>0 inward, d<0 outward."""
    n = len(poly)
    out = []
    for i in range(n):
        pv = poly[(i - 1) % n]
        cv = poly[i]
        nv = poly[(i + 1) % n]
        e1x, e1y = cv[0] - pv[0], cv[1] - pv[1]
        e2x, e2y = nv[0] - cv[0], nv[1] - cv[1]
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        if l1 < 1e-9 or l2 < 1e-9:
            out.append((cv[0], cv[1]))
            continue
        # inward (left) normals for CCW edges
        n1 = (-e1y / l1, e1x / l1)
        n2 = (-e2y / l2, e2x / l2)
        den = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        if den < 0.12:
            den = 0.12
        mx = (n1[0] + n2[0]) / den
        my = (n1[1] + n2[1]) / den
        ml = math.hypot(mx, my)
        if ml > 3.2:
            mx, my = mx / ml * 3.2, my / ml * 3.2
        out.append((cv[0] + d * mx, cv[1] + d * my))
    return out


def _segments_intersect(a, b, c, d):
    def ccw(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1 = ccw(a, b, c)
    d2 = ccw(a, b, d)
    d3 = ccw(c, d, a)
    d4 = ccw(c, d, b)
    if ((d1 > 1e-9 and d2 < -1e-9) or (d1 < -1e-9 and d2 > 1e-9)) and \
       ((d3 > 1e-9 and d4 < -1e-9) or (d3 < -1e-9 and d4 > 1e-9)):
        return True
    return False


def poly_valid(poly):
    n = len(poly)
    if n < 3:
        return False
    a = signed_area_2d(poly)
    if a <= 1e-4:
        return False
    for i in range(n):
        if math.hypot(poly[i][0] - poly[(i + 1) % n][0], poly[i][1] - poly[(i + 1) % n][1]) < 0.02:
            return False
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = poly[j], poly[(j + 1) % n]
            if _segments_intersect(a1, a2, b1, b2):
                return False
    return True


def unique_ring(poly, eps=0.02):
    out = []
    for p in poly:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def triangulate_up(obj, mat, poly, z, outline=False):
    poly = prep_poly(poly)
    if len(poly) < 3 or abs(signed_area_2d(poly)) < 1e-4:
        return
    for ia, ib, ic in ear_clip(poly):
        a, b, c = poly[ia], poly[ib], poly[ic]
        # ensure upward winding
        cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if cr < 0:
            b, c = c, b
        emit(obj, mat, [(a[0], a[1], z), (b[0], b[1], z), (c[0], c[1], z)], outline)


def extrude_poly(obj, poly, z0, z1, mat, top_mat=None, bottom_mat=None, top=True, bottom=False, outline=False):
    """Extrude CCW poly; walls outward oriented.  Optional top/bottom triangulated."""
    poly = prep_poly(poly)
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        emit(obj, mat, [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)], outline)
    if top:
        if top_mat is not None:
            # top cap material may differ; walls keep mat
            for ia, ib, ic in ear_clip(poly):
                a, b, c = poly[ia], poly[ib], poly[ic]
                cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                if cr < 0:
                    b, c = c, b
                emit(obj, top_mat, [(a[0], a[1], z1), (b[0], b[1], z1), (c[0], c[1], z1)], outline)
        else:
            triangulate_up(obj, mat, poly, z1, outline)
    if bottom:
        for ia, ib, ic in ear_clip(poly):
            a, b, c = poly[ia], poly[ib], poly[ic]
            cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cr > 0:
                b, c = c, b
            emit(obj, bottom_mat or mat, [(a[0], a[1], z0), (b[0], b[1], z0), (c[0], c[1], z0)], outline)


def _wp(p, tx, ty, nx, ny, s, off, z):
    return (p[0] + tx * s + nx * off, p[1] + ty * s + ny * off, z)


def edge_frame(p, q):
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy)
    tx, ty = dx / L, dy / L
    nx, ny = ty, -tx
    return L, tx, ty, nx, ny


def wall_box(obj, mat, p, q, s0, s1, z0, z1, off0, off1, L=None, front=True, top=True, bottom=True, ends=True, outline=False):
    """Box-like element in a wall's local (s along wall, off outward) frame."""
    if s1 - s0 < 1e-4 or z1 - z0 < 1e-4:
        return
    L, tx, ty, nx, ny = edge_frame(p, q)
    def P(s, off, z):
        return _wp(p, tx, ty, nx, ny, s, off, z)
    if front:
        emit(obj, mat, [P(s0, off1, z0), P(s1, off1, z0), P(s1, off1, z1), P(s0, off1, z1)], outline)
    if abs(off1 - off0) > 1e-6:
        if top:
            emit(obj, mat, [P(s0, off0, z1), P(s0, off1, z1), P(s1, off1, z1), P(s1, off0, z1)], outline)
        if bottom:
            emit(obj, mat, [P(s0, off0, z0), P(s1, off0, z0), P(s1, off1, z0), P(s0, off1, z0)], outline)
        if ends:
            emit(obj, mat, [P(s0, off0, z0), P(s0, off1, z0), P(s0, off1, z1), P(s0, off0, z1)], outline)
            emit(obj, mat, [P(s1, off0, z0), P(s1, off0, z1), P(s1, off1, z1), P(s1, off1, z0)], outline)


def wall_rect(obj, mat, p, q, s0, s1, z0, z1, off=0.0, outline=False):
    L, tx, ty, nx, ny = edge_frame(p, q)
    emit(obj, mat, [_wp(p, tx, ty, nx, ny, s0, off, z0), _wp(p, tx, ty, nx, ny, s1, off, z0),
                    _wp(p, tx, ty, nx, ny, s1, off, z1), _wp(p, tx, ty, nx, ny, s0, off, z1)], outline)


def wall_ring_band(obj, poly, z0, z1, off0, off1, mat, top=True, bottom=True, ends=True):
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        wall_box(obj, mat, p, q, 0.0, math.hypot(q[0] - p[0], q[1] - p[1]), z0, z1, off0, off1,
                 front=(off1 > max(off0, 0.0) - 1e-9), top=top and abs(off1 - off0) > 1e-6,
                 bottom=bottom and abs(off1 - off0) > 1e-6, ends=False)


def add_cylinder(obj, mat, cx, cy, z0, z1, r0, r1=None, n=10, top=True, bottom=False, cap_mat=None, outline=False, rot=0.0):
    if r1 is None:
        r1 = r0
    ring0 = [(cx + r0 * math.cos(rot + 2 * math.pi * k / n), cy + r0 * math.sin(rot + 2 * math.pi * k / n), z0) for k in range(n)]
    ring1 = [(cx + r1 * math.cos(rot + 2 * math.pi * k / n), cy + r1 * math.sin(rot + 2 * math.pi * k / n), z1) for k in range(n)]
    for k in range(n):
        a, b = ring0[k], ring0[(k + 1) % n]
        c, d = ring1[(k + 1) % n], ring1[k]
        emit(obj, mat, [a, b, c, d], outline)
    if top:
        emit(obj, cap_mat or mat, list(reversed(ring1)) if False else ring1, outline)
    if bottom:
        emit(obj, mat, list(reversed(ring0)), outline)


def add_ellipsoid(obj, mat, cx, cy, cz, rx, ry, rz, nlat=6, nlon=10, outline=False, phase=0.0):
    """Low-poly UV ellipsoid (used for tree canopies, finials, lamp globes)."""
    rings = []
    for i in range(nlat + 1):
        lat = -math.pi / 2 + math.pi * i / nlat
        r = math.cos(lat)
        z = cz + rz * math.sin(lat)
        ring = []
        for j in range(nlon):
            ang = 2 * math.pi * j / nlon + (phase if i % 2 else 0.0)
            ring.append((cx + rx * r * math.cos(ang), cy + ry * r * math.sin(ang), z))
        rings.append(ring)
    for i in range(nlat):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(nlon):
            a, b = r0[j], r0[(j + 1) % nlon]
            c, d = r1[(j + 1) % nlon], r1[j]
            if i == 0:
                emit(obj, mat, [a, c, d], outline)
            elif i == nlat - 1:
                emit(obj, mat, [a, b, d], outline)
            else:
                emit(obj, mat, [a, b, c], outline)
                emit(obj, mat, [a, c, d], outline)


def add_icosa_blob(obj, mat, cx, cy, cz, rx, ry, rz, seed=0, jitter=0.12, outline=False):
    """Irregular low-poly blob (tree crowns / rocks)."""
    rnd = random.Random(seed)
    t = (1.0 + math.sqrt(5.0)) / 2.0
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
         (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
         (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    pts = []
    for v in V:
        l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
        k = 1.0 + rnd.uniform(-jitter, jitter)
        pts.append((cx + rx * k * v[0] / l, cy + ry * k * v[1] / l, cz + rz * k * v[2] / l))
    for a, b, c in F:
        emit(obj, mat, [pts[a], pts[b], pts[c]], outline)


def box_obj(obj, mat, cx, cy, z0, sx, sy, sz, yaw=0.0, top=True, bottom=False, mats=None, top_mat=None, outline=False):
    """Oriented box: yaw in degrees CCW from +X; sx along local x, sy local y."""
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    hx, hy = sx / 2.0, sy / 2.0
    def P(lx, ly, z):
        return (cx + ca * lx - sa * ly, cy + sa * lx + ca * ly, z)
    c0 = [P(-hx, -hy, z0), P(hx, -hy, z0), P(hx, hy, z0), P(-hx, hy, z0)]
    c1 = [P(-hx, -hy, z0 + sz), P(hx, -hy, z0 + sz), P(hx, hy, z0 + sz), P(-hx, hy, z0 + sz)]
    mats = mats or {}
    emit(obj, mats.get("south", mat), [c0[0], c0[1], c1[1], c1[0]], outline)
    emit(obj, mats.get("east", mat), [c0[1], c0[2], c1[2], c1[1]], outline)
    emit(obj, mats.get("north", mat), [c0[2], c0[3], c1[3], c1[2]], outline)
    emit(obj, mats.get("west", mat), [c0[3], c0[0], c1[0], c1[3]], outline)
    if top:
        emit(obj, top_mat or mats.get("top", mat), c1, outline)
    if bottom:
        emit(obj, mats.get("bottom", mat), [c0[0], c0[3], c0[2], c0[1]], outline)


def circle_poly(cx, cy, rx, ry=None, n=32, rot=0.0, a0=0.0, a1=2 * math.pi):
    if ry is None:
        ry = rx
    full = abs((a1 - a0) - 2 * math.pi) < 1e-9
    cnt = n if full else n + 1
    pts = []
    for k in range(cnt):
        a = a0 + (a1 - a0) * k / n + rot
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    if signed_area_2d(pts) < 0:
        pts.reverse()
    return pts


def rect_poly(cx, cy, w, h, yaw=0.0):
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for lx, ly in [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]:
        out.append((cx + ca * lx - sa * ly, cy + sa * lx + ca * ly))
    return out


# ---------------------------------------------------------------------------
# Roofs
# ---------------------------------------------------------------------------
def roof_plan(poly, overhang=0.7, n_rings=3):
    """Compute eave overhang ring and a sequence of inward-offset rings that
    collapse toward a ridge or a small crown (hip / pyramid / pavilion)."""
    poly = prep_poly(poly)
    O = None
    used_ov = 0.0
    for fac in (1.0, 0.8, 0.6, 0.4, 0.25, 0.0):
        ov = overhang * fac
        cand = offset_poly(poly, -ov)
        if poly_valid(cand) and abs(signed_area_2d(cand)) > area_2d(poly) * 0.8:
            O = cand
            used_ov = ov
            break
    if O is None:
        O = poly
        used_ov = 0.0
    base = 2.0 * abs(signed_area_2d(O)) / max(1e-6, poly_perimeter(O))
    factors = [1.0, 0.995, 0.99, 0.985, 0.98, 0.975, 0.97, 0.965, 0.96, 0.955, 0.95, 0.94, 0.93,
               0.92, 0.91, 0.90, 0.88, 0.86, 0.84, 0.82, 0.80, 0.78, 0.76, 0.74, 0.72, 0.70,
               0.68, 0.66, 0.64, 0.62, 0.60, 0.58, 0.56, 0.54, 0.52, 0.50, 0.46, 0.42, 0.38, 0.34, 0.30]
    for fac in factors:
        R = base * fac
        rings = []
        good = True
        collapsed = False
        for j in range(1, n_rings + 1):
            d = R * j / n_rings
            pj = offset_poly(O, d)
            uq = unique_ring(pj, 0.03)
            if j == n_rings and len(uq) <= 2:
                collapsed = True
                rings.append(pj)
                continue
            if not poly_valid(pj):
                good = False
                break
            rings.append(pj)
        if good and len(rings) == n_rings:
            # non-final rings must have meaningful area; final either valid or collapsed
            if not collapsed and abs(signed_area_2d(rings[-1])) < 0.2:
                continue
            return {"poly": poly, "outer": O, "overhang": used_ov, "R": R, "rings": rings,
                    "collapsed": collapsed, "n_rings": n_rings}
    # very defensive fallback: small tent
    R = base * 0.25
    rings = [offset_poly(O, R * j / n_rings) for j in range(1, n_rings + 1)]
    return {"poly": poly, "outer": O, "overhang": used_ov, "R": R, "rings": rings,
            "collapsed": False, "n_rings": n_rings}


def ring_roof(obj, plan, eave_z, ridge_z, mats, fascia_mat=None, curve=1.0, ridge_w=0.42,
              ridge_mat="roof_tile_ridge", finial_mat=None, cap_mat=None):
    """Build a hipped / pitched roof surface from a roof_plan."""
    O = plan["outer"]
    rings = plan["rings"]
    n_rings = plan["n_rings"]
    rise = ridge_z - eave_z
    if fascia_mat:
        n = len(O)
        for i in range(n):
            p, q = O[i], O[(i + 1) % n]
            emit(obj, fascia_mat, [(p[0], p[1], eave_z - 0.26), (q[0], q[1], eave_z - 0.26),
                                   (q[0], q[1], eave_z + 0.03), (p[0], p[1], eave_z + 0.03)])
    prev = O
    zprev = eave_z
    m = len(O)
    if isinstance(mats, str):
        mats_list = [mats]
    else:
        mats_list = list(mats)
    for j, ring in enumerate(rings):
        t = (j + 1) / n_rings
        z = eave_z + rise * (t ** curve)
        mat = mats_list[min(j, len(mats_list) - 1)]
        for i in range(m):
            a, b = prev[i], prev[(i + 1) % m]
            c, d = ring[(i + 1) % m], ring[i]
            emit(obj, mat, [(a[0], a[1], zprev), (b[0], b[1], zprev), (c[0], c[1], z), (d[0], d[1], z)])
        prev = ring
        zprev = z
    last = rings[-1]
    last_area = abs(signed_area_2d(last))
    if plan.get("collapsed") or last_area < 0.8:
        uq = unique_ring(last, 0.05)
        if len(uq) == 2:
            ax, ay = uq[0]
            bx, by = uq[1]
            d = math.hypot(bx - ax, by - ay)
            if d > 0.8:
                yaw = math.degrees(math.atan2(by - ay, bx - ax))
                box_obj(obj, ridge_mat, (ax + bx) / 2, (ay + by) / 2, ridge_z - 0.04, d + 0.24, ridge_w, 0.20,
                        yaw=yaw, top=True, bottom=False)
        elif len(uq) == 1:
            cx, cy = uq[0]
            add_cylinder(obj, finial_mat or ridge_mat, cx, cy, ridge_z - 0.05, ridge_z + 0.28, 0.34, 0.06, n=8, top=True)
            add_cylinder(obj, finial_mat or ridge_mat, cx, cy, ridge_z + 0.28, ridge_z + 0.62, 0.07, 0.02, n=6, top=True)
    elif last_area > 2.0:
        # crown cap of a truncated pitched roof
        triangulate_up(obj, cap_mat or mats_list[-1], last, ridge_z)
    return {"eave_z": eave_z, "ridge_z": ridge_z, "run_R": plan["R"]}


# ---------------------------------------------------------------------------
# Windows, curtain walls, balcony / AC details
# ---------------------------------------------------------------------------
def add_window(obj, p, q, s, w, z0, z1, glass, frame="frame_dark", reveal="frame_dark",
               sill_mat="stone_trim", mull=1, transom=1, sill_depth=0.13, reveal_pad=0.07,
               reveal_off=0.028, glass_off=0.062, frame_off=0.10, sill=True, head=False,
               outline=False):
    if w < 0.3 or z1 - z0 < 0.25:
        return
    s0, s1 = s - w / 2.0, s + w / 2.0
    if reveal:
        wall_rect(obj, reveal, p, q, s0 - reveal_pad, s1 + reveal_pad, z0 - reveal_pad, z1 + reveal_pad, reveal_off, outline)
    wall_rect(obj, glass, p, q, s0, s1, z0, z1, glass_off, outline)
    bar_w = max(0.04, min(0.075, w * 0.045))
    for k in range(1, mull + 1):
        sc = s0 + w * k / (mull + 1)
        wall_rect(obj, frame, p, q, sc - bar_w / 2, sc + bar_w / 2, z0, z1, frame_off)
    for k in range(1, transom + 1):
        zc = z0 + (z1 - z0) * k / (transom + 1)
        wall_rect(obj, frame, p, q, s0, s1, zc - bar_w / 2, zc + bar_w / 2, frame_off + 0.006)
    if sill and sill_mat:
        wall_box(obj, sill_mat, p, q, s0 - 0.11, s1 + 0.11, z0 - 0.105, z0, 0.0, sill_depth, top=True, bottom=True, ends=True)
    if head and frame:
        wall_rect(obj, frame, p, q, s0 - 0.05, s1 + 0.05, z1, z1 + 0.055, frame_off)


def curtain_grid(obj, p, q, s0, s1, z0, z1, col_bounds, row_bounds, glasses, frame_mat,
                 glass_off=0.055, frame_off=0.105, mull_w=0.085, transom_w=0.075, seed=0,
                 vertical=True, horizontal=True, outline=False):
    """Glazed curtain wall grid; col_bounds are absolute s (along wall), row_bounds absolute z."""
    for i in range(len(col_bounds) - 1):
        for j in range(len(row_bounds) - 1):
            g = glasses[(i * 5 + j * 3 + seed * 7 + (i * j) % 3) % len(glasses)]
            wall_rect(obj, g, p, q, col_bounds[i] + 0.01, col_bounds[i + 1] - 0.01,
                      row_bounds[j] + 0.01, row_bounds[j + 1] - 0.01, glass_off, outline)
    if vertical:
        for s in col_bounds:
            wall_rect(obj, frame_mat, p, q, s - mull_w / 2, s + mull_w / 2, z0, z1, frame_off)
    if horizontal:
        for z in row_bounds:
            wall_rect(obj, frame_mat, p, q, s0, s1, z - transom_w / 2, z + transom_w / 2, frame_off + 0.004)


def add_balcony(obj, p, q, sc, w, zfloor, depth=0.95, mat_slab="concrete_light",
                mat_rail="railing_panel", mat_top="railing_dark"):
    s0, s1 = sc - w / 2.0, sc + w / 2.0
    wall_box(obj, mat_slab, p, q, s0, s1, zfloor - 0.14, zfloor, 0.0, depth, top=True, bottom=True, ends=True)
    wall_rect(obj, mat_rail, p, q, s0 + 0.03, s1 - 0.03, zfloor + 0.02, zfloor + 0.99, depth - 0.035)
    wall_box(obj, mat_top, p, q, s0, s1, zfloor + 0.99, zfloor + 1.06, depth - 0.085, depth + 0.03, top=True, bottom=True, ends=True)
    L, tx, ty, nx, ny = edge_frame(p, q)
    for s_e in (s0, s1):
        a = _wp(p, tx, ty, nx, ny, s_e, 0.02, zfloor)
        b = _wp(p, tx, ty, nx, ny, s_e, depth - 0.04, zfloor)
        c = _wp(p, tx, ty, nx, ny, s_e, depth - 0.04, zfloor + 0.99)
        d = _wp(p, tx, ty, nx, ny, s_e, 0.02, zfloor + 0.99)
        emit(obj, mat_rail, [a, b, c, d] if s_e == s0 else [b, a, d, c])
        # side top rail
        wall_box(obj, mat_top, p, q, s_e - 0.025, s_e + 0.025, zfloor + 0.99, zfloor + 1.06, 0.0, depth, top=True, bottom=False, ends=True)


def add_ac_unit(obj, p, q, sc, z0, w=0.88, h=0.56, depth=0.34, mat="ac_unit"):
    wall_box(obj, mat, p, q, sc - w / 2, sc + w / 2, z0, z0 + h, 0.0, depth, top=True, bottom=True, ends=True)
    # grille panel
    wall_rect(obj, "ac_grille", p, q, sc - w / 2 + 0.07, sc + w / 2 - 0.07, z0 + 0.08, z0 + h - 0.08, depth + 0.006)


def add_canopy_posts(obj, p, q, s0, s1, depth, z_top, n_posts=2, post_mat="metal_dark", radius=0.12, z_base=0.0):
    """Slender posts along the outer edge of a projecting canopy (round posts)."""
    L, tx, ty, nx, ny = edge_frame(p, q)
    for k in range(n_posts):
        s = s0 + (s1 - s0) * (k + 0.5) / n_posts
        c = _wp(p, tx, ty, nx, ny, s, depth, 0.0)
        add_cylinder(obj, post_mat, c[0], c[1], z_base, z_top, radius, radius * 0.9, n=8, top=False)


# ---------------------------------------------------------------------------
# Portico (traditional teaching buildings / auditorium variant)
# ---------------------------------------------------------------------------
def portico_frame(p, q, sc):
    L, tx, ty, nx, ny = edge_frame(p, q)
    return {"p": p, "q": q, "tx": tx, "ty": ty, "nx": nx, "ny": ny, "L": L, "sc": sc}


def pf_pt(fr, s_off, d_out, z):
    """Point in portico local frame: s_off along wall tangent from sc, d_out outward from wall."""
    return (fr["p"][0] + fr["tx"] * (fr["sc"] + s_off) + fr["nx"] * d_out,
            fr["p"][1] + fr["ty"] * (fr["sc"] + s_off) + fr["ny"] * d_out, z)


def pf_box(obj, mat, fr, s0, s1, d0, d1, z0, z1, top=True, bottom=False, ends=True, top_mat=None, outline=False):
    """Oriented box in portico frame (s along wall, d outward)."""
    # local x along t, local y along ??? We construct explicit faces with outward normals.
    A = lambda s, d, z: pf_pt(fr, s, d, z)
    # front (d=d1) faces outward n
    emit(obj, mat, [A(s0, d1, z0), A(s1, d1, z0), A(s1, d1, z1), A(s0, d1, z1)], outline)
    # back (d=d0) faces -n
    emit(obj, mat, [A(s1, d0, z0), A(s0, d0, z0), A(s0, d0, z1), A(s1, d0, z1)], outline)
    if ends:
        emit(obj, mat, [A(s0, d0, z0), A(s0, d1, z0), A(s0, d1, z1), A(s0, d0, z1)], outline)
        emit(obj, mat, [A(s1, d1, z0), A(s1, d0, z0), A(s1, d0, z1), A(s1, d1, z1)], outline)
    if top:
        emit(obj, top_mat or mat, [A(s0, d0, z1), A(s1, d0, z1), A(s1, d1, z1), A(s0, d1, z1)], outline)
    if bottom:
        emit(obj, mat, [A(s0, d0, z0), A(s0, d1, z0), A(s1, d1, z0), A(s1, d0, z0)], outline)


def add_classical_portico(obj, fr, width=8.4, proj=3.1, platform_z=0.60, ent_z=6.9, roof_rise=1.55,
                         wall_mat="wall_ivory", trim_mat="stone_trim", column_mat="stone_trim_light",
                         frieze_mat="brick_red_brown", tile_mats=("roof_tile", "roof_tile_alt", "roof_tile_ridge"),
                         door_mat="glass_door", frame_mat="frame_bronze", depth_scale=1.0, n_columns=4,
                         col_radius=0.305, pedestal=0.86, door_width=None, n_steps=3, tread=0.34,
                         step_margin=1.05, platform_mat="stone_landing", platform_thick=0.0):
    W = width
    # platform slab
    pf_box(obj, trim_mat, fr, -W / 2 - 0.15, W / 2 + 0.15, -0.05, proj + 0.05, 0.0, platform_z, top=True, bottom=False)
    pf_box(obj, "stone_landing", fr, -W / 2 - 0.05, W / 2 + 0.05, 0.0, proj - 0.03, platform_z, platform_z + 0.035, top=True, bottom=False, ends=False)
    # steps descending outward
    rise = platform_z / (n_steps + 1)
    step_half = W / 2 - step_margin
    for i in range(1, n_steps + 1):
        top_z = platform_z - i * rise
        d0 = proj + (i - 1) * tread
        d1 = proj + i * tread + 0.02
        pf_box(obj, "stone_steps", fr, -step_half, step_half, d0, d1, 0.0, top_z, top=True, bottom=False, ends=True)
    # columns
    margin = max(0.85, pedestal * 0.5 + col_radius * 2.1)
    if n_columns <= 1:
        col_positions = [0.0]
    else:
        col_positions = [-W / 2 + margin + k * (W - 2 * margin) / (n_columns - 1) for k in range(n_columns)]
    col_d = proj - 0.55
    for so in col_positions:
        c = pf_pt(fr, so, col_d, 0.0)
        # pedestal
        box_obj(obj, trim_mat, c[0], c[1], platform_z, pedestal, pedestal, 0.26, yaw=math.degrees(math.atan2(fr["ty"], fr["tx"])), top=True)
        add_cylinder(obj, column_mat, c[0], c[1], platform_z + 0.26, ent_z - 0.22, col_radius, col_radius * 0.87, n=12, top=False)
        # capital
        box_obj(obj, trim_mat, c[0], c[1], ent_z - 0.22, pedestal * 0.95, pedestal * 0.95, 0.22, yaw=math.degrees(math.atan2(fr["ty"], fr["tx"])), top=True)
    # entablature
    pf_box(obj, trim_mat, fr, -W / 2 - 0.35, W / 2 + 0.35, -0.12, proj + 0.32, ent_z, ent_z + 0.78, top=True, bottom=True)
    pf_box(obj, frieze_mat, fr, -W / 2 - 0.35 + 0.12, W / 2 + 0.35 - 0.12, proj + 0.32, proj + 0.36, ent_z + 0.16, ent_z + 0.52, top=False, bottom=False, ends=False)
    pf_box(obj, trim_mat, fr, -W / 2 - 0.55, W / 2 + 0.55, -0.18, proj + 0.52, ent_z + 0.78, ent_z + 1.0, top=True, bottom=True)
    # small gabled roof over the portico
    eave = ent_z + 1.0
    # rectangle in world coordinates, CCW
    rect = [pf_pt(fr, -W / 2 - 0.45, -0.10, 0.0)[:2], pf_pt(fr, W / 2 + 0.45, -0.10, 0.0)[:2],
            pf_pt(fr, W / 2 + 0.45, proj + 0.42, 0.0)[:2], pf_pt(fr, -W / 2 - 0.45, proj + 0.42, 0.0)[:2]]
    if signed_area_2d(rect) < 0:
        rect.reverse()
    plan = roof_plan(rect, overhang=0.22, n_rings=3)
    ring_roof(obj, plan, eave, eave + roof_rise, tile_mats, fascia_mat=trim_mat, ridge_w=0.28)
    # portal surround + glazed double door on the wall
    p, q = fr["p"], fr["q"]
    sc = fr["sc"]
    dw = door_width if door_width is not None else min(3.1, W - 3.2)
    dh = 3.25
    dh = min(3.25, max(2.4, ent_z - platform_z - 2.4))
    wall_rect(obj, trim_mat, p, q, sc - dw / 2 - 0.36, sc + dw / 2 + 0.36, platform_z, platform_z + dh + 0.48, 0.13)
    wall_rect(obj, trim_mat, p, q, sc - dw / 2 - 0.16, sc + dw / 2 + 0.16, platform_z + dh + 0.06, platform_z + dh + 0.36, 0.145)
    wall_rect(obj, "stone_plinth", p, q, sc - dw / 2 - 0.08, sc + dw / 2 + 0.08, platform_z, platform_z + dh, 0.17)
    wall_rect(obj, door_mat, p, q, sc - dw / 2, sc + dw / 2, platform_z + 0.02, platform_z + dh - 0.05, 0.20)
    # door frame, transom and mullions
    fmw = 0.09
    n_door_panels = 4 if dw >= 3.8 else 2
    door_divisions = [(-dw / 2) + dw * k / n_door_panels for k in range(n_door_panels + 1)]
    for so in door_divisions:
        wall_box(obj, frame_mat, p, q, sc + so - fmw / 2, sc + so + fmw / 2, platform_z, platform_z + dh, 0.20, 0.245, top=True, bottom=False, ends=True)
    wall_box(obj, frame_mat, p, q, sc - dw / 2 - fmw, sc + dw / 2 + fmw, platform_z + dh - fmw, platform_z + dh, 0.20, 0.25, top=True, bottom=True, ends=True)
    transom_z = platform_z + min(2.65, dh * 0.74)
    wall_box(obj, frame_mat, p, q, sc - dw / 2 - fmw, sc + dw / 2 + fmw, transom_z, transom_z + fmw, 0.20, 0.25, top=True, bottom=True, ends=True)
    # two door handles (small bronze bars)
    for so in (-0.12 - (0.0 if n_door_panels == 2 else 0.0), 0.12):
        wall_box(obj, "metal_bronze", p, q, sc + so - 0.025, sc + so + 0.025, platform_z + 1.05, platform_z + 1.45, 0.24, 0.29, top=True, bottom=True, ends=True)
    return {"ent_z": ent_z, "roof_top": eave + roof_rise + 0.2}


def add_flat_entrance_portal(obj, p, q, sc, width=10.0, height=3.6, platform_z=0.55, proj=1.4,
                             portal_mat="stone_trim_light", door_mat="glass_door", frame_mat="frame_bronze",
                             canopy_mat="roof_silver_dark", steps_mat="stone_steps", n_steps=3):
    """Modern/lab entrance: projecting stone portal frame, glazed doors, flat canopy, steps."""
    W = width
    hw = W / 2.0
    # steps / landing in wall frame using d outward
    L, tx, ty, nx, ny = edge_frame(p, q)
    fr = {"p": p, "q": q, "tx": tx, "ty": ty, "nx": nx, "ny": ny, "L": L, "sc": sc}
    pf_box(obj, steps_mat, fr, -hw - 0.5, hw + 0.5, -0.06, proj + 0.45, 0.0, platform_z, top=True, bottom=False)
    rise = platform_z / (n_steps + 1)
    tread = 0.36
    for i in range(1, n_steps + 1):
        top_z = platform_z - i * rise
        pf_box(obj, steps_mat, fr, -hw - 0.1, hw + 0.1, proj + 0.45 + (i - 1) * tread, proj + 0.45 + i * tread + 0.02, 0.0, top_z, top=True, bottom=False, ends=True)
    # projecting portal surround
    pw = 0.55
    pf_box(obj, portal_mat, fr, -hw - pw, -hw, -0.05, proj, platform_z, platform_z + height + 0.55, top=True, bottom=False)
    pf_box(obj, portal_mat, fr, hw, hw + pw, -0.05, proj, platform_z, platform_z + height + 0.55, top=True, bottom=False)
    pf_box(obj, portal_mat, fr, -hw - pw, hw + pw, -0.05, proj, platform_z + height, platform_z + height + 0.62, top=True, bottom=True)
    # recessed glass doors
    wall_rect(obj, frame_mat, p, q, sc - hw, sc + hw, platform_z, platform_z + height, 0.09)
    wall_rect(obj, door_mat, p, q, sc - hw + 0.12, sc + hw - 0.12, platform_z + 0.04, platform_z + height - 0.10, 0.12)
    n_m = max(2, int(W / 1.35))
    for k in range(1, n_m):
        sm = sc - hw + W * k / n_m
        wall_box(obj, frame_mat, p, q, sm - 0.055, sm + 0.055, platform_z, platform_z + height, 0.12, 0.19, top=True, bottom=False, ends=True)
    wall_box(obj, frame_mat, p, q, sc - hw, sc + hw, platform_z + min(2.35, height * 0.68), platform_z + min(2.35, height * 0.68) + 0.10, 0.12, 0.19, top=True, bottom=True, ends=True)
    # canopy
    pf_box(obj, canopy_mat, fr, -hw - 0.75, hw + 0.75, 0.0, proj + 0.9, platform_z + height + 0.62, platform_z + height + 0.80, top=True, bottom=True)
    return fr


def floor_bands(levels, z0, z1, ground_factor=1.24):
    levels = max(1, int(levels))
    total = z1 - z0
    units = (levels - 1) + ground_factor
    gh = total * ground_factor / units
    uh = total / units
    bands = []
    z = z0
    for i in range(levels):
        h = gh if i == 0 else uh
        bands.append((z, z + h))
        z += h
    return bands


def floor_bands_h(levels, z0, z1, ground_factor=1.24):
    """Same storey rhythm as floor_bands but returned as (storey_base_z, storey_height)."""
    return [(a, b - a) for (a, b) in floor_bands(levels, z0, z1, ground_factor=ground_factor)]


def glass_pick(bay_i, floor_i, palette=("glass_dark", "glass_teal", "glass_bluegrey", "glass_teal_light")):
    idx = (bay_i * 17 + floor_i * 31 + (bay_i // 3) * 5) % len(palette)
    return palette[idx]


def select_edge(poly, ndir, min_len=4.0, prefer=None):
    """Index of the CCW edge whose outward normal best matches ndir (unit-like)."""
    nl = math.hypot(ndir[0], ndir[1])
    ndx, ndy = ndir[0] / nl, ndir[1] / nl
    best = None
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        L, tx, ty, nx, ny = edge_frame(p, q)
        if L < min_len:
            continue
        dot = nx * ndx + ny * ndy
        if dot < 0.62:
            continue
        score = dot * 10 + min(L, 60) * 0.03
        if prefer is not None:
            # prefer edges near a world point (lower distance is better)
            midx, midy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            score -= math.hypot(midx - prefer[0], midy - prefer[1]) * 0.02
        if best is None or score > best[0]:
            best = (score, i)
    return best[1] if best else None


# ===========================================================================
# BUILDING TYPOLOGIES
# ===========================================================================
PORTICO_SPECS = {
    "HZ-S-25": {"ndir": (1, 0), "min_len": 12.0, "width": 9.2, "proj": 3.4, "ent_z": 7.2, "roof_rise": 1.75},
    "HZ-S-26": {"ndir": (-1, 0), "min_len": 12.0, "width": 9.2, "proj": 3.4, "ent_z": 7.2, "roof_rise": 1.75},
    "HZ-S-27": {"ndir": (1, 0), "min_len": 8.0, "width": 8.2, "proj": 3.1, "ent_z": 6.8, "roof_rise": 1.65},
    "HZ-S-28": {"ndir": (-1, 0), "min_len": 8.0, "width": 8.2, "proj": 3.1, "ent_z": 6.8, "roof_rise": 1.65},
    "HZ-S-31": {"ndir": (-1, 0), "min_len": 8.0, "width": 8.8, "proj": 3.2, "ent_z": 7.0, "roof_rise": 1.7},
    "HZ-S-32": {"ndir": (1, 0), "min_len": 8.0, "width": 8.8, "proj": 3.2, "ent_z": 7.0, "roof_rise": 1.7},
}

TRADITIONAL_SCHEMES = [
    {"wall": "wall_ivory", "base": "stone_base_darkbrown", "trim": "stone_trim", "frieze": "brick_red_brown",
     "pilaster": "wall_cream", "frame": "frame_cream", "reveal": "frame_cream", "sill": "stone_trim", "plinth": "stone_base_deep",
     "tiles": ("roof_tile", "roof_tile_alt", "roof_tile_2", "roof_tile_ridge")},
    {"wall": "wall_cream", "base": "stone_base_red", "trim": "stone_trim_warm", "frieze": "brick_red_brown",
     "pilaster": "wall_ivory", "frame": "frame_cream", "reveal": "frame_cream", "sill": "stone_trim_warm", "plinth": "stone_base_deep",
     "tiles": ("roof_slate", "roof_tile_alt", "roof_tile_2", "roof_tile_ridge")},
    {"wall": "wall_lightstone", "base": "brick_red_brown", "trim": "stone_trim_light", "frieze": "stone_trim_red",
     "pilaster": "wall_lightstone", "frame": "frame_cream", "reveal": "frame_cream", "sill": "stone_trim_light", "plinth": "brick_dark",
     "tiles": ("roof_tile_dark", "roof_tile", "roof_tile_alt", "roof_tile_ridge")},
]


def _id_seed(bid):
    return sum((i + 1) * ord(c) for i, c in enumerate(bid))


def build_traditional(S, obj, rec, log=None):
    """Traditional grey-tile pitched-roof campus building (academic / teaching)."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec["height_m"])
    lv = int(rec["levels"])
    seed = _id_seed(bid)
    rnd = random.Random(seed)
    big = lv >= 5 or area_2d(poly) > 900
    scheme = TRADITIONAL_SCHEMES[seed % len(TRADITIONAL_SCHEMES)]
    if bid in ("HZ-S-25", "HZ-S-26", "HZ-S-27", "HZ-S-28", "HZ-S-31", "HZ-S-32"):
        scheme = TRADITIONAL_SCHEMES[1] if bid in ("HZ-S-25", "HZ-S-27", "HZ-S-31") else TRADITIONAL_SCHEMES[0]
    overhang = 0.78 if big else 0.58
    slope = 0.70 if big else 0.64
    plan = roof_plan(poly, overhang=overhang, n_rings=3)
    R = plan["R"]
    eave = H - slope * R
    # keep sane wall height relative to requested total volume height
    if eave < H * 0.60:
        eave = H * 0.60
    if eave > H - 1.7:
        eave = H - 1.7
    if log is not None:
        log.append("%s traditional: R=%.2f overhang=%.2f collapsed=%s eave=%.2f ridge=%.2f (H=%.1f)" %
                   (bid, R, plan["overhang"], plan["collapsed"], eave, H, H))
    baseH = {6: 4.45, 5: 4.05, 4: 3.55, 3: 3.45, 2: 3.30, 1: 3.1}.get(lv, 3.8)
    baseH = min(baseH, eave * 0.36)
    # --- walls
    extrude_poly(obj, poly, 0.0, baseH, scheme["base"], top=False)
    extrude_poly(obj, poly, baseH, eave, scheme["wall"], top=False)
    plinth = offset_poly(poly, -0.34)
    if poly_valid(plinth):
        extrude_poly(obj, plinth, 0.0, 0.95, scheme["plinth"], top=True)
        extrude_poly(obj, offset_poly(poly, -0.40), 0.95, 1.10, scheme["trim"], top=True)
    # --- horizontal mouldings
    wall_ring_band(obj, poly, baseH - 0.16, baseH + 0.24, 0.0, 0.20, scheme["frieze"], top=True, bottom=True, ends=False)
    wall_ring_band(obj, poly, baseH + 0.24, baseH + 0.32, 0.0, 0.125, scheme["trim"], top=True, bottom=True, ends=False)
    bands = floor_bands(lv, 0.0, eave, ground_factor=1.26 if lv >= 5 else 1.20)
    for i in range(1, lv):
        zb = bands[i][0]
        wall_ring_band(obj, poly, zb - 0.055, zb + 0.055, 0.0, 0.075 if big else 0.06, scheme["trim"], top=True, bottom=False, ends=False)
    # bedroom / ground-level belt shadow line
    wall_ring_band(obj, poly, 2.55, 2.63, 0.0, 0.035, scheme["base"], top=False, bottom=False, ends=False)
    # cornice & frieze under eaves
    wall_ring_band(obj, poly, eave - 0.92, eave - 0.52, 0.0, 0.13, scheme["frieze"], top=True, bottom=True, ends=False)
    wall_ring_band(obj, poly, eave - 0.52, eave - 0.02, 0.0, 0.34, scheme["trim"], top=True, bottom=True, ends=False)
    # --- portico or modest entrance
    skip = defaultdict(list)
    pspec = PORTICO_SPECS.get(bid)
    frame = None
    if pspec is not None:
        ei = select_edge(poly, pspec["ndir"], min_len=pspec["min_len"])
        if ei is None:
            ei = select_edge(poly, pspec["ndir"], min_len=4.0)
        p, q = poly[ei], poly[(ei + 1) % len(poly)]
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        sc = L * 0.5
        fr = portico_frame(p, q, sc)
        add_classical_portico(obj, fr, width=pspec["width"], proj=pspec["proj"], platform_z=0.62,
                              ent_z=pspec["ent_z"], roof_rise=pspec["roof_rise"], wall_mat=scheme["wall"],
                              trim_mat=scheme["trim"], column_mat=scheme["pilaster"], frieze_mat=scheme["frieze"],
                              tile_mats=scheme["tiles"], depth_scale=1.0)
        skip[ei].append((sc - pspec["width"] / 2.0 - 0.3, sc + pspec["width"] / 2.0 + 0.3))
    else:
        ei = select_edge(poly, (0, -1), min_len=5.0)
        if ei is None:
            ei = max(range(len(poly)), key=lambda i: math.hypot(poly[(i + 1) % len(poly)][0] - poly[i][0], poly[(i + 1) % len(poly)][1] - poly[i][1]))
        p, q = poly[ei], poly[(ei + 1) % len(poly)]
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        # avoid the exact corner: pick an interior position
        Wp = min(5.4 if big else 3.2, max(2.4, L * 0.34))
        sc = L * 0.5
        fr = add_flat_entrance_portal(obj, p, q, sc, width=Wp, height=3.05 if big else 2.75,
                                      platform_z=0.42 if big else 0.24, proj=0.95 if big else 0.55,
                                      portal_mat=scheme["trim"], door_mat="glass_door", frame_mat="frame_bronze",
                                      canopy_mat="roof_silver_dark" if big else scheme["trim"],
                                      steps_mat="stone_steps", n_steps=2 if big else 1)
        skip[ei].append((sc - Wp / 2.0 - 0.25, sc + Wp / 2.0 + 0.25))
    # --- windows & pilasters
    palette = ("glass_dark", "glass_teal", "glass_bluegrey", "glass_dark", "glass_teal_light")
    bayW = 3.45 if big else (3.0 if lv >= 3 else 2.8)
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        L, tx, ty, nx, ny = edge_frame(p, q)
        if L < 2.1:
            continue
        nb = max(1, int(round(L / bayW)))
        bw = L / nb
        for bi in range(nb):
            sc = (bi + 0.5) * bw
            w = min(bw * 0.56, 2.75 if big else 2.2)
            if L < 3.4:
                w = bw * 0.52
            for fi, (fb, ft) in enumerate(bands):
                fh = ft - fb
                if fi == 0:
                    sill = fb + min(1.25, fh * 0.25)
                    head = min(eave - 0.65, fb + min(fh * 0.78, 3.15))
                else:
                    sill = fb + fh * 0.30
                    head = fb + fh * 0.80
                if head - sill < 0.9:
                    continue
                if fi == 0 and any(a <= sc <= b for a, b in skip.get(i, [])):
                    continue
                glass = glass_pick(bi + i * 3, fi, palette)
                add_window(obj, p, q, sc, w, sill, head, glass, frame=scheme["frame"], reveal=scheme["reveal"],
                           sill_mat=scheme["sill"], mull=2 if w > 2.15 else 1, transom=1 if (big and fi > 0) else 0,
                           sill_depth=0.12, reveal_pad=0.065)
        # pilasters on the plastered upper storeys
        if L >= 6.0 and nb >= 2:
            pw = 0.42 if big else 0.32
            for k in range(1, nb):
                sk = k * bw
                wall_box(obj, scheme["pilaster"], p, q, sk - pw / 2, sk + pw / 2, baseH + 0.30, eave - 0.55,
                         0.0, 0.115 if big else 0.085, top=True, bottom=False, ends=True)
    # --- roof
    ring_roof(obj, plan, eave, H, scheme["tiles"], fascia_mat=scheme["trim"], ridge_w=0.46 if big else 0.34)
    return {"eave": eave, "ridge": H, "R": R, "scheme": TRADITIONAL_SCHEMES.index(scheme)}


def roof_equip_generic(obj, rec, seed, kind="dorm", H=None, deck=None):
    """Restrained rooftop plant (bulkhead, AHU boxes, tanks, vents) kept below the
    nominal parapet height where possible.  Positions are programmatic and confined
    inside the OSM footprint with a boundary clearance check."""
    poly = prep_poly(rec["_poly"])
    H = float(rec["height_m"]) if H is None else H
    deck = (H - 0.95) if deck is None else deck
    avail = max(0.5, H - 0.08 - deck)
    fr = oriented_frame(poly)
    ux, uy = fr["u"]
    vx, vy = fr["v"]
    cx, cy = fr["c"]
    la, wb = fr["la"], fr["wb"]
    yaw = math.degrees(math.atan2(uy, ux))
    rnd = random.Random(seed)

    def place(dx, dy, w, d, h, mat, top_mat=None, clearance_extra=0.3, rot_extra=0.0):
        for dv in (0.0, 0.10, -0.10, 0.20, -0.20, 0.28, -0.28):
            px = cx + ux * (dx * la) + vx * ((dy + dv) * wb)
            py = cy + uy * (dx * la) + vy * ((dy + dv) * wb)
            if point_to_poly_dist(px, py, poly) >= 0.5 * math.hypot(w, d) + clearance_extra:
                box_obj(obj, mat, px, py, deck, w, d, min(h, avail), yaw=yaw + rot_extra, top=True,
                        bottom=False, top_mat=top_mat or mat)
                return (px, py, yaw)
        return None

    placed = []
    if kind == "dorm":
        # stair / lift bulkhead
        side = -1 if seed % 2 else 1
        r = place(0.29 * side, 0.0, 4.4, 2.9, avail * 0.98, "wall_lightstone" if seed % 3 else "wall_cream", "roof_membrane")
        if r:
            placed.append(r)
            # a dark door leaf on the bulkhead south face for scale
            px, py, yw = r
            a = math.radians(yw)
            nxs, nys = -math.sin(a), math.cos(a)  # local +y
            # choose the face pointing most toward south
            if nys > 0:
                nxs, nys = -nxs, -nys
        r = place(-0.12 * side, 0.0, 2.6, 1.6, avail * 0.72, "roof_equipment", "louver_gray")
        if r:
            placed.append(r)
        r = place(0.05 * side, 0.0, 2.0, 1.3, avail * 0.68, "roof_equipment", "louver_gray")
        if r:
            placed.append(r)
        if seed % 2 == 0:
            r = place(-0.33 * side, 0.05, 1.0, 1.0, avail * 0.86, "tank_metal", None, clearance_extra=0.6)
            if r:
                # replace box by cylinder + small vent
                pass
        # small vent stacks
        place(0.16 * side, 0.12, 0.45, 0.45, avail * 0.55, "roof_equipment", clearance_extra=0.2)
    elif kind == "ancillary":
        place(0.1, 0.0, 2.4, 1.8, avail * 0.8, "roof_equipment", "louver_gray")
        place(-0.2, 0.0, 1.1, 1.1, avail * 0.65, "tank_metal", clearance_extra=0.2)
    return placed


def add_solar_thermal_rows(obj, poly, deck_z, max_z, seed=0, rows=2, count=3, mat="solar_panel", frame="solar_frame"):
    """Low tilted solar-collector rows on a flat roof (deterministic programmatic detail)."""
    fr = oriented_frame(poly)
    ux, uy = fr["u"]
    vx, vy = fr["v"]
    cx, cy = fr["c"]
    la, wb = fr["la"], fr["wb"]
    yaw = math.atan2(uy, ux)
    # panel local basis: along facade tangent (u), tilted up toward north
    for r in range(rows):
        dy = (r - (rows - 1) / 2.0) * 1.55
        for k in range(count):
            dx = (k - (count - 1) / 2.0) * 2.55 - 0.05 * la * 0.0
            px = cx + ux * dx + vx * dy
            py = cy + uy * dx + vy * dy
            L, W = 2.1, 1.1
            if point_to_poly_dist(px, py, poly) < 1.6:
                continue
            # tilted rectangle: south edge low, north edge high
            zb, zt = deck_z + 0.18, min(max_z, deck_z + 0.86)
            c = math.cos(yaw)
            s = math.sin(yaw)
            def P(lx, ly, z):
                return (px + c * lx - s * ly, py + s * lx + c * ly, z)
            # ly = -W/2 is south (low), +W/2 north (high)
            a = P(-L / 2, -W / 2, zb)
            b = P(L / 2, -W / 2, zb)
            c2 = P(L / 2, W / 2, zt)
            d = P(-L / 2, W / 2, zt)
            # top surface normal up-ish: order a,b,c,d
            emit(obj, mat, [a, b, c2, d])
            # backing frame + two legs as thin boxes (simplified as dark strips)
            emit(obj, frame, [P(-L / 2 - 0.04, -W / 2, zb - 0.03), P(L / 2 + 0.04, -W / 2, zb - 0.03),
                              P(L / 2 + 0.04, -W / 2, zb + 0.03), P(-L / 2 - 0.04, -W / 2, zb + 0.03)])
            for lx in (-L / 2 + 0.15, L / 2 - 0.15):
                box_obj(obj, frame, 0, 0, 0, 0, 0, 0) if False else None
                # support legs
                p0 = P(lx, -W / 2 + 0.08, deck_z)
                p1 = P(lx, W / 2 - 0.08, zt - 0.08)
                emit(obj, frame, [P(lx - 0.035, -W / 2 + 0.08, deck_z), P(lx + 0.035, -W / 2 + 0.08, deck_z),
                                  P(lx + 0.035, W / 2 - 0.08, zt - 0.08), P(lx - 0.035, W / 2 - 0.08, zt - 0.08)])


DORM_SCHEMES = [
    {"wall": "wall_lightgrey", "base": "brick_red_brown", "trim": "frame_white", "sill": "concrete_light",
     "pilaster": "wall_white", "frame": "frame_cream", "reveal": "frame_cream", "rail": "railing_panel",
     "top_rail": "railing_dark", "roof": "roof_membrane", "canopy": "awning_red"},
    {"wall": "wall_white", "base": "stone_base_red", "trim": "stone_trim_light", "sill": "stone_trim",
     "pilaster": "wall_cream", "frame": "frame_cream", "reveal": "frame_cream", "rail": "railing_panel",
     "top_rail": "frame_bronze", "roof": "roof_gravel", "canopy": "roof_silver_dark"},
    {"wall": "wall_cream", "base": "wall_redbrick", "trim": "stone_trim", "sill": "concrete_light",
     "pilaster": "wall_ivory", "frame": "frame_cream", "reveal": "frame_cream", "rail": "railing_panel",
     "top_rail": "railing_dark", "roof": "roof_terrace", "canopy": "awning_red"},
    {"wall": "wall_sand", "base": "brick_dark", "trim": "stone_trim_light", "sill": "stone_trim",
     "pilaster": "wall_cream", "frame": "frame_dark", "reveal": "frame_cream", "rail": "railing_panel",
     "top_rail": "railing_dark", "roof": "roof_membrane", "canopy": "roof_silver_dark"},
]


def build_dorm_service(S, obj, rec, log=None):
    """West-campus & north-campus living / service buildings (4–6 storeys typical):
    light grey-white or warm cream walls, brick-red plinth, regular window bands,
    balconies on selected south-facing facades, rooftop plant and restrained AC units."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec["height_m"])
    lv = int(rec["levels"])
    seed = _id_seed(bid)
    rnd = random.Random(seed)
    scheme = DORM_SCHEMES[(seed // 3) % len(DORM_SCHEMES)]
    # decide facade expression
    balcony_ids = {"HZ-S-16", "HZ-S-17", "HZ-S-22", "HZ-S-23", "HZ-N-06", "HZ-N-14"}
    balcony_mode = bid in balcony_ids or (lv >= 4 and (seed % 4 == 0) and bid not in ("HZ-S-04",))
    ribbon_mode = (not balcony_mode) and bid in ("HZ-S-01", "HZ-S-04", "HZ-S-18", "HZ-N-09")
    flat_style = "balcony" if balcony_mode else ("ribbon" if ribbon_mode else "regular")
    roof_deck = H - 0.98
    win_top = roof_deck - 0.34
    baseH = max(2.7, min(4.35, win_top * 0.285))
    # walls
    extrude_poly(obj, poly, 0.0, baseH, scheme["base"], top=False)
    extrude_poly(obj, poly, baseH, H, scheme["wall"], top=False)
    plinth = offset_poly(poly, -0.30)
    if poly_valid(plinth):
        extrude_poly(obj, plinth, 0.0, 0.90, "stone_plinth", top=True)
        extrude_poly(obj, offset_poly(poly, -0.35), 0.90, 1.04, scheme["sill"], top=True)
    # trim bands
    wall_ring_band(obj, poly, baseH - 0.10, baseH + 0.20, 0.0, 0.15, scheme["trim"], top=True, bottom=True, ends=False)
    bands = floor_bands(lv, 0.0, win_top, ground_factor=1.12 if lv >= 4 else 1.16)
    for i in range(1, lv):
        zb = bands[i][0]
        wall_ring_band(obj, poly, zb - 0.055, zb + 0.07, 0.0, 0.065, scheme["trim"], top=True, bottom=False, ends=False)
    wall_ring_band(obj, poly, H - 0.95, H - 0.62, 0.0, 0.12, scheme["trim"], top=True, bottom=True, ends=False)
    wall_ring_band(obj, poly, H - 0.22, H, 0.0, 0.24, scheme["sill"], top=True, bottom=False, ends=False)
    # roof deck
    triangulate_up(obj, scheme["roof"], offset_poly(poly, 0.12) if poly_valid(offset_poly(poly, 0.12)) else poly, roof_deck)
    # entrance portal on the longest south-facing edge
    ei = select_edge(poly, (0, -1), min_len=7.0)
    if ei is None:
        ei = select_edge(poly, (0, -1), min_len=3.0)
    skip = defaultdict(list)
    if ei is not None:
        p, q = poly[ei], poly[(ei + 1) % len(poly)]
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        Wp = min(5.6, max(3.0, L * 0.28))
        sc = L * 0.5
        add_flat_entrance_portal(obj, p, q, sc, width=Wp, height=2.95, platform_z=0.36, proj=1.15,
                                 portal_mat=scheme["trim"], door_mat="glass_door", frame_mat="frame_bronze",
                                 canopy_mat=scheme["canopy"], steps_mat="stone_steps", n_steps=2)
        skip[ei].append((sc - Wp / 2.0 - 0.4, sc + Wp / 2.0 + 0.4))
    palette = ("glass_dark", "glass_bluegrey", "glass_dark", "glass_teal", "glass_dark")
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        L, tx, ty, nx, ny = edge_frame(p, q)
        if L < 2.2:
            continue
        # a balcony facade faces roughly southward
        is_south = ny < -0.55 and L > 9.0 and balcony_mode
        bayW = 3.25 if L > 20 else 3.0
        nb = max(1, int(round(L / bayW)))
        bw = L / nb
        for bi in range(nb):
            sc = (bi + 0.5) * bw
            for fi, (fb, ft) in enumerate(bands):
                fh = ft - fb
                if fi == 0:
                    sill = fb + min(1.15, fh * 0.23)
                    head = min(win_top - 0.2, fb + min(fh * 0.78, 2.75))
                else:
                    sill = fb + fh * 0.31
                    head = fb + fh * 0.78
                if head - sill < 0.85:
                    continue
                if fi == 0 and any(a <= sc <= b for a, b in skip.get(i, [])):
                    continue
                glass = glass_pick(bi + i * 5, fi, palette)
                if flat_style == "ribbon":
                    w = bw * 0.86
                    add_window(obj, p, q, sc, w, sill + 0.10, head - 0.08, glass, frame=scheme["frame"],
                               reveal=scheme["frame"], sill_mat=scheme["sill"], mull=1, transom=0,
                               sill_depth=0.10, reveal_pad=0.035)
                elif flat_style == "balcony" and fi >= 1 and is_south:
                    w = bw * 0.43
                    add_window(obj, p, q, sc, w, sill, head, glass, frame=scheme["frame"], reveal=scheme["reveal"],
                               sill_mat=scheme["sill"], mull=1, transom=1, sill_depth=0.10)
                    add_balcony(obj, p, q, sc, min(bw * 0.76, 2.85), fb, depth=0.98, mat_slab="concrete_light",
                                mat_rail=scheme["rail"], mat_top=scheme["top_rail"])
                else:
                    w = min(bw * 0.55, 2.35)
                    add_window(obj, p, q, sc, w, sill, head, glass, frame=scheme["frame"], reveal=scheme["reveal"],
                               sill_mat=scheme["sill"], mull=2 if w > 1.95 else 1, transom=1, sill_depth=0.11)
            # AC outdoor units: sparse, on non-balcony facades or beside balcony windows
            if lv >= 3 and L > 8 and not (flat_style == "balcony" and is_south):
                if (bi * 3 + i + seed) % 3 == 0:
                    for fi in range(1, lv):
                        fb, ft = bands[fi]
                        fh = ft - fb
                        if fi == lv - 1 and (bi + seed) % 2 == 1:
                            continue
                        # place unit near the bay edge, under a window sill line
                        if bw > 2.4:
                            add_ac_unit(obj, p, q, sc + bw * 0.31, fb + fh * 0.30, w=0.80, h=0.52, depth=0.30, mat="ac_unit")
        # slim vertical accent pier at the building ends / stair axis on south facades
        if L > 12 and ny < -0.4 and flat_style != "regular":
            # brick-red or light pilaster strips at both ends of long facade
            for k in (1, nb - 1):
                sk = k * bw
                if nb <= 3 and k == nb - 1 and k == 1:
                    pass
                wall_box(obj, scheme["base"] if flat_style == "balcony" else scheme["pilaster"], p, q,
                         sk - 0.26, sk + 0.26, baseH + 0.2, H - 0.9, 0.0, 0.16, top=True, bottom=False, ends=True)
    # rooftop equipment
    try:
        roof_equip_generic(obj, rec, seed, kind="dorm")
        if seed % 3 == 0 and flat_style == "balcony":
            add_solar_thermal_rows(obj, poly, roof_deck, H - 0.06, seed=seed, rows=2, count=3)
    except Exception as ex:  # pragma: no cover
        if log is not None:
            log.append("%s roof equipment skipped: %s" % (bid, ex))
    if log is not None:
        log.append("%s dorm_service: style=%s scheme=%d H=%.1f lv=%d balcony=%s" % (bid, flat_style, DORM_SCHEMES.index(scheme), H, lv, balcony_mode))
    return {"style": flat_style}


# =====================================================================================
# PART 4a — specialist modern / laboratory / administrative / canteen / towers
# =====================================================================================

def build_canteen(S, obj, rec, log=None):
    """HZ-S-13 树人之家食堂（推定）: warm brick base, terracotta upper walls, ribbon glazing,
    deep entrance canopy and low roof lantern monitors. Footprint preserved exactly."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 12.0)
    lv = int(rec.get("levels") or 3)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    cx, cy = fr["cx"], fr["cy"]
    baseH = 4.35
    extrude(obj, poly, 0.0, baseH, mat="brick_red_brown")
    extrude(obj, poly, baseH, H, mat="wall_terracotta", bottom=False)
    poly_add(obj, offset_poly(poly, 0.32), 0.0, 0.95, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, baseH - 0.22, baseH + 0.18, 0.0, 0.10, mat="stone_trim_light")
    wall_ring_band(obj, poly, H - 1.05, H - 0.83, 0.0, 0.09, mat="stone_trim_light")
    wall_ring_band(obj, poly, H - 0.34, H, 0.0, 0.26, mat="stone_trim", top=True)
    roof_deck = H - 0.98
    triangulate_poly(obj, poly, roof_deck, mat="roof_terrace")
    # --- ribbon windows, three levels
    bands = floor_bands_h(lv, 0.0, H - 1.30, ground_factor=1.25)
    bayW = 2.55
    glass_pal = ("glass_teal", "glass_bluegrey", "glass_teal_light", "glass_dark", "glass_blue_dark")
    ei_s, sc_s, Le_s, sp_s, sq_s = south_info(poly, 25.0)
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.0:
            continue
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if ei == ei_s and fi == 0 and abs(s - sc_s) < 6.3:
                    continue
                w = bw * 0.86
                sill = fb + fh * (0.24 if fi == 0 else 0.30)
                head = fb + fh * 0.83
                add_window(obj, p, q, s, w, sill, head - sill, mat=glass_pal[(bi + fi * 2 + ei) % len(glass_pal)],
                           frame="frame_bronze", depth=0.11, reveal="frame_dark", mull=1, transom=1 if fi == 0 else 0)
        # shallow cream pilasters between bays (upper storeys only)
        if L_e > 8.0:
            for bi in range(nb + 1):
                sk = bi * bw
                if sk < 0.15 or sk > L_e - 0.15:
                    continue
                wall_rect(obj, "stone_trim_light", p, q, sk - 0.15, sk + 0.15, baseH + 0.20, H - 0.90, 0.0, 0.125)
    # --- horizontal floor spandrel lines
    for fi, (fb, fh) in enumerate(bands[1:], 1):
        wall_ring_band(obj, poly, fb - 0.04, fb + 0.14, 0.0, 0.075, mat="stone_trim_light")
    # --- main south entrance glass wall + large canopy
    sc, Le = sc_s, Le_s
    pfr = portico_frame(sp_s, sq_s, sc)
    wall_rect(obj, "stone_trim", p, q, sc - 6.1, sc + 6.1, 0.0, 3.75, 0.10, 0.17)
    add_flat_entrance_portal(obj, pfr, sc, width=11.4, height=3.45, platform_z=0.16, proj=1.0, portal_mat="stone_trim_light",
                             door_mat="glass_door", frame_mat="frame_bronze", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver",
                             depth_scale=1.0, platform_mat="stone_landing")
    # deep fabric awning / canopy with red fascia over the entrance (canteen rain canopy)
    can_w = 25.0
    can_proj = 3.8
    can_z = 5.05
    pf_box(obj, "canopy_fabric", pfr, -can_w / 2, can_w / 2, 0.0, can_proj, can_z, can_z + 0.16, top=True, bottom=True, ends=True)
    pf_box(obj, "awning_red", pfr, -can_w / 2, can_w / 2, can_proj, can_proj + 0.14, can_z - 0.18, can_z + 0.26, top=True, bottom=True, ends=True)
    for sg in (-1, 1):
        pf_box(obj, "awning_red", pfr, sg * can_w / 2 - 0.10, sg * can_w / 2 + 0.10, 0.0, can_proj + 0.10, can_z - 0.13, can_z + 0.24, top=True, bottom=True, ends=True)
    for so in (-can_w / 2 + 1.4, -can_w / 2 + 8.0, -can_w / 2 + 17.0, can_w / 2 - 1.4):
        pt = pf_pt(pfr, so, can_proj - 0.32, 0.0)
        add_cylinder(obj, "metal_dark", pt[0], pt[1], 0.0, can_z, 0.09, 0.09, n=8, top=False)
    # --- low roof lantern monitors (glass strips) below parapet line
    for frac in (-0.27, -0.05, 0.20):
        a_c = frac * fr["la"]
        b_c = -0.06 * fr["lb"]
        # oriented boxes along local u (long axis)
        c0 = (fr["cx"] + fr["u"][0] * a_c + fr["v"][0] * b_c, fr["cy"] + fr["u"][1] * a_c + fr["v"][1] * b_c)
        yaw = math.degrees(math.atan2(fr["u"][1], fr["u"][0]))
        box_obj(obj, "frame_silver_dark", c0[0], c0[1], roof_deck, min(8.5, fr["la"] * 0.16), 1.22, 0.42, yaw=yaw, top=True)
        box_obj(obj, "glass_sky", c0[0], c0[1], roof_deck + 0.04, min(8.1, fr["la"] * 0.16 - 0.4), 0.94, 0.51, yaw=yaw, top=True)
    try:
        roof_equip_generic(obj, rec, 13, kind="ancillary")
    except Exception as ex:
        if log is not None:
            log.append("%s canteen roof equipment skipped: %s" % (bid, ex))
    if log is not None:
        log.append("%s canteen: H=%.1f lv=%d bay=%.2f rows=%d canopy=%.1fx%.1f" % (bid, H, lv, bayW, len(bands), can_w, can_proj))
    return {"style": "canteen"}


def build_lab(S, obj, rec, log=None):
    """HZ-S-19 科研/实验楼: red-brown brick piano nobile, sand render upper, ribbon windows,
    brick fins and exhaust stacks."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 16.0)
    lv = int(rec.get("levels") or 4)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    baseH = 4.15
    extrude(obj, poly, 0.0, baseH, mat="brick_red_brown")
    extrude(obj, poly, baseH, H, mat="wall_sand", bottom=False)
    poly_add(obj, offset_poly(poly, 0.30), 0.0, 1.05, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, baseH - 0.25, baseH + 0.16, 0.0, 0.105, mat="stone_trim_light")
    wall_ring_band(obj, poly, H - 1.08, H - 0.82, 0.0, 0.09, mat="stone_trim")
    wall_ring_band(obj, poly, H - 0.33, H, 0.0, 0.28, mat="stone_trim_light", top=True)
    roof_deck = H - 0.98
    triangulate_poly(obj, poly, roof_deck, mat="roof_membrane")
    bands = floor_bands_h(lv, 0.0, H - 1.30, ground_factor=1.18)
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 25.0)
    pal = ("glass_bluegrey", "glass_teal_light", "glass_dark", "glass_light", "glass_teal")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.0:
            continue
        bayW = 2.62
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if ei == ei_s and fi == 0 and abs(s - sc) < 4.4:
                    continue
                w = bw * (0.84 if fi > 0 else 0.78)
                sill = fb + fh * 0.26
                head = fb + fh * 0.82
                add_window(obj, p, q, s, w, sill, head - sill, mat=pal[(bi + fi * 2) % len(pal)], frame="frame_dark",
                           depth=0.11, reveal="frame_bronze", mull=1, transom=1)
        # cream spandrel bands per storey
        for fb, fh in bands[1:]:
            wall_rect(obj, "wall_cream", p, q, 0.0, L_e, fb - 0.045, fb + 0.105, 0.0, 0.085)
        # tall brick-bricked fins on the upper wall, every third bay
        for bi in range(nb + 1):
            if bi % 3 != 0:
                continue
            sk = bi * bw
            if sk < 0.3 or sk > L_e - 0.3:
                continue
            wall_rect(obj, "brick_red_brown", p, q, sk - 0.24, sk + 0.24, baseH + 0.16, H - 0.92, 0.0, 0.22)
            wall_rect(obj, "stone_trim_light", p, q, sk - 0.27, sk + 0.27, H - 1.15, H - 0.92, 0.0, 0.26)
    pfr = portico_frame(sp_s, sq_s, sc)
    add_flat_entrance_portal(obj, pfr, sc, width=5.8, height=3.15, platform_z=0.45, proj=1.25, portal_mat="stone_trim",
                             door_mat="glass_door", frame_mat="frame_bronze", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver")
    # roof: mechanical deck, exhaust stacks, small monitor
    try:
        roof_equip_generic(obj, rec, 19, kind="ancillary")
    except Exception as ex:
        if log is not None:
            log.append("%s lab roof equipment skipped: %s" % (bid, ex))
    for k, (so, bb) in enumerate(((-fr["la"] * 0.30, fr["lb"] * 0.18), (-fr["la"] * 0.08, -fr["lb"] * 0.12), (fr["la"] * 0.24, fr["lb"] * 0.08))):
        cx = fr["cx"] + fr["u"][0] * so + fr["v"][0] * bb
        cy = fr["cy"] + fr["u"][1] * so + fr["v"][1] * bb
        add_cylinder(obj, "metal_light", cx, cy, roof_deck, H - 0.10, 0.34, 0.30, n=10, top=True)
        add_cylinder(obj, "metal_dark", cx, cy, H - 0.22, H - 0.08, 0.44, 0.44, n=10, top=True)
    if log is not None:
        log.append("%s lab: H=%.1f lv=%d ribbons=%d" % (bid, H, lv, len(bands)))
    return {"style": "lab"}


def build_office_stone(S, obj, rec, log=None):
    """HZ-S-09 行政办公楼: warm stone podium + set-back stone tower with vertical ribs and curtain walls."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 32.0)
    lv = int(rec.get("levels") or 8)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    cx, cy = fr["cx"], fr["cy"]
    pod_top = 9.55
    extrude(obj, poly, 0.0, pod_top, mat="wall_warmstone")
    poly_add(obj, offset_poly(poly, 0.34), 0.0, 1.15, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, 4.45, 4.72, 0.0, 0.12, mat="stone_trim_light")
    wall_ring_band(obj, poly, pod_top - 0.30, pod_top, 0.0, 0.36, mat="stone_trim_light", top=True)
    triangulate_poly(obj, poly, pod_top - 0.05, mat="roof_terrace")
    # podium glazing — two storeys, bronze framed
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 25.0)
    bands = floor_bands_h(2, 0.0, pod_top - 0.55, ground_factor=1.28)
    bayW = 3.85
    pal = ("glass_bluegrey", "glass_teal", "glass_dark", "glass_blue_dark", "glass_light")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.2:
            continue
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if ei == ei_s and fi == 0 and abs(s - sc) < 6.8:
                    continue
                w = bw * 0.66
                sill = fb + fh * 0.22
                head = fb + fh * 0.83
                add_window(obj, p, q, s, w, sill, head - sill, mat=pal[(bi + fi * 2) % len(pal)], frame="frame_bronze",
                           depth=0.13, reveal="frame_dark", mull=2, transom=1)
        for bi in range(nb + 1):
            sk = bi * bw
            if sk < 0.25 or sk > L_e - 0.25:
                continue
            if ei == ei_s and abs(sk - sc) < 6.4:
                continue
            wall_rect(obj, "stone_trim_light", p, q, sk - 0.25, sk + 0.25, 1.15, pod_top - 0.38, 0.0, 0.17)
    pfr = portico_frame(sp_s, sq_s, sc)
    add_flat_entrance_portal(obj, pfr, sc, width=11.0, height=4.0, platform_z=0.52, proj=2.0, portal_mat="stone_trim_light",
                             door_mat="glass_door", frame_mat="frame_bronze", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver", n_steps=3)
    # tower footprint = inward offset for a robust set-back
    tower_poly = offset_poly(poly, 1.85)
    if not tower_poly or not poly_valid(tower_poly) or poly_area(tower_poly) < poly_area(poly) * 0.72:
        tower_poly = offset_poly(poly, 1.25)
    if not tower_poly or not poly_valid(tower_poly):
        tower_poly = poly
    tz0 = pod_top - 0.45
    tower_deck = H - 0.95
    extrude(obj, tower_poly, tz0, H, mat="wall_lightstone", top=False)
    triangulate_poly(obj, tower_poly, tower_deck, mat="roof_membrane")
    tf = oriented_frame(tower_poly)
    tp, tq, tL = tf["p"], tf["q"], tf["L"]
    # crown & ribs
    wall_ring_band(obj, tower_poly, tower_deck - 0.08, H, 0.0, 0.42, mat="stone_trim_light", top=True)
    wall_ring_band(obj, tower_poly, H - 1.5, H - 1.12, 0.0, 0.16, mat="stone_rib")
    glz0 = tz0 + 1.65
    glz1 = H - 1.55
    n_rows = max(3, lv - 2)
    row_bounds = [glz0 + (glz1 - glz0) * k / n_rows for k in range(n_rows + 1)]
    gl_pal = ("glass_bluegrey", "glass_teal_light", "glass_blue_dark", "glass_dark", "glass_teal", "glass_bluegrey")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(tower_poly)):
        if L_e < 4.0:
            continue
        cor = 1.18
        inner = L_e - 2 * cor
        ncells = max(2, int(round(inner / 2.42)))
        bounds = [cor + inner * k / ncells for k in range(ncells + 1)]
        curtain_grid(obj, tp, tq, bounds, row_bounds, glasses=gl_pal, frame_mat="frame_dark", glass_off=0.07, frame_w=0.055, frame_off=0.10, spandrel_mat=None)
        # thick corner bookends (handled per edge, may overlap at corners consistently)
        for s0, s1 in ((0.0, cor), (L_e - cor, L_e)):
            wall_rect(obj, "stone_rib", tp, tq, s0, s1, tz0 + 0.3, H, 0.0, 0.36)
        # slender intermediate ribs at every column boundary
        for bk in bounds:
            if bk <= cor + 0.01 or bk >= L_e - cor - 0.01:
                continue
            wall_rect(obj, "stone_rib", tp, tq, bk - 0.215, bk + 0.215, tz0 + 0.7, H, 0.0, 0.31)
        # horizontal stone spandrel strips
        for rz in row_bounds:
            wall_rect(obj, "stone_trim_warm", tp, tq, cor, L_e - cor, rz - 0.17, rz + 0.17, 0.0, 0.22)
    # slim glazed crown corners / rooftop plant on stone tower
    for k, (so, bb, wx, wy, hh, mt) in enumerate(((-tf["la"] * 0.26, -tf["lb"] * 0.06, 7.2, 4.4, 0.78, "metal_light"),
                                                  (-tf["la"] * 0.06, tf["lb"] * 0.10, 5.6, 3.8, 0.64, "wall_lightstone"),
                                                  (tf["la"] * 0.18, -tf["lb"] * 0.08, 4.8, 3.2, 0.52, "roof_silver_dark"))):
        ccx = tf["cx"] + tf["u"][0] * so + tf["v"][0] * bb
        ccy = tf["cy"] + tf["u"][1] * so + tf["v"][1] * bb
        box_obj(obj, mt, ccx, ccy, tower_deck, wx, wy, hh, yaw=math.degrees(math.atan2(tf["u"][1], tf["u"][0])), top=True)
    # podium roof: low parapet planting boxes and skylight strips behind the cornice
    for k, (so, bb) in enumerate(((-fr["la"] * 0.30, -fr["lb"] * 0.36), (fr["la"] * 0.30, fr["lb"] * 0.36))):
        ccx = fr["cx"] + fr["u"][0] * so + fr["v"][0] * bb
        ccy = fr["cy"] + fr["u"][1] * so + fr["v"][1] * bb
        box_obj(obj, "stone_trim_light", ccx, ccy, pod_top - 0.10, 4.6, 1.5, 0.62, yaw=math.degrees(math.atan2(fr["u"][1], fr["u"][0])), top=True)
        box_obj(obj, "hedge_dark", ccx, ccy, pod_top + 0.50, 4.25, 1.22, 0.20, yaw=math.degrees(math.atan2(fr["u"][1], fr["u"][0])), top=True)
    if log is not None:
        log.append("%s office_stone: H=%.1f lv=%d podium=9.55 tower_glazing=%d rows" % (bid, H, lv, n_rows))
    return {"style": "office_stone"}


def build_office_modern(S, obj, rec, log=None):
    """HZ-S-14 查济民大厦（推定）: 3-storey stone podium + long slender west glass tower slab with stone fins."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 36.0)
    lv = int(rec.get("levels") or 9)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    cx, cy = fr["cx"], fr["cy"]
    pod_top = 13.25
    extrude(obj, poly, 0.0, pod_top, mat="wall_warmstone")
    poly_add(obj, offset_poly(poly, 0.34), 0.0, 1.10, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, pod_top - 0.42, pod_top, 0.0, 0.32, mat="stone_trim_light", top=True)
    roof_deck_pod = pod_top - 0.52
    triangulate_poly(obj, poly, roof_deck_pod, mat="roof_terrace")
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 15.0)
    pfr = portico_frame(sp_s, sq_s, sc)
    # entrance shift toward tower's south stem (x≈170 in local world); use bias when possible
    if bid == "HZ-S-14" and ei_s == 0:
        sc = min(max(sc, 14.0), max(14.0, Le - 5.2))
    bands = floor_bands_h(3, 0.0, pod_top - 0.78, ground_factor=1.18)
    bayW = 3.78
    pal = ("glass_bluegrey", "glass_teal", "glass_dark", "glass_blue_dark", "glass_light")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.0:
            continue
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if ei == ei_s and fi == 0 and abs(s - sc) < 5.2:
                    continue
                w = bw * 0.64
                sill = fb + fh * 0.25
                head = fb + fh * 0.82
                add_window(obj, p, q, s, w, sill, head - sill, mat=pal[(bi + fi * 2 + ei) % len(pal)], frame="frame_bronze",
                           depth=0.12, reveal="frame_dark", mull=2, transom=1)
        if L_e > 4.0:
            for bi in range(nb + 1):
                sk = bi * bw
                if sk < 0.22 or sk > L_e - 0.22:
                    continue
                if ei == ei_s and abs(sk - sc) < 4.7:
                    continue
                wall_rect(obj, "stone_pilaster", p, q, sk - 0.22, sk + 0.22, 1.10, pod_top - 0.46, 0.0, 0.16)
    add_flat_entrance_portal(obj, pfr, sc, width=8.4, height=4.0, platform_z=0.52, proj=1.8, portal_mat="stone_trim_light",
                             door_mat="glass_door", frame_mat="frame_bronze", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver", n_steps=3)
    # --- west tower slab, checked to lie fully inside the podium footprint
    if bid == "HZ-S-14":
        tx0, tx1, ty0, ty1 = 161.9, 176.5, -104.2, -32.2
    else:
        bx0, bx1, by0, by1 = rec.get("bbox_local_m") or [cx - 6, cx + 6, cy - 30, cy + 30]
        tx0, tx1, ty0, ty1 = bx0 + 2.0, bx0 + 16.0, by0 + 3.0, by1 - 3.0
    def _inside_ok(x0, x1, y0, y1, margin=0.9):
        for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            if point_to_poly_dist(c[0], c[1], poly) < margin:
                return False
        return True
    ok = _inside_ok(tx0, tx1, ty0, ty1, 1.0)
    if not ok:
        for shrink in (1.2, 2.0, 3.0, 4.0):
            a0, a1, b0, b1 = tx0, tx1, ty0 + shrink, ty1 - shrink
            a0, a1 = a0 + shrink * 0.5, a1 - shrink * 0.5
            if _inside_ok(a0, a1, b0, b1, 0.9):
                tx0, tx1, ty0, ty1 = a0, a1, b0, b1
                ok = True
                break
    tower_poly = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
    tz0 = pod_top - 0.55
    tdeck = H - 1.0
    extrude(obj, tower_poly, tz0, H, mat="wall_coolgray", top=False)
    triangulate_poly(obj, tower_poly, tdeck, mat="roof_membrane")
    tf = oriented_frame(tower_poly)
    tp, tq, tL = tf["p"], tf["q"], tf["L"]
    wall_ring_band(obj, tower_poly, tdeck - 0.10, H, 0.0, 0.36, mat="stone_trim_light", top=True)
    glz0 = tz0 + 1.25
    glz1 = H - 1.95
    n_rows = max(4, lv - 3)
    row_bounds = [glz0 + (glz1 - glz0) * k / n_rows for k in range(n_rows + 1)]
    gl_pal = ("glass_bluegrey", "glass_teal_light", "glass_dark", "glass_blue_dark", "glass_teal", "glass_bluegrey")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(tower_poly)):
        if L_e < 3.0:
            continue
        cor = 1.15
        inner = L_e - 2 * cor
        if L_e > 40.0:
            ncells = max(4, int(round(inner / 3.02)))
            bounds = [cor + inner * k / ncells for k in range(ncells + 1)]
            curtain_grid(obj, tp, tq, bounds, row_bounds, glasses=gl_pal, frame_mat="mullion_silver", glass_off=0.07, frame_w=0.06, frame_off=0.105, spandrel_mat=None)
            for s0, s1 in ((0.0, cor), (L_e - cor, L_e)):
                wall_rect(obj, "stone_rib", tp, tq, s0, s1, tz0 + 0.2, H, 0.0, 0.42)
            for bk in bounds:
                if bk <= cor + 0.01 or bk >= L_e - cor - 0.01:
                    continue
                wall_rect(obj, "stone_rib", tp, tq, bk - 0.235, bk + 0.235, tz0 + 0.6, H, 0.0, 0.34)
            for rz in row_bounds:
                wall_rect(obj, "stone_trim_warm", tp, tq, cor, L_e - cor, rz - 0.155, rz + 0.155, 0.0, 0.20)
            # slender secondary seal fins (slimmer, silver) within glazing at cell centers
            for k in range(ncells):
                sk = (bounds[k] + bounds[k + 1]) / 2
                wall_rect(obj, "mullion_silver", tp, tq, sk - 0.035, sk + 0.035, glz0, glz1, 0.0, 0.155)
        else:
            # short end elevations: stone with three tall recessed glass slots per floor group
            bounds = [cor, cor + inner * 0.34, cor + inner * 0.66, L_e - cor]
            curtain_grid(obj, tp, tq, bounds, row_bounds, glasses=gl_pal, frame_mat="frame_bronze", glass_off=0.07, frame_w=0.055, frame_off=0.105, spandrel_mat=None)
            for s0, s1 in ((0.0, cor), (L_e - cor, L_e)):
                wall_rect(obj, "stone_rib", tp, tq, s0, s1, tz0 + 0.2, H, 0.0, 0.42)
            for bk in bounds[1:-1]:
                wall_rect(obj, "stone_rib", tp, tq, bk - 0.26, bk + 0.26, tz0 + 0.6, H, 0.0, 0.34)
            for rz in row_bounds:
                wall_rect(obj, "stone_trim_warm", tp, tq, cor, L_e - cor, rz - 0.155, rz + 0.155, 0.0, 0.205)
    # rooftop machine rooms on tower
    for k, (so, bb, wx, wy, hh, mt) in enumerate(((-tL * 0.16, 0.0, 9.0, tf["lb"] * 0.46, 0.86, "wall_gray"),
                                                  (tL * 0.12, -tf["lb"] * 0.12, 5.2, 3.3, 0.62, "metal_light"),
                                                  (tL * 0.22, tf["lb"] * 0.14, 4.0, 2.6, 0.50, "roof_silver_dark"))):
        ccx = tf["cx"] + tf["u"][0] * so + tf["v"][0] * bb
        ccy = tf["cy"] + tf["u"][1] * so + tf["v"][1] * bb
        box_obj(obj, mt, ccx, ccy, tdeck, wx, wy, hh, yaw=math.degrees(math.atan2(tf["u"][1], tf["u"][0])), top=True)
    # podium green roof strips (E-wing terraces) and an entrance canopy accent
    for k, (gx, gy, gxw, gyw) in enumerate(((198.0, -67.0, 38.0, 3.2), (200.0, -82.0, 33.0, 2.6), (208.0, -93.0, 16.0, 2.4))):
        if bid != "HZ-S-14":
            break
        if point_to_poly_dist(gx, gy, poly) > max(gxw, gyw) * 0.56:
            box_obj(obj, "stone_trim_light", gx, gy, roof_deck_pod, gxw, gyw, 0.34, yaw=-4.0, top=True)
            box_obj(obj, "hedge_dark", gx, gy, roof_deck_pod + 0.32, gxw - 0.3, gyw - 0.3, 0.18, yaw=-4.0, top=True)
    if log is not None:
        log.append("%s office_modern: H=%.1f lv=%d podium=%.2f tower=(%.1f..%.1f,%.1f..%.1f) inside=%s" % (bid, H, lv, pod_top, tx0, tx1, ty0, ty1, ok))
    return {"style": "office_modern"}


def build_academic_modern(S, obj, rec, log=None):
    """HZ-N-10 轻工食品楼（推定）: cool light precast frame, generous blue-gray curtain walls,
    aluminium sunshade fins, roof solar-thermal rows and exhaust stacks."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 19.0)
    lv = int(rec.get("levels") or 5)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    extrude(obj, poly, 0.0, H, mat="wall_lightgrey")
    poly_add(obj, offset_poly(poly, 0.30), 0.0, 1.05, mat="stone_plinth", top=False)
    wall_ring_band(obj, poly, H - 1.04, H - 0.80, 0.0, 0.09, mat="wall_white")
    wall_ring_band(obj, poly, H - 0.34, H, 0.0, 0.28, mat="stone_trim_light", top=True)
    roof_deck = H - 0.98
    triangulate_poly(obj, poly, roof_deck, mat="roof_membrane")
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 25.0)
    pfr = portico_frame(sp_s, sq_s, sc)
    bands = floor_bands_h(lv, 0.0, H - 1.32, ground_factor=1.14)
    bayW = 2.62
    pal = ("glass_bluegrey", "glass_teal_light", "glass_light", "glass_teal", "glass_blue_dark", "glass_bluegrey")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.0:
            continue
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if ei == ei_s and fi == 0 and abs(s - sc) < 5.4:
                    continue
                w = bw * 0.84
                sill = fb + fh * 0.25
                head = fb + fh * 0.84
                add_window(obj, p, q, s, w, sill, head - sill, mat=pal[(bi + fi * 2) % len(pal)], frame="frame_silver",
                           depth=0.11, reveal="frame_dark", mull=1, transom=1)
        for fb, fh in bands[1:]:
            wall_rect(obj, "wall_white", p, q, 0.0, L_e, fb - 0.05, fb + 0.115, 0.0, 0.10)
        # vertical aluminium fins: south & north long sides all bays, other sides every other bay
        for bi in range(nb + 1):
            sk = bi * bw
            if sk < 0.2 or sk > L_e - 0.2:
                continue
            if abs(ny) < 0.55 and bi % 2 != 0:
                continue
            wall_rect(obj, "mullion_silver", p, q, sk - 0.075, sk + 0.075, bands[1][0] + bands[1][1] * 0.2, H - 0.9, 0.0, 0.30)
        wall_ring_band(obj, poly, band_base(bands[0]), band_base(bands[0]) + 0.30, 0.0, 0.12, mat="wall_white")
    add_flat_entrance_portal(obj, pfr, sc, width=7.4, height=3.35, platform_z=0.50, proj=1.65, portal_mat="wall_white",
                             door_mat="glass_door", frame_mat="frame_silver", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver")
    try:
        add_solar_thermal_rows(obj, poly, roof_deck, H - 0.05, seed=10, rows=2, count=6)
    except Exception as ex:
        if log is not None:
            log.append("%s academic_modern solar rows skipped: %s" % (bid, ex))
    for k, (so, bb) in enumerate(((-fr["la"] * 0.34, fr["lb"] * 0.20), (fr["la"] * 0.34, -fr["lb"] * 0.18))):
        ccx = fr["cx"] + fr["u"][0] * so + fr["v"][0] * bb
        ccy = fr["cy"] + fr["u"][1] * so + fr["v"][1] * bb
        box_obj(obj, "wall_coolgray", ccx, ccy, roof_deck, 3.6, 3.0, 0.62, yaw=math.degrees(math.atan2(fr["u"][1], fr["u"][0])), top=True)
        add_cylinder(obj, "metal_light", ccx + 1.9, ccy, roof_deck, H - 0.12, 0.24, 0.22, n=8, top=True)
    if log is not None:
        log.append("%s academic_modern: H=%.1f lv=%d ribbons=%d fins=silver" % (bid, H, lv, len(bands)))
    return {"style": "academic_modern"}


def build_utility(S, obj, rec, log=None):
    """Single-storey campus utility kiosks HZ-N-08 / HZ-N-11 with flat overhanging roof, coping, door & AC."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 4.2)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    wall_mat = "wall_taupe" if bid.endswith("N-08") else "wall_lightgrey"
    extrude(obj, poly, 0.0, 1.05, mat="stone_plinth")
    extrude(obj, poly, 1.05, H - 0.32, mat=wall_mat, bottom=False)
    slab = offset_poly(poly, -0.36)
    if not slab or not poly_valid(slab):
        slab = poly
    extrude(obj, slab, H - 0.32, H, mat="roof_slab_dark")
    triangulate_poly(obj, slab, H, mat="roof_slab_dark")
    wall_ring_band(obj, poly, H - 0.55, H - 0.32, 0.0, 0.03, mat="stone_trim_light")
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 6.0)
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 3.0:
            continue
        nb = max(1, int(round(L_e / 3.2)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            if ei == ei_s and bi == nb // 2:
                # metal service door with concrete canopy and frame
                add_window(obj, p, q, s, min(1.45, bw * 0.55), 0.10, 2.45, mat="metal_door_gray", frame="frame_dark", depth=0.09,
                           reveal="stone_trim", mull=1 if bw > 2.4 else 0, transom=0, sill=True)
                wall_box(obj, "stone_trim", p, q, s - min(1.45, bw * 0.55) / 2 - 0.48, s + min(1.45, bw * 0.55) / 2 + 0.48, 2.72, 2.86, 0.0, 0.78, top=True, bottom=True, ends=True)
            else:
                add_window(obj, p, q, s, bw * 0.56, 2.15, 0.85, mat="glass_frosted", frame="frame_dark", depth=0.085, reveal="frame_silver", mull=1, transom=0)
    # low flush roof access hatch, kept within the declared parapet/top height H
    box_obj(obj, "metal_light", fr["cx"] + fr["u"][0] * fr["la"] * 0.2, fr["cy"] + fr["u"][1] * fr["la"] * 0.2, H - 0.13, 0.8, 0.8, 0.13,
            yaw=math.degrees(math.atan2(fr["u"][1], fr["u"][0])), top=True)
    if log is not None:
        log.append("%s utility: H=%.1f flat slab roof, service door" % (bid, H))
    return {"style": "utility"}


def build_connector_modern(S, obj, rec, log=None):
    """HZ-N-03 致勤北楼入口裙房（推定）: 3-storey stone-and-glass link/podium."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 13.0)
    lv = int(rec.get("levels") or 3)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    extrude(obj, poly, 0.0, H, mat="wall_warmstone")
    poly_add(obj, offset_poly(poly, 0.30), 0.0, 1.05, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, H - 0.34, H, 0.0, 0.30, mat="stone_trim_light", top=True)
    roof_deck = H - 0.96
    triangulate_poly(obj, poly, roof_deck, mat="roof_membrane")
    bands = floor_bands_h(lv, 0.0, H - 1.32, ground_factor=1.12)
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 6.0)
    pfr = portico_frame(sp_s, sq_s, sc)
    pal = ("glass_teal_light", "glass_bluegrey", "glass_teal", "glass_dark")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.0:
            continue
        nb = max(2, int(round(L_e / 2.45)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if fi == 0 and abs(s - sc) < 2.5:
                    continue
                add_window(obj, p, q, s, bw * 0.80, fb + fh * 0.24, fh * 0.58, mat=pal[(bi + fi * 2) % len(pal)], frame="frame_silver",
                           depth=0.115, reveal="frame_dark", mull=1, transom=1)
        for fb, fh in bands[1:]:
            wall_rect(obj, "stone_trim_light", p, q, 0.0, L_e, fb - 0.14, fb + 0.14, 0.0, 0.13)
        for bi in range(0, nb + 1, 2):
            sk = bi * bw
            sk = min(max(sk, 0.18), L_e - 0.18)
            wall_rect(obj, "stone_rib", p, q, sk - 0.20, sk + 0.20, 1.05, H - 0.36, 0.0, 0.175)
    add_flat_entrance_portal(obj, pfr, sc, width=4.4, height=3.3, platform_z=0.36, proj=1.25, portal_mat="stone_trim_light",
                             door_mat="glass_door", frame_mat="frame_silver", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver")
    if log is not None:
        log.append("%s connector_modern: H=%.1f lv=%d grid=%d rows" % (bid, H, lv, len(bands)))
    return {"style": "connector_modern"}


def build_dorm_tower(S, obj, rec, log=None, edition=0):
    """HZ-N-01 / HZ-N-02 致勤北楼（综合主楼）A/B座（推定）: 21-storey twin residential towers.
    Warm stone two-storey base, cream-white walls, brick-rose vertical accents, extensive south balconies,
    air-conditioner bays and roof plant with parapet crown."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 75.6)
    lv = int(rec.get("levels") or 21)
    fr = oriented_frame(poly)
    p, q, L = fr["p"], fr["q"], fr["L"]
    cx, cy = fr["cx"], fr["cy"]
    podH = 7.35
    extrude(obj, poly, 0.0, podH, mat="wall_warmstone")
    extrude(obj, poly, podH, H, mat="wall_cream", bottom=False)
    poly_add(obj, offset_poly(poly, 0.34), 0.0, 1.15, mat="stone_base_darkbrown", top=False)
    wall_ring_band(obj, poly, podH - 0.16, podH + 0.26, 0.0, 0.16, mat="stone_trim")
    wall_ring_band(obj, poly, podH + 0.26, podH + 0.50, 0.0, 0.08, mat="stone_trim_light")
    wall_ring_band(obj, poly, H - 1.40, H - 1.08, 0.0, 0.11, mat="wall_ivory")
    wall_ring_band(obj, poly, H - 1.35, H, 0.0, 0.36, mat="stone_trim_light", top=True)
    roof_deck = H - 1.35
    triangulate_poly(obj, poly, roof_deck, mat="roof_membrane")
    bands = floor_bands_h(lv, 0.0, H - 1.72, ground_factor=1.06)
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 25.0)
    pfr = portico_frame(sp_s, sq_s, sc)
    bayW = 3.32
    pal = ("glass_bluegrey", "glass_teal_light", "glass_light", "glass_dark", "glass_teal", "glass_bluegrey")
    for ei, (a, b, L_e, edir, nx, ny) in enumerate(edges_of(poly)):
        if L_e < 2.4:
            continue
        nb = max(2, int(round(L_e / bayW)))
        bw = L_e / nb
        efr = portico_frame(a, b, 0.0)
        is_south = ny < -0.55 and L_e > 18.0
        is_side = L_e > 15.0 and not is_south
        for bi in range(nb):
            s = (bi + 0.5) * bw
            for fi, (fb, fh) in enumerate(bands):
                if fi == 0 and ei == ei_s and abs(s - sc) < 6.2:
                    continue
                if fi == 0:
                    add_window(obj, p, q, s, bw * 0.62, fb + fh * 0.18, fh * 0.63, mat=pal[(bi + fi + ei) % len(pal)], frame="frame_bronze",
                               depth=0.12, reveal="frame_dark", mull=2, transom=1)
                    continue
                ww = min(bw * 0.47, 1.90)
                sillz = fb + fh * 0.265
                wh = fh * 0.47
                gmat = pal[(bi + fi * 2 + ei) % len(pal)]
                # balcony bay on south elevation: alternating full balcony / French window + AC
                if is_south and bi % 3 != 2:
                    # sliding door / French window (taller)
                    add_window(obj, p, q, s, ww * 1.18, fb + fh * 0.08, fh * 0.80, mat=gmat, frame="frame_cream", depth=0.12,
                               reveal="frame_white", mull=1, transom=0)
                    if bi % 3 == 0:
                        add_balcony(obj, p, q, s, bw * 0.86, fb + fh * 0.075, depth=0.92, mat_slab="stone_trim_light",
                                    mat_rail="railing_panel", mat_top="railing_dark")
                        # flower box on alternate balconies (very subtle)
                        if fi % 4 == 1:
                            pf_box(obj, "hedge_mid", efr, s - bw * 0.22, s + bw * 0.22, 0.92, 1.04, fb + fh * 0.075 + 1.05, fb + fh * 0.075 + 1.24, top=True, bottom=False, ends=True)
                    else:
                        # shallow projecting concrete flower/AC ledge
                        pf_box(obj, "stone_trim", efr, s - bw * 0.41, s + bw * 0.41, 0.0, 0.42, fb + fh * 0.065, fb + fh * 0.065 + 0.11, top=True, bottom=True, ends=True)
                else:
                    add_window(obj, p, q, s, ww, sillz, wh, mat=gmat, frame="frame_cream", depth=0.12, reveal="frame_white", mull=1, transom=0)
                    # under-window sill + AC ledge on side/north elevations
                    pf_box(obj, "stone_trim", efr, s - ww / 2 - 0.18, s + ww / 2 + 0.18, 0.0, 0.16, sillz - 0.10, sillz, top=True, bottom=True, ends=True)
                    if not is_south and (bi + fi) % 3 == 0:
                        if is_side or (ny > 0.55 and L_e > 18.0):
                            add_ac_unit(obj, p, q, s + 0.42, sillz - 0.38, w=1.08, h=0.56, depth=0.36)
                            # narrow steel guard shelf in front of AC
                            pf_box(obj, "mullion_silver", efr, s - 0.25, s + 0.61, 0.34, 0.38, sillz - 0.38, sillz + 0.30, top=True, bottom=True, ends=True)
        # thin floor string courses read as pale horizontal lines on upper towers
        for fb, fh in bands[1:]:
            wall_rect(obj, "wall_ivory", p, q, 0.0, L_e, fb - 0.045, fb + 0.085, 0.0, 0.085)
        # brick-rose full-height accent piers on every elevation, stronger at ends
        accent_ks = sorted(set([1, nb - 1] + ([nb // 2 - 1, nb // 2 + 1] if nb >= 10 else [])))
        for bi in accent_ks:
            sk = bi * bw
            if sk < 0.3 or sk > L_e - 0.3:
                continue
            if ei == ei_s and abs(sk - sc) < 4.6:
                continue
            wall_rect(obj, "brick_rose", p, q, sk - 0.30, sk + 0.30, podH + 0.26, H - 0.35, 0.0, 0.20)
            wall_rect(obj, "stone_trim_light", p, q, sk - 0.33, sk + 0.33, H - 1.45, H - 1.32, 0.0, 0.23)
    # podium lobby portal
    add_flat_entrance_portal(obj, pfr, sc, width=9.2, height=4.05, platform_z=0.55, proj=1.9, portal_mat="stone_trim_light",
                             door_mat="glass_door", frame_mat="frame_bronze", canopy_mat="roof_silver_dark", canopy_top_mat="roof_silver", n_steps=3)
    # twin brick accent pylons at entrance flanks
    for sg in (-1, 1):
        sf = sc + sg * 5.75
        wall_rect(obj, "brick_rose", sp_s, sq_s, sf - 0.46, sf + 0.46, 0.4, H - 0.42, 0.0, 0.30)
        wall_rect(obj, "stone_trim_light", sp_s, sq_s, sf - 0.50, sf + 0.50, podH - 0.10, podH + 0.22, 0.0, 0.34)
        wall_rect(obj, "stone_trim_light", sp_s, sq_s, sf - 0.50, sf + 0.50, H - 1.45, H - 1.32, 0.0, 0.34)
    # --- rooftop plant / bulkhead / tanks / crown frames
    def _rp(fa, fb_):
        return (fr["cx"] + fr["u"][0] * (fa * fr["la"]) + fr["v"][0] * (fb_ * fr["lb"]),
                fr["cy"] + fr["u"][1] * (fa * fr["la"]) + fr["v"][1] * (fb_ * fr["lb"]))
    yaw = math.degrees(math.atan2(fr["u"][1], fr["u"][0]))
    for k, (fa, fbv, sx, sy, hh, mt) in enumerate(((0.08, 0.04, 8.6, 5.4, 1.16, "wall_lightstone"), (-0.18, -0.10, 5.6, 3.8, 0.92, "roof_silver_dark"),
                                                  (-0.02, 0.20, 4.0, 2.8, 0.78, "metal_light"), (0.30, -0.16, 6.4, 4.0, 0.86, "wall_lightstone"))):
        cxr, cyr = _rp(fa, fbv)
        box_obj(obj, mt, cxr, cyr, roof_deck, sx, sy, hh, yaw=yaw, top=True)
        if mt == "wall_lightstone":
            box_obj(obj, "roof_membrane", cxr, cyr, roof_deck + hh, sx + 0.22, sy + 0.22, 0.09, yaw=yaw, top=True)
    for k, (fa, fbv) in enumerate(((0.38, 0.18), (0.40, -0.02), (0.20, 0.20))):
        cxr, cyr = _rp(fa, fbv)
        add_cylinder(obj, "metal_light", cxr, cyr, roof_deck, roof_deck + 1.18, 0.82, 0.76, n=12, top=True)
        add_cylinder(obj, "metal_dark", cxr, cyr, roof_deck + 1.05, roof_deck + 1.24, 0.89, 0.89, n=12, top=True)
    # crown pergola frames at roof edge (pale grey hollow frames against sky)
    for sg in (-1, 1):
        cxr, cyr = _rp(sg * 0.44, 0.0)
        box_obj(obj, "stone_trim_light", cxr, cyr, roof_deck, 0.55, fr["lb"] * 0.72, 1.32, yaw=yaw, top=True)
        box_obj(obj, "wall_cream", cxr, cyr, roof_deck + 0.55, 0.62, fr["lb"] * 0.72 - 0.7, 0.45, yaw=yaw, top=True)
    if log is not None:
        log.append("%s dorm_tower: H=%.1f lv=%d bays(south)=%d floors=%d balconies" % (bid, H, lv, int(round(Le / bayW)), lv))
    return {"style": "dorm_tower"}


# =====================================================================================
# Compatibility / convenience layer used by the specialist builders above
# =====================================================================================
PALETTE = PALETTE + [
    ("hedge_dark", "#3f5a44", 0.0, 0.94), ("hedge_mid", "#5f7a50", 0.0, 0.94),
    ("glass_frosted", "#9fb3b7", 0.05, 0.30), ("metal_door_gray", "#6e7476", 0.35, 0.48),
    ("roof_slab_dark", "#596166", 0.0, 0.86), ("glass_balcony", "#aebcbd", 0.05, 0.32),
    ("frame_silver_dark", "#8d9496", 0.55, 0.42), ("brick_rose", "#a8695a", 0.0, 0.88),
]


class _FrameLength(int):
    def __new__(cls, value, fn):
        obj = int.__new__(cls, int(round(value)))
        obj.fn = fn
        return obj

    def __call__(self, a, b, z=0.0):
        return self.fn(a, b, z)


_orig_oriented_frame_for_specialists = oriented_frame


def oriented_frame(poly):
    """Original oriented_frame plus convenience aliases used by Part-4 specialists.
    `L` is an int subclass which stays callable as the original local->world projector."""
    r = _orig_oriented_frame_for_specialists(poly)
    n = len(poly)
    best_i, best_l = 0, -1.0
    for i in range(n):
        ax, ay = poly[i][0], poly[i][1]
        bx, by = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        l = math.hypot(bx - ax, by - ay)
        if l > best_l:
            best_l, best_i = l, i
    ux, uy = r["u"]
    ax, ay = poly[best_i]
    bx, by = poly[(best_i + 1) % n]
    mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
    p = (mx - ux * best_l / 2.0, my - uy * best_l / 2.0)
    q = (mx + ux * best_l / 2.0, my + uy * best_l / 2.0)
    r["p"], r["q"] = p, q
    r["L"] = _FrameLength(best_l, r["L"])
    r["cx"], r["cy"] = r["c"]
    r["lb"] = r["wb"]
    r["a"] = 0.0
    r["tx"], r["ty"] = ux, uy
    r["nx"], r["ny"] = uy, -ux
    r["sc"] = 0.0
    return r


def extrude(obj, poly, z0, z1, mat, top=False, bottom=False, outline=False, top_mat=None, bottom_mat=None):
    return extrude_poly(obj, poly, z0, z1, mat, top_mat=top_mat, bottom_mat=bottom_mat, top=top, bottom=bottom, outline=outline)


def triangulate_poly(obj, poly, z, mat="roof_membrane", outline=False):
    return triangulate_up(obj, mat, poly, z, outline=outline)


def edges_of(poly):
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        tx, ty = dx / L, dy / L
        out.append((a, b, L, (tx, ty), ty, -tx))
    return out


def band_base(band):
    return band[0]


def poly_add(obj, poly, z0, z1, mat="stone_base_darkbrown", top=False, bottom=False):
    """Extrude helper retained for the specialist band/plinth calls."""
    return extrude_poly(obj, poly, z0, z1, mat, top=top, bottom=bottom)


def south_info(poly, min_len=4.0, prefer=None):
    """Return (edge_index, sc, length, p, q) for the most south-facing eligible CCW edge."""
    ei = select_edge(poly, (0.0, -1.0), min_len=min_len, prefer=prefer)
    if ei is None:
        ei = select_edge(poly, (0.0, -1.0), min_len=1.0)
    if ei is None:
        ei = max(range(len(poly)), key=lambda i: math.hypot(poly[(i + 1) % len(poly)][0] - poly[i][0], poly[(i + 1) % len(poly)][1] - poly[i][1]))
    p, q = poly[ei], poly[(ei + 1) % len(poly)]
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    sc = L * 0.5
    if prefer is not None:
        tx, ty = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        sc = min(max((prefer[0] - p[0]) * tx + (prefer[1] - p[1]) * ty, 1.5), L - 1.5)
    return ei, sc, L, p, q


_add_window_orig = add_window
_GLASS_ALIASES = {"glass_frosted": "glass_sky", "glass_balcony": "railing_panel"}


def add_window(obj, p, q, s, w, z0, z1=None, glass=None, frame="frame_dark", reveal="frame_dark", **kw):
    if "mat" in kw or "depth" in kw or "canopy_top_mat" in kw:
        g = kw.pop("mat", glass)
        g = _GLASS_ALIASES.get(g, g)
        depth = kw.pop("depth", 0.13)
        for drop in ("depth_scale", "canopy_top_mat", "platform_mat", "head_mat", "cond_mat"):
            kw.pop(drop, None)
        return _add_window_orig(obj, p, q, s, w, z0, z0 + z1, glass=g, frame=frame, reveal=reveal,
                                sill_depth=depth, mull=kw.get("mull", 1), transom=kw.get("transom", 0),
                                sill_mat=kw.get("sill_mat", "stone_trim"), sill=kw.get("sill", True),
                                head=kw.get("head", False))
    if glass is None:
        glass = kw.pop("mat", "glass_dark")
    return _add_window_orig(obj, p, q, s, w, z0, z1, glass, frame=frame, reveal=reveal, **kw)


_curtain_grid_orig = curtain_grid


def curtain_grid(obj, p, q, *args, **kw):
    if args and isinstance(args[0], (list, tuple)):
        col_bounds = list(args[0])
        row_bounds = list(args[1])
        s0, s1 = col_bounds[0], col_bounds[-1]
        z0, z1 = min(row_bounds), max(row_bounds)
        rest = {}
        for k in ("glasses", "frame_mat", "glass_off", "frame_off", "transom_w", "seed", "vertical", "horizontal", "outline"):
            if k in kw:
                rest[k] = kw[k]
        rest["mull_w"] = kw.get("frame_w", kw.get("mull_w", 0.085))
        return _curtain_grid_orig(obj, p, q, s0, s1, z0, z1, col_bounds, row_bounds, **rest)
    return _curtain_grid_orig(obj, p, q, *args, **kw)


_flat_portal_orig = add_flat_entrance_portal


def add_flat_entrance_portal(obj, p, q=None, sc=None, **kw):
    if isinstance(p, dict):
        fr = p
        qarg = q
        p, q = fr["p"], fr["q"]
        if sc is None:
            sc = qarg if isinstance(qarg, (int, float)) else fr.get("sc", 0.0)
    for drop in ("canopy_top_mat", "platform_mat", "depth_scale", "door_panels"):
        kw.pop(drop, None)
    return _flat_portal_orig(obj, p, q, sc, **kw)


# =====================================================================================
# PART 4b — landmark buildings
# =====================================================================================

def build_auditorium(S, obj, rec, log=None):
    """HZ-S-10 树人礼堂（推定，保留OSM半圆后殿）: rusticated red-brown stone base, ivory upper
    walls, bronze-framed tall hall windows, grey slate hipped roof with four rings and a
    six-column temple-front portico with broad flight of steps."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 22.5)
    lv = int(rec.get("levels") or 3)
    overhang = 0.98
    plan = roof_plan(poly, overhang=overhang, n_rings=4)
    R = plan["R"]
    slope = 0.66
    eave = H - slope * R
    eave = max(H * 0.60, min(eave, H - 4.2))
    baseH = 5.15
    extrude(obj, poly, 0.0, baseH, mat="brick_red_brown")
    extrude(obj, poly, baseH, eave, mat="wall_ivory", bottom=False)
    plinth = offset_poly(poly, 0.34)
    if poly_valid(plinth):
        extrude(obj, plinth, 0.0, 1.15, mat="stone_base_deep")
    # rusticated horizontal courses on the red stone base
    for gz in (2.20, 3.32, 4.36):
        wall_ring_band(obj, poly, gz, gz + 0.075, 0.0, 0.055, mat="stone_base_red", top=False, bottom=False)
    wall_ring_band(obj, poly, baseH - 0.17, baseH + 0.32, 0.0, 0.24, mat="stone_trim_red")
    wall_ring_band(obj, poly, baseH + 0.32, baseH + 0.46, 0.0, 0.30, mat="stone_trim_light")
    wall_ring_band(obj, poly, eave - 1.02, eave - 0.60, 0.0, 0.16, mat="brick_red_brown")
    wall_ring_band(obj, poly, eave - 0.60, eave, 0.0, 0.42, mat="stone_trim_light", top=True)
    ring_roof(obj, plan, eave, H, ("roof_slate", "roof_tile_dark", "roof_tile_2", "roof_tile_alt"),
              fascia_mat="stone_trim", curve=1.08, ridge_w=0.50, ridge_mat="roof_tile_ridge", finial_mat="stone_trim")
    ei_s, sc, Le, sp_s, sq_s = south_info(poly, 28.0)
    pfr = portico_frame(sp_s, sq_s, sc)
    skip_lo = (sc - 4.2, sc + 4.2)
    skip_up = (sc - 8.2, sc + 8.2)
    pal = ("glass_bluegrey", "glass_teal", "glass_dark", "glass_blue_dark", "glass_teal_light")
    bayW = 4.35
    n = len(poly)
    for ei in range(n):
        a, b = poly[ei], poly[(ei + 1) % n]
        L_e = math.hypot(b[0] - a[0], b[1] - a[1])
        if L_e < 2.4:
            continue
        nb = max(1, int(round(L_e / bayW)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            g = pal[(bi + ei) % len(pal)]
            # tall thermal windows on the piano nobile
            h1 = max(0.9, min(5.0, eave - baseH - 4.3)) if L_e > 3.0 else max(0.9, eave - baseH - 4.8)
            if not (ei == ei_s and skip_up[0] <= s <= skip_up[1]):
                w1 = min(bw * 0.52, 3.0 if L_e > 6 else 2.0)
                add_window(obj, a, b, s, w1, baseH + 1.25, baseH + 1.25 + h1, glass=g, frame="frame_bronze",
                           reveal="frame_dark", sill_mat="stone_trim_red", mull=2 if w1 > 2.0 else 1, transom=2, sill_depth=0.20, reveal_pad=0.11)
                # small thermal lunette zone under the cornice
                z_up0 = baseH + 1.45 + h1 + 0.42
                z_up1 = eave - 1.62
                if z_up1 - z_up0 >= 0.9:
                    w2 = min(bw * 0.40, 2.25)
                    add_window(obj, a, b, s, w2, z_up0, z_up1, glass=pal[(bi + ei + 2) % len(pal)], frame="frame_bronze",
                               reveal="frame_dark", sill_mat="stone_trim", mull=1, transom=0, sill_depth=0.17)
            # small high windows in the rusticated base on long walls
            if L_e > 8.0 and not (ei == ei_s and skip_lo[0] <= s <= skip_lo[1]):
                w0 = min(bw * 0.32, 1.42)
                add_window(obj, a, b, s, w0, 2.28, 4.22, glass=pal[(bi + ei + 1) % len(pal)], frame="frame_dark",
                           reveal="stone_base_deep", sill_mat="stone_trim_light", mull=0, transom=1, sill_depth=0.22, reveal_pad=0.09)
            # vertical buttress-pilasters on the wall between the tall windows (not on curved apse)
            if L_e > 12.0 and nb >= 3 and bi > 0:
                sk = bi * bw
                if not (ei == ei_s and (skip_up[0] - 0.7) <= sk <= (skip_up[1] + 0.7)):
                    wall_rect(obj, "stone_trim", a, b, sk - 0.20, sk + 0.20, baseH + 0.42, eave - 1.02, 0.0, 0.115)
    add_classical_portico(obj, pfr, width=16.2, proj=4.35, platform_z=0.92, ent_z=min(eave - 1.75, 11.35), roof_rise=2.55,
                          wall_mat="wall_ivory", trim_mat="stone_trim", column_mat="stone_trim_light", frieze_mat="brick_red_brown",
                          tile_mats=("roof_slate", "roof_tile_dark", "roof_tile_ridge"), door_width=5.2,
                          n_columns=6, col_radius=0.42, pedestal=1.10, n_steps=6, tread=0.40, step_margin=1.35,
                          platform_mat="stone_landing")
    if log is not None:
        log.append("%s auditorium: H=%.1f eave=%.2f ridge=%.2f R=%.2f rings=%d portico=6 cols x 4.35m" % (bid, H, eave, H, R, len(plan["rings"])))
    return {"style": "auditorium", "eave": eave}


def build_library(S, obj, rec, log=None):
    """HZ-S-20 图信中心（图书馆，官方11层/约48m）: long low podium with a framing stone
    colonnade, central wide entrance stair, blue-green multi-slope glazed atrium, and a
    tall warm-light-grey stone tower articulated with heavy end bookends, full-width
    blue glass crown band, vertical blue glass slits and a seven-bay central grid of
    ribbon windows between pale pilasters.  Heights/forms are a schematic reconstruction."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 48.0)
    lv = int(rec.get("levels") or 11)
    fr = oriented_frame(poly)
    ux, uy = fr["u"]; vx, vy = fr["v"]; cx, cy = fr["c"]; la, lb = fr["la"], fr["wb"]
    stone = "wall_lightstone"; stone2 = "stone_rib"; warm = "stone_trim_warm"
    south = south_info(poly, 40.0)
    ei_s, sc_s, Le_s, sp_s, sq_s = south
    pfr = portico_frame(sp_s, sq_s, sc_s)
    # ================= long podium =================
    podH = 4.65
    extrude(obj, poly, 0.0, podH, mat="wall_lightstone")
    extrude(obj, offset_poly(poly, 0.36), 0.0, 1.10, mat="stone_plinth")
    wall_ring_band(obj, poly, podH - 0.36, podH, 0.0, 0.34, mat="stone_trim_light", top=True)
    wall_ring_band(obj, poly, 4.02, 4.20, 0.0, 0.09, mat="stone_trim")
    pod_deck = podH - 0.04
    triangulate_poly(obj, poly, pod_deck, mat="roof_terrace")
    glass_pal = ("glass_teal", "glass_bluegreen", "glass_bluegrey", "glass_teal_light", "glass_light", "glass_atrium_alt")
    # podium glazing between stone piers
    for ei in range(len(poly)):
        a, b = poly[ei], poly[(ei + 1) % len(poly)]
        L_e = math.hypot(b[0] - a[0], b[1] - a[1])
        if L_e < 4.0:
            continue
        nb = max(1, int(round(L_e / 4.6)))
        bw = L_e / nb
        for bi in range(nb):
            s = (bi + 0.5) * bw
            if ei == ei_s and abs(s - sc_s) < 19.5:
                continue
            add_window(obj, a, b, s, bw * 0.78, 1.38, 3.86, glass=glass_pal[(bi + ei) % len(glass_pal)], frame="frame_dark",
                       reveal="frame_bronze", mull=2, transom=1, sill_depth=0.16, reveal_pad=0.09)
        for bi in range(nb + 1):
            sk = bi * bw
            if sk < 0.25 or sk > L_e - 0.25:
                continue
            if ei == ei_s and abs(sk - sc_s) < 19.5:
                continue
            wall_rect(obj, "wall_warmstone", a, b, sk - 0.27, sk + 0.27, 1.1, podH - 0.38, 0.0, 0.23)
    # ================= framing stone colonnade along the whole south podium =================
    col_z = 4.28
    ncols = 27
    for k in range(ncols):
        s = Le_s * (k + 0.5) / ncols
        # keep the central seven bays clear for the main stair / atrium portal
        if abs(s - sc_s) < 12.6:
            continue
        pt = pf_pt(pfr, s - sc_s, 2.25, 0.0)
        # slim square stone piers with simple base & cap
        box_obj(obj, "stone_trim_light", pt[0], pt[1], 0.0, 0.62, 0.62, 0.55, yaw=math.degrees(math.atan2(uy, ux)) + 90.0, top=True)
        box_obj(obj, "wall_ivory", pt[0], pt[1], 0.55, 0.48, 0.48, col_z - 0.78, yaw=math.degrees(math.atan2(uy, ux)) + 90.0, top=True)
        box_obj(obj, "stone_trim", pt[0], pt[1], col_z - 0.23, 0.68, 0.68, 0.23, yaw=math.degrees(math.atan2(uy, ux)) + 90.0, top=True)
    # entablature / long shading pergola of the colonnade
    pf_box(obj, "stone_trim_light", pfr, -Le_s / 2 - 0.2, Le_s / 2 + 0.2, 0.0, 2.65, col_z, col_z + 0.42, top=True, bottom=True, ends=True)
    pf_box(obj, "wall_ivory", pfr, -Le_s / 2 - 0.05, Le_s / 2 + 0.05, 0.0, 0.55, col_z + 0.42, col_z + 0.92, top=True, bottom=False, ends=True)
    pf_box(obj, "stone_trim", pfr, -Le_s / 2 - 0.1, Le_s / 2 + 0.1, 0.0, 2.82, col_z + 0.92, col_z + 1.06, top=True, bottom=True, ends=True)
    # ================= central entrance: broad stair, portal and glazed atrium conservatory =================
    ent_w = 24.4
    ent_z = 4.05
    # terrace and broad flight (7 risers)
    plat = 0.66
    pf_box(obj, "stone_landing", pfr, -ent_w / 2 - 1.2, ent_w / 2 + 1.2, 0.0, 5.4, 0.0, plat, top=True, bottom=False, ends=True)
    nst = 7
    rise = plat / (nst + 1)
    for i in range(1, nst + 1):
        topz = plat - i * rise
        pf_box(obj, "stone_steps", pfr, -ent_w / 2 - 1.6 - (i - 1) * 0.25, ent_w / 2 + 1.6 + (i - 1) * 0.25,
               5.4 + (i - 1) * 0.40, 5.4 + i * 0.40 + 0.03, 0.0, topz, top=True, bottom=False, ends=True)
    # cheek blocks flanking the stairs
    for sg in (-1, 1):
        pf_box(obj, "stone_trim", pfr, sg * (ent_w / 2 + 1.9) - 0.55, sg * (ent_w / 2 + 1.9) + 0.55, 0.0, 8.6, 0.0, 0.86, top=True, bottom=False, ends=True)
        pf_box(obj, "stone_trim_light", pfr, sg * (ent_w / 2 + 1.9) - 0.65, sg * (ent_w / 2 + 1.9) + 0.65, 0.0, 8.7, 0.86, 1.02, top=True, bottom=True, ends=True)
    # recessed main entrance glazing, dark blue-green, framed in warm bronze
    wall_rect(obj, "frame_dark", sp_s, sq_s, sc_s - ent_w / 2, sc_s + ent_w / 2, plat, plat + ent_z, 0.10)
    wall_rect(obj, "glass_door", sp_s, sq_s, sc_s - ent_w / 2 + 0.15, sc_s + ent_w / 2 - 0.15, plat + 0.06, plat + ent_z - 0.15, 0.13)
    n_m = 9
    for k in range(1, n_m):
        sm = sc_s - ent_w / 2 + ent_w * k / n_m
        wall_box(obj, "frame_bronze", sp_s, sq_s, sm - 0.06, sm + 0.06, plat, plat + ent_z, 0.13, 0.20, top=True, bottom=False, ends=True)
    wall_box(obj, "frame_bronze", sp_s, sq_s, sc_s - ent_w / 2, sc_s + ent_w / 2, plat + 2.55, plat + 2.66, 0.13, 0.20, top=True, bottom=True, ends=True)
    # monumental stone portal frame projecting beyond the colonnade
    for sg in (-1, 1):
        pf_box(obj, "wall_ivory", pfr, sg * (ent_w / 2 + 0.55) - 0.80, sg * (ent_w / 2 + 0.55) + 0.80, 0.0, 3.45, 0.0, 6.55, top=True, bottom=False, ends=True)
        pf_box(obj, "stone_trim_light", pfr, sg * (ent_w / 2 + 0.55) - 0.95, sg * (ent_w / 2 + 0.55) + 0.95, 0.0, 3.62, 6.55, 6.88, top=True, bottom=True, ends=True)
    pf_box(obj, "wall_ivory", pfr, -ent_w / 2 - 1.35, ent_w / 2 + 1.35, 0.0, 3.45, 6.55, 7.42, top=True, bottom=True, ends=True)
    pf_box(obj, "stone_trim_light", pfr, -ent_w / 2 - 1.55, ent_w / 2 + 1.55, 0.0, 3.72, 7.42, 7.72, top=True, bottom=True, ends=True)
    # floating blue-tinted glass awning below the atrium
    pf_box(obj, "roof_silver_dark", pfr, -ent_w / 2 - 2.4, ent_w / 2 + 2.4, 1.2, 6.8, 4.52, 4.66, top=True, bottom=True, ends=True, top_mat="roof_silver")
    for sg in (-1, 1):
        pt = pf_pt(pfr, sg * (ent_w / 2 + 1.9), 6.45, 0.0)
        add_cylinder(obj, "metal_dark", pt[0], pt[1], 0.0, 4.52, 0.11, 0.11, n=8, top=False)
    # ================= blue-green multi-slope glass atrium roof =================
    ax0, ax1 = -ent_w / 2 - 0.9, ent_w / 2 + 0.9
    ay_0, ay_1 = 0.5, 5.2
    n_sl = 3
    eave_z = 6.05
    ridge_z = 9.35
    for k in range(n_sl):
        x0 = ax0 + (ax1 - ax0) * k / n_sl
        x1 = ax0 + (ax1 - ax0) * (k + 1) / n_sl
        # gabled cross-vault: each of three bays rises to a small ridge and falls to the valley
        xm = (x0 + x1) / 2
        for i in range(4):
            xa = x0 + (xm - x0) * i / 4; xb = x0 + (xm - x0) * (i + 1) / 4
            za = eave_z + (ridge_z - eave_z) * (i / 4) ** 0.9
            zb = eave_z + (ridge_z - eave_z) * ((i + 1) / 4) ** 0.9
            mat = "glass_atrium_alt" if (i + k) % 2 == 0 else "glass_teal_light"
            emit(obj, mat, [pf_pt(pfr, xa, ay_0 + 1.3, za), pf_pt(pfr, xb, ay_0 + 1.3, zb), pf_pt(pfr, xb, ay_1 - 1.3, zb), pf_pt(pfr, xa, ay_1 - 1.3, za)])
            emit(obj, "glass_teal", [pf_pt(pfr, xa, ay_1 - 1.3, za), pf_pt(pfr, xb, ay_1 - 1.3, zb), pf_pt(pfr, xb, ay_0 + 1.3, zb), pf_pt(pfr, xa, ay_0 + 1.3, za)])
            emit(obj, "frame_silver_dark" if "frame_silver_dark" in S.materials else "metal_dark",
                 [pf_pt(pfr, xb - 0.045, ay_0 + 1.3, zb + 0.03), pf_pt(pfr, xb + 0.045, ay_0 + 1.3, zb + 0.03), pf_pt(pfr, xb + 0.045, ay_1 - 1.3, zb + 0.03), pf_pt(pfr, xb - 0.045, ay_1 - 1.3, zb + 0.03)])
        for yy in (ay_0 + 1.3, (ay_0 + ay_1) / 2, ay_1 - 1.3):
            emit(obj, "mullion_silver", [pf_pt(pfr, xm - 0.06, yy, ridge_z + 0.055), pf_pt(pfr, xm + 0.06, yy, ridge_z + 0.055),
                                         pf_pt(pfr, xm + 0.06, yy + 0.10, ridge_z + 0.055), pf_pt(pfr, xm - 0.06, yy + 0.10, ridge_z + 0.055)])
        # front glazed gable triangles
        for yy, rev in ((ay_0, False), (ay_1, True)):
            for sg in (-1, 1):
                pts = [pf_pt(pfr, xm, yy, ridge_z + 0.04), pf_pt(pfr, xm + sg * (xm - x0), yy, eave_z), pf_pt(pfr, xm + sg * (xm - x0) * 0.5, yy, (ridge_z + eave_z) / 2)]
                if sg < 0:
                    pts = [pts[0], pts[2], pts[1]]
                emit(obj, "glass_teal_light" if sg > 0 else "glass_bluegreen", pts)
    # atrium base wall band
    pf_box(obj, "wall_lightstone", pfr, -ent_w / 2 - 1.0, ent_w / 2 + 1.0, 0.35, ay_1 + 1.0, 5.9, 6.18, top=True, bottom=True, ends=True)
    # ================= tower: warm-light stone slab with "bookend" piers =================
    # positioned on the podium's rear (north) half by sampling the nominal footprint frame
    tower_fp = None
    for t_la_frac, t_lb_frac, t_w, t_d, t_off in ((0.0, 0.14, 83.0, 18.0, 0.0), (0.0, 0.08, 78.0, 16.5, 0.0), (0.0, 0.0, 70.0, 15.0, 0.0)):
        # local a along long axis (east-west), b along short axis (north positive = +v)
        a_c = 0.0
        b_c = t_lb_frac * lb
        x0 = cx + ux * (a_c - t_w / 2) + vx * (b_c - t_d / 2)
        y0 = cy + uy * (a_c - t_w / 2) + vy * (b_c - t_d / 2)
        x1 = cx + ux * (a_c + t_w / 2) + vx * (b_c - t_d / 2)
        y1 = cy + uy * (a_c + t_w / 2) + vy * (b_c - t_d / 2)
        x2 = cx + ux * (a_c + t_w / 2) + vx * (b_c + t_d / 2)
        y2 = cy + uy * (a_c + t_w / 2) + vy * (b_c + t_d / 2)
        x3 = cx + ux * (a_c - t_w / 2) + vx * (b_c + t_d / 2)
        y3 = cy + uy * (a_c - t_w / 2) + vy * (b_c + t_d / 2)
        cand = [(x0, y0), (x1, y1), (x2, y2), (x3, y3)]
        if all(point_to_poly_dist(pt[0], pt[1], poly) > 0.3 for pt in cand):
            tower_fp = cand
            break
    if tower_fp is None:
        tower_fp = rect_poly(cx, cy, 76.0, 15.0, yaw=math.degrees(math.atan2(uy, ux)))
    tower_fp = prep_poly(tower_fp)
    tz0 = pod_deck
    tdeck = H - 1.05
    crown_pal = ("glass_bluegrey", "glass_blue_dark", "glass_teal", "glass_bluegrey", "glass_teal_light")
    # tower walls up to crown soffit
    t_crown = H - 2.25
    extrude(obj, tower_fp, tz0, t_crown, mat="wall_lightstone")
    extrude(obj, offset_poly(tower_fp, -0.02), t_crown, H, mat="glass_blue_dark")
    triangulate_poly(obj, tower_fp, tdeck, mat="roof_membrane")
    wall_ring_band(obj, tower_fp, H - 0.34, H, 0.0, 0.26, mat="stone_trim_light", top=True)
    # transform for the tower rectangle
    tfr = oriented_frame(tower_fp)
    lu, lv = tfr["u"], tfr["v"]; tc = tfr["c"]; tla, tlb = tfr["la"], tfr["wb"]
    tp, tq, tL = tfr["p"], tfr["q"], tfr["L"]
    def TW(a, b, z=0.0):
        return (tc[0] + lu[0] * a + lv[0] * b, tc[1] + lu[1] * a + lv[1] * b)
    yaw_t = math.degrees(math.atan2(lu[1], lu[0]))
    # ---- crown band: continuous blue glazing with slim silver mullions + stone bookend tops
    for ei in range(len(tower_fp)):
        a, b = tower_fp[ei], tower_fp[(ei + 1) % len(tower_fp)]
        L_e = math.hypot(b[0] - a[0], b[1] - a[1])
        if L_e < 5.0:
            continue
        nb = max(4, int(round(L_e / 2.1)))
        bounds = [L_e * k / nb for k in range(nb + 1)]
        curtain_grid(obj, a, b, bounds, [t_crown, H - 0.37], glasses=crown_pal, frame_mat="mullion_silver", glass_off=0.085,
                     frame_off=0.14, mull_w=0.075, transom_w=0.09)
        # thin dark-blue horizontal shadow reveal below glass
        wall_rect(obj, "stone_trim_light", a, b, 0.0, L_e, t_crown - 0.16, t_crown, 0.0, 0.13)
    # ---- heavy stone end "bookends" gripping the west and east ends
    end_w = 6.2
    bay0_a = -tla / 2.0
    for sg in (-1, 1):
        if sg < 0:
            a_start, a_end = -tla / 2.0 - 0.45, -tla / 2.0 + end_w
        else:
            a_start, a_end = tla / 2.0 - end_w, tla / 2.0 + 0.45
        ac = (a_start + a_end) / 2
        box_obj(obj, "wall_warmstone", TW(ac, 0.0)[0], TW(ac, 0.0)[1], tz0 - 0.4, a_end - a_start, tlb + 1.05, H - (tz0 - 0.4), yaw=yaw_t, top=False)
        # outer side facing building end remains warm stone; front/back read as solid bookends
        # cap
        box_obj(obj, "stone_rib", TW(ac, 0.0)[0], TW(ac, 0.0)[1], H, a_end - a_start + 0.35, tlb + 1.4, 0.72, yaw=yaw_t, top=True)
        box_obj(obj, "stone_trim_light", TW(ac, 0.0)[0], TW(ac, 0.0)[1], H + 0.72, a_end - a_start + 0.10, tlb + 1.15, 0.34, yaw=yaw_t, top=True)
        # foot plinth of bookend at podium terrace
        box_obj(obj, "stone_trim", TW(ac, 0.0)[0], TW(ac, 0.0)[1], tz0, a_end - a_start + 0.28, tlb + 1.32, 0.95, yaw=yaw_t, top=True)
        # two tall narrow blue glass slits let into each bookend face on north & south
        for sgn_b in (-1, 1):
            bb = sgn_b * (tlb / 2 + 0.535)
            for dz in (0.27, 0.73):
                ax = a_start + (a_end - a_start) * dz
                cxr, cyr = TW(ax, bb)[0], TW(ax, bb)[1]
                box_obj(obj, "glass_teal", cxr, cyr, tz0 + 9.5, 0.78, 0.16, H - tz0 - 10.6, yaw=yaw_t, top=False)
                box_obj(obj, "mullion_silver", cxr, cyr, tz0 + 9.5, 0.055, 0.19, H - tz0 - 10.6, yaw=yaw_t, top=True)
                box_obj(obj, "stone_trim_light", cxr, cyr, H - 1.4, 1.02, 0.24, 0.18, yaw=yaw_t, top=True)
    # ---- central field between the two bookends: seven bays of ribbon glazing on north & south faces
    inner_a0 = -tla / 2.0 + end_w + 0.75
    inner_a1 = tla / 2.0 - end_w - 0.75
    bayw = (inner_a1 - inner_a0) / 7.0
    storey_h = 3.48
    n_fl = 10
    floor0z = tz0 + 5.35
    for sgn_b in (-1, 1):
        bb = sgn_b * (tlb / 2.0 + 0.03)
        for bi in range(7):
            s0 = inner_a0 + bi * bayw
            ac = s0 + bayw / 2.0
            for fi in range(n_fl):
                fz = floor0z + fi * storey_h
                if fz + storey_h * 0.84 > t_crown - 0.45:
                    continue
                cxr, cyr = TW(ac, bb)[0], TW(ac, bb)[1]
                # spandrel stone band per floor
                box_obj(obj, "wall_lightstone", TW(ac, bb)[0], TW(ac, bb)[1], fz, bayw - 0.16, 0.20, 0.52, yaw=yaw_t, top=False)
                box_obj(obj, "stone_trim_warm", TW(ac, bb)[0], TW(ac, bb)[1], fz + 0.52, bayw - 0.22, 0.24, 0.12, yaw=yaw_t, top=True)
                g = crown_pal[(bi * 2 + fi + (0 if sgn_b < 0 else 1)) % len(crown_pal)]
                box_obj(obj, g, TW(ac, bb + sgn_b * 0.075)[0], TW(ac, bb + sgn_b * 0.075)[1], fz + 0.64, bayw - 0.34, 0.12, storey_h - 0.88, yaw=yaw_t, top=False)
                # three-light aluminium mullions in each bay + mid transom
                for frac in (0.25, 0.5, 0.75):
                    mx, my = TW(s0 + bayw * frac, bb + sgn_b * 0.155)
                    box_obj(obj, "mullion_silver", mx, my, fz + 0.64, 0.075, 0.08, storey_h - 0.88, yaw=yaw_t, top=True)
                tx_, ty_ = TW(ac, bb + sgn_b * 0.16)
                box_obj(obj, "mullion_silver", tx_, ty_, fz + 0.64 + (storey_h - 0.88) * 0.52, bayw - 0.34, 0.075, 0.055, yaw=yaw_t, top=True)
            # tall pale pilaster between bays runs the full height to capping
            px, py = TW(s0, bb + sgn_b * 0.11)
            box_obj(obj, "stone_rib", px, py, tz0 + 2.1, 0.62, 0.36, t_crown - tz0 - 2.1, yaw=yaw_t, top=True)
        # corner trims at joint to bookends
        for ac in (inner_a0 - 0.28, inner_a1 + 0.28):
            px, py = TW(ac, bb + sgn_b * 0.08)
            box_obj(obj, "stone_trim_warm", px, py, tz0 + 1.6, 0.62, 0.34, t_crown - tz0 - 1.6, yaw=yaw_t, top=True)
    # ---- tall blue vertical glass slots flanking the central 7-bay field (on the bookends' inner returns already covered)
    # slim vertical glass strips on short north/south ends above podium
    for a_end in (-tla / 2.0 - 0.15, tla / 2.0 + 0.15):
        for frac in (-0.26, 0.0, 0.26):
            px, py = TW(a_end, tlb * frac)
            box_obj(obj, "glass_teal", px, py, tz0 + 8.8, 0.12, 1.15, t_crown - tz0 - 11.0, yaw=yaw_t, top=False)
            box_obj(obj, "mullion_silver", px, py, tz0 + 8.8, 0.17, 0.06, t_crown - tz0 - 11.0, yaw=yaw_t, top=True)
    # ---- rooftop equipment & parapet frames on the tower
    try:
        for k, (fa, fb, w, d, hh, mt) in enumerate(((0.12, 0.0, 10.0, 6.2, 0.92, "wall_gray"), (-0.16, 0.08, 6.4, 4.0, 0.80, "roof_equipment"),
                                                    (-0.25, -0.10, 4.2, 3.2, 0.66, "metal_light"), (0.24, -0.06, 4.8, 3.4, 0.72, "roof_silver_dark"))):
            px, py = TW(fa * tla, fb * tlb)
            box_obj(obj, mt, px, py, tdeck, w, d, hh, yaw=yaw_t, top=True)
        for k, (fa, fb) in enumerate(((0.05, 0.0), (-0.07, 0.12), (0.30, 0.06))):
            px, py = TW(fa * tla, fb * tlb)
            add_cylinder(obj, "tank_metal", px, py, tdeck, H - 0.15, 0.72, 0.68, n=12, top=True)
    except Exception as ex:
        if log is not None:
            log.append("%s library roof plant note: %s" % (bid, ex))
    # podium terrace: skylight / planter strips on the wings beyond the atrium
    for sg in (-1, 1):
        px, py, _ = pf_pt(pfr, sg * (ent_w / 2 + 17.0) - sc_s, 3.0, 0.0)
        box_obj(obj, "stone_trim_light", px, py, pod_deck, 13.0, 2.6, 0.50, yaw=math.degrees(math.atan2(uy, ux)) + 90.0, top=True)
        box_obj(obj, "hedge_green", px, py, pod_deck + 0.50, 12.5, 2.15, 0.26, yaw=math.degrees(math.atan2(uy, ux)) + 90.0, top=True)
    if log is not None:
        log.append("%s library: podium H=%.2f cols=%d central=%d bays tower=(%.1f..%.1f,%.1f..%.1f) crown=%.1f..%.1f H=%.1f" %
                   (bid, podH, ncols, 7, tower_fp[0][0], tower_fp[1][0], tower_fp[0][1], tower_fp[1][1], t_crown, H, H))
    return {"style": "library", "tower_footprint": tower_fp}


def build_grandstand(S, obj, rec, log=None):
    """HZ-N-04 田径场西侧看台（位置图线索）: concrete terraced seating facing east toward the
    track, rear/side walls, painted seat strips, guard rail and a white cantilevered steel canopy
    with curved underslung ribs and slender back columns."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 9.5)
    if "seat_bluegray" not in S.materials:
        S.mat("seat_bluegray", "#667b88", metallic=0.0, roughness=0.72)
    fr = oriented_frame(poly)
    ux, uy = fr["u"]; vx, vy = fr["v"]; c = fr["c"]; la, wb = fr["la"], fr["wb"]
    yaw_v = math.degrees(math.atan2(vy, vx))
    def W(a, b, z=0.0):
        return (c[0] + ux * a + vx * b, c[1] + uy * a + vy * b, z)
    def B(mat, a, b, z0, sx, sy, sz, top=True, yaw=None):
        px, py, _ = W(a, b)
        box_obj(obj, mat, px, py, z0, sx, sy, sz, yaw=yaw_v if yaw is None else yaw, top=top)
    # concrete plinth / podium under the whole stand
    extrude(obj, poly, 0.0, 1.0, mat="concrete_light", top=True)
    wall_ring_band(obj, poly, 0.78, 1.0, 0.0, 0.16, mat="stone_trim_light")
    # terraces: low on the east side (b negative = east, toward the track), rising to the west
    n_tiers = 7
    step_d = (wb - 2.5) / n_tiers
    tier_info = []
    for k in range(n_tiers):
        b0 = -wb / 2.0 + 1.05 + k * step_d
        bm = b0 + step_d * 0.5
        zt = 1.0 + (k + 1) * 0.585
        B("concrete_light", 0.0, bm, 1.0, step_d * 0.99, la - 2.6, zt - 1.0)
        # seat strip set back on each tread
        B("seat_bluegray", 0.0, b0 + step_d * 0.40, zt, step_d * 0.56, la - 5.6, 0.075)
        tier_info.append((k, b0, bm, zt))
    # rear wall on the west, side cheek walls north/south
    B("wall_lightstone", 0.0, wb / 2.0 - 0.50, 0.0, 0.62, la - 0.8, 6.25)
    B("stone_trim_light", 0.0, wb / 2.0 - 0.50, 6.25, 0.82, la - 0.5, 0.20)
    for sg in (-1, 1):
        B("concrete", sg * (la / 2.0 - 0.45), 0.0, 1.0, 0.56, wb - 0.9, 5.15)
        B("stone_trim_light", sg * (la / 2.0 - 0.45), 0.0, 6.15, 0.68, wb - 0.75, 0.16)
    # two stepped aisles, expressed as light concrete strips and slim dark handrails
    for a_aisle in (-la * 0.27, la * 0.24):
        for k, b0, bm, zt in tier_info:
            B("concrete", a_aisle, b0 + step_d * 0.82, zt, step_d * 0.24, 1.05, 0.045)
        # aisle handrail rising with the tiers: fabricated as three sloping rail ribbons
        bx0, bz0 = -wb / 2.0 + 1.15, 1.0
        bx1, bz1 = wb / 2.0 - 1.05, 1.0 + n_tiers * 0.585
        for ra in (-0.48, 0.48):
            p0, p1 = W(a_aisle + ra, bx0, bz0 + 0.95), W(a_aisle + ra, bx1, bz1 + 0.95)
            # thin sloped handrail strip as a ruled quad extruded slightly sideways
            sxv = ux * 0.045
            emit(obj, "metal_dark", [(p0[0] - sxv, p0[1] - uy * 0.045, p0[2]), (p0[0] + sxv, p0[1] + uy * 0.045, p0[2]),
                                      (p1[0] + sxv, p1[1] + uy * 0.045, p1[2]), (p1[0] - sxv, p1[1] - uy * 0.045, p1[2])])
        for k in range(0, n_tiers + 1):
            bb = bx0 + (bx1 - bx0) * k / n_tiers
            zz = 1.0 + (bz1 - bz0) * k / n_tiers + 0.95
            for ra in (-0.48, 0.48):
                px, py, _ = W(a_aisle + ra, bb, 0.0)
                add_cylinder(obj, "metal_dark", px, py, zz - 0.95, zz, 0.035, 0.035, n=6, top=False)
    # guard rail along the lower east front edge
    for k in range(19):
        aa = -la / 2.0 + 1.6 + (la - 3.2) * k / 18.0
        px, py, _ = W(aa, -wb / 2.0 + 0.55, 0.0)
        add_cylinder(obj, "metal_dark", px, py, 1.0, 2.06, 0.045, 0.045, n=6, top=False)
    B("metal_dark", 0.0, -wb / 2.0 + 0.55, 2.03, 0.075, la - 3.0, 0.065)
    B("metal_dark", 0.0, -wb / 2.0 + 0.55, 1.45, 0.045, la - 3.0, 0.045)
    # ================= white cantilever canopy =================
    bE = -wb / 2.0 - 2.35       # east overhang tip above the lower seats
    bW = wb / 2.0 + 0.55        # west back edge
    zLow, zHigh, camber, thick = 8.18, 9.27, 0.13, 0.15
    def roof_z(a, b):
        t = (b - bE) / (bW - bE)
        midb = (bE + bW) / 2.0
        half = (bW - bE) / 2.0
        return zLow + (zHigh - zLow) * t + camber * (1.0 - ((b - midb) / half) ** 2)
    a0, a1 = -la / 2.0 - 0.75, la / 2.0 + 0.75
    NA, NB = 8, 6
    for ia in range(NA):
        aa = a0 + (a1 - a0) * ia / NA
        ab = a0 + (a1 - a0) * (ia + 1) / NA
        for ib in range(NB):
            bb = bE + (bW - bE) * ib / NB
            bc = bE + (bW - bE) * (ib + 1) / NB
            za, zb = roof_z(aa, bb), roof_z(ab, bc)
            # upper surface (off-white painted steel skin)
            emit(obj, "wall_white", [W(aa, bb, roof_z(aa, bb)), W(ab, bb, roof_z(ab, bb)), W(ab, bc, roof_z(ab, bc)), W(aa, bc, roof_z(aa, bc))])
            emit(obj, "roof_silver_dark", [W(aa, bb + 0.001, roof_z(aa, bb) - thick), W(aa, bc, roof_z(aa, bc) - thick), W(ab, bc, roof_z(ab, bc) - thick), W(ab, bb + 0.001, roof_z(ab, bb) - thick)])
    # perimeter fascia ribbons
    def fascia(pa, pb, ha, hb):
        emit(obj, "wall_ivory", [pa, pb, (pb[0], pb[1], hb), (pa[0], pa[1], ha)])
        emit(obj, "wall_ivory", [pb, pa, (pa[0], pa[1], ha), (pb[0], pb[1], hb)])
    for ia in range(NA):
        aa = a0 + (a1 - a0) * ia / NA
        ab = a0 + (a1 - a0) * (ia + 1) / NA
        for bb, zc in ((bE, roof_z(0, bE)), (bW, roof_z(0, bW))):
            z1 = roof_z(aa, bb); z2 = roof_z(ab, bb)
            pa = W(aa, bb, z1); pb = W(ab, bb, z2)
            for zoff0, zoff1 in ((0.0, 0.0), (-thick, -thick)):
                pass
            emit(obj, "wall_ivory", [W(aa, bb, z1 - thick), W(ab, bb, z2 - thick), W(ab, bb, z2), W(aa, bb, z1)])
            emit(obj, "wall_ivory", [W(ab, bb, z2 - thick), W(aa, bb, z1 - thick), W(aa, bb, z1), W(ab, bb, z2)])
    for aa in (a0, a1):
        for ib in range(NB):
            bb = bE + (bW - bE) * ib / NB; bc = bE + (bW - bE) * (ib + 1) / NB
            z1 = roof_z(aa, bb); z2 = roof_z(aa, bc)
            emit(obj, "wall_ivory", [W(aa, bb, z1 - thick), W(aa, bb, z1), W(aa, bc, z2), W(aa, bc, z2 - thick)])
            emit(obj, "wall_ivory", [W(aa, bb, z1), W(aa, bb, z1 - thick), W(aa, bc, z2 - thick), W(aa, bc, z2)])
    # underslung curved ribs (project out over the east seats, no front columns)
    n_ribs = 11
    rib_w = 0.16
    for k in range(n_ribs):
        ar = a0 + 1.9 + (a1 - a0 - 3.8) * k / (n_ribs - 1)
        NSb = 10
        for ib in range(NSb):
            bb = bE + 0.2 + (bW - bE - 0.2) * ib / NSb
            bc = bE + 0.2 + (bW - bE - 0.2) * (ib + 1) / NSb
            zb = roof_z(ar, bb) - thick - 0.075
            zc = roof_z(ar, bc) - thick - 0.075
            # bottom web
            emit(obj, "roof_silver_dark", [W(ar - rib_w, bb, zb - 0.10), W(ar - rib_w, bc, zc - 0.10), W(ar + rib_w, bc, zc - 0.10), W(ar + rib_w, bb, zb - 0.10)])
            emit(obj, "roof_silver_dark", [W(ar - rib_w, bc, zc - 0.10), W(ar - rib_w, bb, zb - 0.10), W(ar + rib_w, bb, zb - 0.10), W(ar + rib_w, bc, zc - 0.10)])
            # side webs
            for sa in (-rib_w, rib_w):
                pts = [W(ar + sa, bb, zb), W(ar + sa, bc, zc), W(ar + sa, bc, zc - 0.10), W(ar + sa, bb, zb - 0.10)]
                emit(obj, "roof_silver_dark", pts)
                emit(obj, "roof_silver_dark", list(reversed(pts)))
    # slender white-grey back columns
    for k in range(7):
        ar = a0 + 3.0 + (a1 - a0 - 6.0) * k / 6.0
        bcol = wb / 2.0 - 1.15
        zt = roof_z(ar, bcol) - thick - 0.08
        px, py, _ = W(ar, bcol, 0.0)
        add_cylinder(obj, "roof_silver", px, py, 4.85, zt, 0.19, 0.15, n=10, top=False)
        box_obj(obj, "roof_silver_dark", px, py, zt - 0.18, 0.62, 0.62, 0.18, yaw=yaw_v, top=True)
        box_obj(obj, "roof_silver_dark", px, py, 4.85, 0.52, 0.52, 0.22, yaw=yaw_v, top=True)
    if log is not None:
        log.append("%s grandstand: tiers=%d seatTop=%.2f canopy z=%.2f..%.2f ribs=%d backCols=7" % (bid, n_tiers, 1.0 + n_tiers * 0.585, zLow, zHigh + camber, n_ribs))
    return {"style": "grandstand"}


def _poly_x_span(poly, y):
    xs = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ay <= y < by) or (by <= y < ay):
            t = (y - ay) / (by - ay)
            xs.append(ax + (bx - ax) * t)
    if len(xs) < 2:
        return None
    return min(xs), max(xs)


def build_arena(S, obj, rec, log=None):
    """HZ-N-05 北校区体育馆（确认性较高）: long-span sports hall with a barrel-vaulted,
    dark gray-brown ribbed metal roof, longitudinal standing seams, raised skylight panels,
    glazed south gable + large lobby curtain wall, pale stone portal frame with multiple
    horizontal beams, projecting steel canopy, flanking glass boxes and broad red-brown
    steps/terrace.  Height ≈28 m; schematic reconstruction from public imagery."""
    bid = rec["id"]
    poly = prep_poly(rec["_poly"])
    H = float(rec.get("height_m") or 28.0)
    for nm, hx, me, ro in (("roof_bronze_dark", "#4f413c", 0.50, 0.48), ("roof_bronze_mid", "#5e4c44", 0.50, 0.46),
                           ("roof_bronze_rib", "#6e594e", 0.52, 0.44), ("gate_gray_stone", "#b7b3a8", 0.0, 0.86)):
        if nm not in S.materials:
            S.mat(nm, hx, metallic=me, roughness=ro)
    eave = 19.42
    extrude(obj, poly, 0.0, 7.15, mat="wall_redbrick")
    extrude(obj, poly, 7.15, eave, mat="roof_metal_red_alt", bottom=False)
    plinth = offset_poly(poly, 0.42)
    if poly_valid(plinth):
        extrude(obj, plinth, 0.0, 1.12, mat="stone_base_darkbrown")
    wall_ring_band(obj, poly, 6.95, 7.32, 0.0, 0.16, mat="stone_trim_warm")
    wall_ring_band(obj, poly, eave - 1.25, eave - 0.88, 0.0, 0.16, mat="roof_silver_dark")
    wall_ring_band(obj, poly, eave - 0.88, eave + 0.28, 0.0, 0.46, mat="roof_silver_dark", top=True)
    # perimeter pilasters / structural buttresses in silver-grey metal
    for ei in range(len(poly)):
        a, b = poly[ei], poly[(ei + 1) % len(poly)]
        L_e = math.hypot(b[0] - a[0], b[1] - a[1])
        if L_e < 3.0:
            continue
        nb = max(2, int(round(L_e / 6.4)))
        for bi in range(nb + 1):
            s = L_e * bi / nb
            s = min(max(s, 0.32), L_e - 0.32)
            wall_box(obj, "roof_silver_dark", a, b, s - 0.29, s + 0.29, 1.12, eave + 0.36, 0.0, 0.48, top=True, bottom=False, ends=True)
        # upper clerestory ribbon glazing on the long east/west walls
        if L_e > 24.0:
            # detect whether this is a long side (not the south main front which gets the lobby)
            nbw = max(4, int(round(L_e / 3.9)))
            for bi in range(nbw):
                s = (bi + 0.5) * L_e / nbw
                add_window(obj, a, b, s, L_e / nbw * 0.78, 10.25, 12.6, glass=("glass_bluegrey", "glass_dark", "glass_teal", "glass_blue_dark")[bi % 4],
                           frame="frame_dark", reveal="roof_silver_dark", sill_mat="roof_silver_dark", mull=1, transom=0, sill_depth=0.12)
    # ================= south lobby front =================
    ei_s, sc, Le, sp, sq = south_info(poly, 25.0)
    pfr = portico_frame(sp, sq, sc)
    ent_w = 24.2
    ent_hw = ent_w / 2.0
    z_floor = 1.12
    # monumental pale-grey stone portal (two pylons + lintel + two horizontal beams)
    for sg in (-1, 1):
        pf_box(obj, "gate_gray_stone", pfr, sg * (ent_hw + 1.15) - 1.05, sg * (ent_hw + 1.15) + 1.05, -0.15, 1.55, 0.0, 10.35, top=True, bottom=False, ends=True)
        pf_box(obj, "stone_trim_light", pfr, sg * (ent_hw + 1.15) - 1.22, sg * (ent_hw + 1.15) + 1.22, -0.15, 1.72, 10.35, 10.70, top=True, bottom=True, ends=True)
    pf_box(obj, "gate_gray_stone", pfr, -ent_hw - 2.35, ent_hw + 2.35, -0.15, 1.62, 9.55, 10.72, top=True, bottom=True, ends=True)
    pf_box(obj, "stone_trim_light", pfr, -ent_hw - 2.55, ent_hw + 2.55, -0.15, 1.82, 10.72, 11.02, top=True, bottom=True, ends=True)
    for zb, mt in ((7.92, "stone_trim"), (8.55, "gate_gray_stone")):
        pf_box(obj, mt, pfr, -ent_hw - 2.05, ent_hw + 2.05, -0.10, 1.35, zb, zb + 0.42, top=True, bottom=True, ends=True)
    # tall lobby curtain wall
    col_bounds = [sc - ent_hw + k * ent_w / 10.0 for k in range(11)]
    rows = [z_floor + 0.08, 3.75, 4.02, 7.74]
    curtain_grid(obj, sp, sq, col_bounds, rows, glasses=("glass_teal", "glass_bluegrey", "glass_dark", "glass_blue_dark", "glass_teal_light", "glass_light"),
                 frame_mat="frame_dark", glass_off=0.155, frame_off=0.215, mull_w=0.10, transom_w=0.13, seed=7)
    for k in range(0, 11):
        if k % 2 == 0:
            wall_box(obj, "gate_gray_stone", sp, sq, col_bounds[k] - 0.23, col_bounds[k] + 0.23, z_floor, 7.96, 0.10, 0.46, top=True, bottom=False, ends=True)
    # projecting flat steel canopy over entrance
    pf_box(obj, "roof_silver_dark", pfr, -ent_hw - 4.6, ent_hw + 4.6, 1.2, 5.55, 9.02, 9.23, top=True, bottom=True, ends=True, top_mat="roof_silver")
    pf_box(obj, "roof_silver", pfr, -ent_hw - 4.75, ent_hw + 4.75, 5.55, 5.72, 8.92, 9.31, top=True, bottom=True, ends=True)
    for sg in (-1, 1):
        pt = pf_pt(pfr, sg * (ent_hw + 3.7), 5.10, 0.0)
        add_cylinder(obj, "roof_silver", pt[0], pt[1], z_floor, 9.04, 0.17, 0.15, n=10, top=False)
    # red-brown plaza, raised terrace and wide flight of steps
    pf_box(obj, "stone_trim_warm", pfr, -ent_hw - 6.0, ent_hw + 6.0, 0.0, 7.4, 0.0, z_floor, top=True, bottom=False, ends=True, top_mat="brick_red_brown")
    nst = 6
    rise = z_floor / (nst + 1)
    for i in range(1, nst + 1):
        zt = z_floor - i * rise
        half = ent_hw + 5.6 - (i - 1) * 0.30
        pf_box(obj, "stone_steps", pfr, -half, half, 7.4 + (i - 1) * 0.58, 7.4 + i * 0.58 + 0.04, 0.0, zt, top=True, bottom=False, ends=True, top_mat="brick_red_brown" if i <= 2 else None)
    for sg in (-1, 1):
        pt = pf_pt(pfr, sg * (ent_hw + 6.35), 5.6, 0.0)
        # cheek walls follow the stair slope as simple red-brown stepped blocks
        for i in range(3):
            pf_box(obj, "brick_red_brown", pfr, sg * (ent_hw + 6.15) - 0.38 + (0 if sg > 0 else 0), sg * (ent_hw + 6.15) + 0.38, 2.2 + i * 2.0, 4.2 + i * 2.0, 0.0, z_floor - i * rise + 0.32, top=True, bottom=True, ends=True)
    # flanking glass boxes (two wings of the front foyer)
    for sg in (-1, 1):
        c0 = sg * (ent_hw + 4.55)
        pf_box(obj, "frame_silver_dark", pfr, c0 - 2.45, c0 + 2.45, 0.0, 2.05, 1.05, 8.15, top=True, bottom=False, ends=True)
        pf_box(obj, "glass_bluegrey", pfr, c0 - 2.30, c0 + 2.30, 0.25, 2.10, 1.25, 7.92, top=False, bottom=False, ends=True)
        for sfrac in (-2.3, -1.15, 0.0, 1.15, 2.3):
            pf_box(obj, "frame_silver", pfr, c0 + sfrac - 0.055, c0 + sfrac + 0.055, 2.08, 2.14, 1.18, 8.0, top=True, bottom=False, ends=True)
        for zz in (1.2, 3.3, 5.4, 7.4, 8.05):
            pf_box(obj, "frame_silver", pfr, c0 - 2.38, c0 + 2.38, 2.09, 2.15, zz, zz + 0.09, top=True, bottom=False, ends=True)
        pf_box(obj, "roof_silver_dark", pfr, c0 - 2.62, c0 + 2.62, 0.0, 2.28, 8.15, 8.32, top=True, bottom=True, ends=True)
    # ================= vaulted metal roof =================
    ys = min(p[1] for p in poly); yn = max(p[1] for p in poly)
    y0, y1 = ys + 0.03, yn - 0.03
    nsta = 42
    NS = 14
    ROOF_E = eave + 0.10
    peak = H - 0.14
    rise = peak - ROOF_E
    ov = 0.62
    stations = []
    for i in range(nsta + 1):
        y = y0 + (y1 - y0) * i / nsta
        sp_ = _poly_x_span(poly, min(max(y, ys + 0.02), yn - 0.02))
        xl, xr = sp_
        stations.append((y, xl - ov, xr + ov))
    def arch_z(u):
        u = min(max(u, 0.0), 1.0)
        return ROOF_E + rise * (math.sin(math.pi * u) ** 0.88)
    def SP(i, k, dz=0.0):
        y, xl, xr = stations[i]
        u = k / float(NS)
        return (xl + (xr - xl) * u, y, arch_z(u) + dz)
    # main skin with subtle longitudinal colour bands
    for i in range(nsta):
        for k in range(NS):
            mat = ("roof_bronze_dark", "roof_bronze_mid", "roof_bronze_dark", "roof_bronze_rib")[k % 4]
            emit(obj, mat, [SP(i, k), SP(i, k + 1), SP(i + 1, k + 1), SP(i + 1, k)])
    # longitudinal standing seams / purlin lines
    for k in range(1, NS):
        u0 = (k - 0.075) / NS; u1 = (k + 0.075) / NS
        for i in range(nsta):
            y, xl, xr = stations[i]; yn_, xlb, xrb = stations[i + 1]
            emit(obj, "roof_bronze_rib", [(xl + (xr - xl) * u0, y, arch_z(u0) + 0.055), (xl + (xr - xl) * u1, y, arch_z(u1) + 0.055),
                                          (xlb + (xrb - xlb) * u1, yn_, arch_z(u1) + 0.055), (xlb + (xrb - xlb) * u0, yn_, arch_z(u0) + 0.055)])
    # transverse structural ribs at regular stations
    rib_idx = [int(round(1.0 + (nsta - 2.0) * j / 21.0)) for j in range(22)]
    for ri in sorted(set(rib_idx)):
        ya = stations[ri][0]
        for i0, i1 in ((ri - 1, ri), (ri, ri + 1)):
            pass
        for i in range(nsta):
            if not (stations[i][0] - 0.16 < ya < stations[i + 1][0] + 0.16):
                pass
        # rib spans between ya-0.17 and ya+0.17: interpolate span at these y
        yr0, yr1 = ya - 0.17, ya + 0.17
        sp0 = _poly_x_span(poly, min(max(yr0, ys + 0.02), yn - 0.02)); sp1 = _poly_x_span(poly, min(max(yr1, ys + 0.02), yn - 0.02))
        if sp0 is None or sp1 is None:
            continue
        xl0, xr0 = sp0[0] - ov, sp0[1] + ov; xl1, xr1 = sp1[0] - ov, sp1[1] + ov
        for k in range(NS):
            u0, u1 = k / NS, (k + 1) / NS
            a = (xl0 + (xr0 - xl0) * u0, yr0, arch_z(u0) + 0.095); b = (xl0 + (xr0 - xl0) * u1, yr0, arch_z(u1) + 0.095)
            c2 = (xl1 + (xr1 - xl1) * u1, yr1, arch_z(u1) + 0.095); d = (xl1 + (xr1 - xl1) * u0, yr1, arch_z(u0) + 0.095)
            emit(obj, "roof_bronze_rib", [a, b, c2, d])
    # raised skylight strips on the northern half of the vault (five longitudinal runs of rectangular lights)
    ysk0 = y0 + (y1 - y0) * 0.42
    ysk1 = y0 + (y1 - y0) * 0.91
    npan = 13
    for uc in (0.355, 0.4275, 0.50, 0.5725, 0.645):
        du = 0.028
        for pj in range(npan):
            ya = ysk0 + (ysk1 - ysk0) * pj / npan + 0.16
            yb = ysk0 + (ysk1 - ysk0) * (pj + 1) / npan - 0.16
            def Q(yv, u, dz):
                spv = _poly_x_span(poly, yv)
                if spv is None:
                    return None
                xl, xr = spv[0] - ov, spv[1] + ov
                return (xl + (xr - xl) * u, yv, arch_z(u) + dz)
            # pale metal frame and raised light-blue glass panel
            frp = [Q(ya - 0.12, uc - du * 1.18, 0.155), Q(ya - 0.12, uc + du * 1.18, 0.155), Q(yb + 0.12, uc + du * 1.18, 0.155), Q(yb + 0.12, uc - du * 1.18, 0.155)]
            glp = [Q(ya, uc - du, 0.20), Q(ya, uc + du, 0.20), Q(yb, uc + du, 0.20), Q(yb, uc - du, 0.20)]
            if all(frp) and all(glp):
                emit(obj, "metal_light", frp)
                emit(obj, "glass_sky", glp)
                # thin shadow edge on south side of each light
                emit(obj, "frame_silver", [Q(ya - 0.12, uc - du * 1.18, 0.158), Q(ya - 0.12, uc + du * 1.18, 0.158), Q(ya + 0.02, uc + du * 1.18, 0.197), Q(ya + 0.02, uc - du * 1.18, 0.197)])
    # gable ends
    ysg = y0 + 0.015
    spg = _poly_x_span(poly, ys + 0.03)
    xl, xr = spg[0] - ov, spg[1] + 0.03
    arc = [(xl + (xr - xl) * k / NS, arch_z(k / NS)) for k in range(NS + 1)]
    baseL = (xl, ROOF_E - 0.02)
    for k in range(1, NS):
        a = (arc[k][0], ysg, arc[k][1]); b = (arc[k + 1][0], ysg, arc[k + 1][1])
        emit(obj, "glass_bluegrey", [(baseL[0], ysg, baseL[1]), a, b])
        emit(obj, "glass_bluegrey", [a, (baseL[0], ysg, baseL[1]), b])
    # silvery mullions & arched gable ribs on the glazed south gable
    for k in range(1, 12):
        xx = xl + (xr - xl) * k / 12.0
        uu = (xx - xl) / (xr - xl)
        zt = arch_z(uu)
        wbox = 0.085 if k % 2 else 0.13
        emit(obj, "mullion_silver", [(xx - wbox, ysg - 0.10, ROOF_E), (xx + wbox, ysg - 0.10, ROOF_E), (xx + wbox, ysg - 0.10, zt), (xx - wbox, ysg - 0.10, zt)])
    for k in range(1, NS, 2):
        u0, u1 = k / NS, (k + 1) / NS
        xx0 = xl + (xr - xl) * u0; xx1 = xl + (xr - xl) * u1
        z0, z1 = arch_z(u0), arch_z(u1)
        for yy in (ysg - 0.10, ysg - 0.14):
            emit(obj, "mullion_silver", [(xx0, yy, z0), (xx1, yy + 0.002, z1), (xx1, yy + 0.002, z1 + 0.11), (xx0, yy, z0 + 0.11)])
    # north gable: solid bronze metal wall
    yng = y1 - 0.015
    spn = _poly_x_span(poly, yn - 0.03)
    xl, xr = spn[0] - ov, spn[1] + ov
    for k in range(NS):
        a = (xl + (xr - xl) * k / NS, yng, arch_z(k / NS)); b = (xl + (xr - xl) * (k + 1) / NS, yng, arch_z((k + 1) / NS))
        emit(obj, "roof_bronze_dark", [(xl + (xr - xl) * k / NS, yng, ROOF_E), a, b, (xl + (xr - xl) * (k + 1) / NS, yng, ROOF_E)])
        emit(obj, "roof_bronze_dark", [(xl + (xr - xl) * (k + 1) / NS, yng, ROOF_E), b, a, (xl + (xr - xl) * k / NS, yng, ROOF_E)])
    if log is not None:
        log.append("%s arena: H=%.1f eave=%.2f vaultRise=%.2f stations=%d ribs=%d skylights=%dx%d lobbyW=%.1f" %
                   (bid, H, ROOF_E, rise, nsta, len(set(rib_idx)), 5, npan, ent_w))
    return {"style": "arena"}


# =====================================================================================
# PART 5 — site: terrain, roads, sports, entrances, landscape & instanced trees
# =====================================================================================
G_TERRAIN = "GRP_00_Terrain"
G_ROADS = "GRP_01_Roads_and_Paving"
G_WATER = "GRP_02_Water"
G_SPORTS = "GRP_03_Sports"
G_BLD = "GRP_04_Buildings"
G_ENTR = "GRP_05_Entrance"
G_LAND = "GRP_06_Landscape"


def _gp(S, name, mat, pts, order, group):
    S.add_ground(name, mat, pts, z=GZ(order), order=order, group=group)


def _rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _ellipse(cx, cy, rx, ry, n=40, rot=0.0, a0=0.0, a1=2 * math.pi):
    out = []
    c, s = math.cos(rot), math.sin(rot)
    for k in range(n):
        a = a0 + (a1 - a0) * k / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + c * x - s * y, cy + s * x + c * y))
    return out


def _stadium(cx, cy, r, h, n_arc=22):
    pts = []
    for k in range(n_arc + 1):
        a = math.pi * k / n_arc
        pts.append((cx + r * math.cos(a), cy + h + r * math.sin(a)))
    for k in range(n_arc + 1):
        a = math.pi + math.pi * k / n_arc
        pts.append((cx + r * math.cos(a), cy - h + r * math.sin(a)))
    return pts


def _ring_flat(S, name, mat, outer, inner, order, group):
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        _gp(S, name, mat, [outer[i], outer[j], inner[j], inner[i]], order, group)


def _build_track(S, cx, cy):
    grp = G_SPORTS
    R_out, R_in, h = 49.05, 39.75, 40.3
    n_arc = 26
    # note _stadium with h: top arc centred at cy+h, bottom at cy-h
    # rubber apron border
    ap_o = _stadium(cx, cy + 1.4, R_out + 2.6, h, n_arc)
    ap_i = _stadium(cx, cy + 1.4, R_out, h, n_arc)
    _ring_flat(S, "track_apron", "sports_apron", ap_o, ap_i, 6, grp)
    # infield turf (entire inner stadium) and mowing bands
    _gp(S, "track_infield_turf", "sports_green", _stadium(cx, cy, R_in - 0.04, h, n_arc), 7, grp)
    # mowing stripes clipped to central rectangle of the pitch
    np_ = 10
    for k in range(np_):
        if k % 2 == 0:
            y0 = cy - 46.0 + 92.0 * k / np_; y1 = cy - 46.0 + 92.0 * (k + 1) / np_
            _gp(S, "track_mowing_stripe", "sports_green_alt", _rect(cx - 32.4, cx + 32.4, y0, y1), 8, grp)
    # tartan track lanes (6 lanes, alternating subtle reds)
    nlanes = 6
    lw = (R_out - R_in) / nlanes
    for k in range(nlanes):
        r0 = R_in + k * lw; r1 = r0 + lw
        o = _stadium(cx, cy, r1, h, n_arc); i = _stadium(cx, cy, r0, h, n_arc)
        _ring_flat(S, "track_tartan_lane", "sports_tartan_red" if k % 2 == 0 else "sports_tartan_red_alt", o, i, 9, grp)
    # lane lines (7 boundaries) as narrow rings
    for k in range(nlanes + 1):
        rr = R_in + k * lw
        w = 0.05 if k not in (0, nlanes) else 0.07
        o = _stadium(cx, cy, rr + w, h, n_arc); i = _stadium(cx, cy, rr - w, h, n_arc)
        _ring_flat(S, "track_lane_line", "sports_track_line", o, i, 10, grp)
    # football pitch (soccer) on the turf — touchlines, halfway line, centre circle, boxes, penalty spots
    L, W = 105.0, 68.0
    xl, xr, yb, yt = cx - W / 2, cx + W / 2, cy - L / 2, cy + L / 2
    lwline = 0.16
    def line(x0, y0, x1, y1):
        _gp(S, "pitch_line", "sports_line", _rect(x0 - lwline / 2, x1 + lwline / 2, y0 - lwline / 2, y1 + lwline / 2) if x0 == x1 or y0 == y1 else _rect(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)), 11, grp)
    line(xl, yb, xr, yb + lwline); line(xl, yt - lwline, xr, yt); line(xl, yb, xl + lwline, yt); line(xr - lwline, yb, xr, yt)
    line(xl, cy - lwline / 2, xr, cy + lwline / 2)
    # centre circle + centre spot
    for ww in (0, 1):
        o = _ellipse(cx, cy, 9.15 + 0.09, 9.15 + 0.09, 40); i = _ellipse(cx, cy, 9.15 - 0.09, 9.15 - 0.09, 40)
        _ring_flat(S, "pitch_centre_circle", "sports_line", o, i, 11, grp)
    _gp(S, "pitch_centre_spot", "sports_line", _ellipse(cx, cy, 0.24, 0.24, 10), 11, grp)
    # penalty / goal areas at south and north ends
    for sg in (-1, 1):
        if sg < 0:
            yl = yb; pw, pd = 40.32, 16.5; gw, gd = 18.32, 5.5
        else:
            yl = yt; pw, pd = 40.32, 16.5; gw, gd = 18.32, 5.5
        def boxline(xa, xb, ya, yb_):
            line(xa, ya, xb, ya + lwline); line(xa, yb_ - lwline, xb, yb_); line(xa, ya, xa + lwline, yb_); line(xb - lwline, ya, xb, yb_)
        y0 = yl if sg < 0 else yl - pd; boxline(cx - pw / 2, cx + pw / 2, y0, y0 + pd)
        y0g = yl if sg < 0 else yl - gd; boxline(cx - gw / 2, cx + gw / 2, y0g, y0g + gd)
        py_ = yl + sg * 11.0
        _gp(S, "pitch_penalty_spot", "sports_line", _ellipse(cx, py_, 0.22, 0.22, 10), 11, grp)
    # four corner arcs (approximated quarter rings)
    for cxm, symx in ((xl, 1), (xr, -1)):
        for cym, symy in ((yb, 1), (yt, -1)):
            a0 = {(1, 1): 0.0, (-1, 1): math.pi / 2, (-1, -1): math.pi, (1, -1): 3 * math.pi / 2}[(symx, symy)]
            o = [(cxm + symx * 1.0 * math.cos(a0 + 0.0) if False else cxm + 1.0 * math.cos(a0 + (math.pi / 2) * k / 5), cym + 1.0 * math.sin(a0 + (math.pi / 2) * k / 5)) for k in range(6)]
            # draw as thin fan edges
            _gp(S, "pitch_corner_arc", "sports_line", [(cxm, cym)] + o, 11, grp)


def _tree_prototypes(S):
    """Local ENU prototypes with nominal canopy radius 1.0 and height 1.0 (trunk at origin)."""
    from hz_scene import Object3D
    protos = OrderedDict()
    # T1 — broad evergreen camphor-like crown, irregular rounded dome
    o = Object3D("T1", "proto", "tree_proto")
    add_cylinder(o, "trunk", 0.0, 0.0, 0.0, 0.50, 0.062, 0.048, n=8, top=False)
    add_cylinder(o, "trunk", 0.0, 0.0, 0.44, 0.62, 0.052, 0.035, n=7, top=False)
    add_icosa_blob(o, "leaf_dark", 0.0, 0.0, 0.68, 0.66, 0.64, 0.34, seed=11, jitter=0.13)
    add_icosa_blob(o, "leaf_mid", 0.30, 0.14, 0.64, 0.46, 0.43, 0.30, seed=12, jitter=0.15)
    add_icosa_blob(o, "leaf_dark", -0.30, -0.15, 0.66, 0.48, 0.46, 0.32, seed=13, jitter=0.15)
    add_icosa_blob(o, "leaf_mid", -0.10, 0.30, 0.70, 0.44, 0.42, 0.28, seed=14, jitter=0.14)
    add_icosa_blob(o, "leaf_light", 0.12, -0.24, 0.76, 0.40, 0.38, 0.24, seed=15, jitter=0.12)
    protos["T1_round_evergreen"] = {"title": "香樟型·常绿阔叶圆冠", "faces": o.faces, "species_note": "低模原型示意，非树种实测"}
    # T2 — broad deciduous zelkova/plane-like spreading crown, lighter airy tiers
    o = Object3D("T2", "proto", "tree_proto")
    add_cylinder(o, "trunk", 0.0, 0.0, 0.0, 0.44, 0.060, 0.045, n=8, top=False)
    add_cylinder(o, "branch", 0.05, 0.02, 0.34, 0.64, 0.040, 0.026, n=6, top=False)
    add_icosa_blob(o, "leaf_mid", 0.0, 0.0, 0.70, 0.60, 0.60, 0.32, seed=21, jitter=0.15)
    add_icosa_blob(o, "leaf_light", 0.22, 0.24, 0.78, 0.46, 0.44, 0.26, seed=22, jitter=0.16)
    add_icosa_blob(o, "leaf_olive", -0.28, 0.16, 0.66, 0.44, 0.42, 0.29, seed=23, jitter=0.15)
    add_icosa_blob(o, "leaf_mid", -0.20, -0.28, 0.74, 0.48, 0.46, 0.27, seed=24, jitter=0.14)
    add_icosa_blob(o, "leaf_light", 0.28, -0.20, 0.64, 0.38, 0.38, 0.23, seed=25, jitter=0.15)
    protos["T2_spreading_deciduous"] = {"title": "榉树/法桐型·落叶开展树冠", "faces": o.faces, "species_note": "低模原型示意，非树种实测"}
    # T3 — conical/columnar evergreen (metasequoia / cedar-like stylised tiered crown)
    o = Object3D("T3", "proto", "tree_proto")
    add_cylinder(o, "trunk_dark", 0.0, 0.0, 0.0, 0.30, 0.056, 0.045, n=8, top=False)
    add_cylinder(o, "leaf_teal", 0.0, 0.0, 0.22, 0.56, 0.52, 0.33, n=12, top=False)
    add_cylinder(o, "leaf_dark", 0.0, 0.0, 0.44, 0.77, 0.38, 0.15, n=11, top=False)
    add_cylinder(o, "leaf_mid", 0.0, 0.0, 0.69, 0.93, 0.21, 0.055, n=10, top=False)
    add_cylinder(o, "leaf_dark", 0.0, 0.0, 0.88, 1.0, 0.075, 0.0, n=8, top=True)
    protos["T3_conical_evergreen"] = {"title": "水杉型·塔形针叶树", "faces": o.faces, "species_note": "低模原型示意，非树种实测"}
    # T4 — small ornamental multi-stem, olive/light foliage with sparse warm blossom accents
    o = Object3D("T4", "proto", "tree_proto")
    add_cylinder(o, "trunk", 0.0, 0.0, 0.0, 0.38, 0.047, 0.036, n=8, top=False)
    add_icosa_blob(o, "leaf_olive", -0.10, 0.04, 0.62, 0.50, 0.48, 0.34, seed=41, jitter=0.15)
    add_icosa_blob(o, "leaf_light", 0.24, 0.08, 0.68, 0.42, 0.40, 0.29, seed=42, jitter=0.15)
    add_icosa_blob(o, "leaf_olive", -0.24, -0.18, 0.72, 0.36, 0.38, 0.26, seed=43, jitter=0.16)
    add_icosa_blob(o, "leaf_mid", 0.06, -0.06, 0.84, 0.34, 0.32, 0.20, seed=44, jitter=0.14)
    add_icosa_blob(o, "flower_yellow", 0.30, 0.26, 0.74, 0.16, 0.15, 0.11, seed=45, jitter=0.20)
    protos["T4_ornamental_small"] = {"title": "桂花/鸡爪槭型·小乔花灌木", "faces": o.faces, "species_note": "低模原型示意，非树种实测"}
    return protos


def _inst_tree_faces(proto_faces, x, y, height, radius, rot_rad):
    c, s = math.cos(rot_rad), math.sin(rot_rad)
    for fc in proto_faces:
        pts = []
        for (lx, ly, lz) in fc.verts:
            tx = lx * c - ly * s
            ty = lx * s + ly * c
            pts.append((x + tx * radius, y + ty * radius, lz * height))
        yield pts, fc.mat


def build_site(S, recs, site, log=None):
    """Terrain, roads, sports grounds, entrances, trees & street furniture.
    All geometry is sourced from data/site/site_features.json (D) or OSM baseline; a few
    clearly-marked programme elements (axis paving, hedge parterres, kiosks) are schematic."""
    # ---------------- terrain: computed extent covers every neighbouring street ribbon ----------------
    # (Fix for floating edge fragments: the urban base must underlie the full exported road network,
    #  not only the original campus/study rectangle.  Extent is derived deterministically from the
    #  actual geometry that will be drawn below, plus a safety margin.)
    major_names = {"舟山东路", "湖州街", "沈半路", "树人街", "东教路", "衢州东街", "台州路", "景宁巷"}
    EXT = {"xmin": -600.0, "xmax": 560.0, "ymin": -560.0, "ymax": 520.0}

    def _ext(x, y, pad=0.0):
        if x - pad < EXT["xmin"]:
            EXT["xmin"] = x - pad
        if x + pad > EXT["xmax"]:
            EXT["xmax"] = x + pad
        if y - pad < EXT["ymin"]:
            EXT["ymin"] = y - pad
        if y + pad > EXT["ymax"]:
            EXT["ymax"] = y + pad

    # buildings, campus boundaries, sports grounds / trees
    for r in recs:
        for p in r.get("_poly") or []:
            _ext(float(p[0]), float(p[1]), 3.0)
    for nm, b in site.get("boundaries", {}).items():
        for p in b.get("ring_local_m", []) or []:
            _ext(float(p[0]), float(p[1]), 3.0)
    for sp_ in site.get("sports", []) or []:
        for p in sp_.get("outline_local_m") or []:
            _ext(float(p[0]), float(p[1]), 3.0)
    for vp in site.get("vegetation_points", []) or []:
        try:
            _ext(float(vp["local_m"][0]), float(vp["local_m"][1]), 5.0)
        except Exception:
            pass
    # every road ribbon that this function will draw (mirror the exact filter used below)
    for rd in site.get("roads", []) or []:
        pts0 = rd.get("centerline_local_m") or []
        if len(pts0) < 2:
            continue
        try:
            w = float(rd.get("width_m") or 4.0)
            nm_ = rd.get("name") or ""
            hw_ = rd.get("highway", "")
            if bool(rd.get("inside_campus")):
                pad = max(w, 1.8) / 2.0 + 1.2
            else:
                if not (nm_ in major_names or (hw_ in ("primary", "secondary", "tertiary") and w >= 12.0)):
                    continue
                if hw_ in ("footway", "path", "steps", "service", "pedestrian"):
                    continue
                pad = w / 2.0 + 2.0   # sidewalk ribbon + curb + octagon joins
            for p in pts0:
                _ext(float(p[0]), float(p[1]), pad)
        except Exception:
            continue
    # extra margin around all geometry for a clean horizon edge of the schematic urban ground
    tmargin = 18.0
    TU = (math.floor(EXT["xmin"] - tmargin), math.ceil(EXT["xmax"] + tmargin), math.floor(EXT["ymin"] - tmargin), math.ceil(EXT["ymax"] + tmargin))
    S.meta["terrain_urban_enu_bbox"] = list(TU)
    _gp(S, "urban_ground", "terrain_urban", _rect(TU[0], TU[1], TU[2], TU[3]), 0, G_TERRAIN)
    for nm, b in site.get("boundaries", {}).items():
        ring = b.get("ring_local_m", [])
        if len(ring) >= 3:
            _gp(S, "campus_ground_" + nm, "ground_campus", [(float(p[0]), float(p[1])) for p in ring], 1, G_TERRAIN)
            try:
                ap = offset_poly(prep_poly([(float(p[0]), float(p[1])) for p in ring]), -1.4)
                if poly_valid(ap):
                    _gp(S, "campus_inner_sward_" + nm, "ground_campus_pave", ap, 1, G_TERRAIN)
            except Exception:
                pass
    # ---------------- roads ----------------
    for rd in site.get("roads", []):
        path = rd.get("centerline_local_m") or []
        if len(path) < 2:
            continue
        path = [(float(p[0]), float(p[1])) for p in path]
        try:
            w = float(rd.get("width_m") or 4.0)
            nm = rd.get("name") or ""
            inside = bool(rd.get("inside_campus"))
            hw = rd.get("highway", "")
            rid = rd.get("id", "road")
            if not inside:
                # simplified urban context: named major streets only
                if not (nm in major_names or (hw in ("primary", "secondary", "tertiary") and w >= 12.0)):
                    continue
                if hw in ("footway", "path", "steps", "service", "pedestrian"):
                    continue
                _gp_side = True
                S.add_ribbon("city_sidewalk_" + rid, "road_sidewalk", path, w + 3.4, z=GZ(2), order=2, group=G_ROADS)
                S.add_ribbon("city_curb_" + rid, "road_curb", path, w + 0.55, z=GZ(2), order=2, group=G_ROADS)
                mat = "road_asphalt_dark" if hw in ("primary", "secondary") else "road_asphalt"
                S.add_ribbon("city_carriageway_" + rid, mat, path, w, z=GZ(3), order=3, group=G_ROADS)
                if w >= 12.0:
                    S.add_ribbon("city_centerline_" + rid, "road_marking_yellow", path, 0.16, z=GZ(4), order=4, group=G_ROADS)
            else:
                kind = rd.get("kind") or ""
                if kind == "footway" or hw in ("footway", "path", "pedestrian", "steps"):
                    S.add_ribbon("campus_footway_" + rid, "road_campus_path", path, max(w, 1.8), z=GZ(5), order=5, group=G_ROADS)
                elif kind == "vehicular" or w >= 5.5:
                    S.add_ribbon("campus_road_" + rid, "road_campus_asphalt", path, w, z=GZ(4), order=4, group=G_ROADS)
                else:
                    S.add_ribbon("campus_service_" + rid, "road_campus_asphalt", path, w, z=GZ(4), order=4, group=G_ROADS)
        except Exception as ex:
            if log is not None:
                log.append("road skip %s: %s" % (rd.get("id"), ex))
    # ---------------- hardscape aprons around major buildings ----------------
    rec_by_id = {r["id"]: r for r in recs}
    for bid, dist in (("HZ-S-20", 3.0), ("HZ-S-13", 2.2), ("HZ-S-10", 2.2), ("HZ-S-14", 1.8), ("HZ-N-05", 2.4), ("HZ-N-04", 1.4)):
        r = rec_by_id.get(bid)
        if not r:
            continue
        try:
            ap = offset_poly(prep_poly(r["_poly"]), -dist)
            if poly_valid(ap):
                _gp(S, "apron_" + bid, "plaza_stone", ap, 2, G_ROADS)
        except Exception:
            pass
    # ---------------- formal axis & plazas (schematic paving programme) ----------------
    # South gate forecourt + processional axis + oval / round garden plazas
    _gp(S, "south_gate_forecourt", "plaza_stone_light", [(-62, -379), (-6, -379), (-4, -364), (-10, -352), (-57, -352), (-64, -364)], 5, G_ROADS)
    S.add_ribbon("south_axis_promenade_base", "plaza_stone", [(-33.6, -357.0), (-34.6, -330.0), (-35.4, -300.0), (-36.2, -260.0), (-37.0, -208.0), (-37.0, -150.0)], 12.4, z=GZ(5), order=5, group=G_ROADS)
    S.add_ribbon("south_axis_accent", "plaza_accent", [(-33.6, -354.0), (-35.4, -300.0), (-37.0, -210.0)], 2.1, z=GZ(6), order=6, group=G_ROADS)
    _gp(S, "oval_plaza_central", "plaza_stone_light", _ellipse(-37.0, -294.0, 24.0, 10.0, 36), 6, G_ROADS)
    _gp(S, "oval_plaza_center_lawn", "lawn_green", _ellipse(-37.0, -294.0, 8.5, 3.3, 26), 6, G_ROADS)
    # Shu Ren Guang Chang — library forecourt plaza (schematic ellipse; not an emblem copy)
    _gp(S, "shuren_plaza", "plaza_stone", _ellipse(-22.0, -172.0, 27.5, 22.5, 48), 5, G_ROADS)
    _gp(S, "shuren_plaza_inner", "plaza_stone_light", _ellipse(-22.0, -172.0, 23.5, 18.8, 48), 6, G_ROADS)
    # canteen forecourt
    _gp(S, "canteen_forecourt", "plaza_stone_light", _ellipse(-199.0, -82.0, 42.0, 15.0, 36), 5, G_ROADS)
    # library south terrace apron (in addition to library steps)
    _gp(S, "library_front_court", "plaza_stone_light", _rect(-86, 82, -150.5, -139.0), 5, G_ROADS)
    # North campus south gate forecourt + arrival court + arena / track sports plaza
    _gp(S, "north_gate_forecourt", "plaza_stone_light", _rect(171.0, 193.0, -22.0, -2.0), 5, G_ROADS)
    S.add_ribbon("north_arrival_walk", "paving_walk", [(179.6, -10.0), (180.4, 20.0), (183.0, 60.0), (188.0, 92.0), (193.0, 118.0)], 5.5, z=GZ(5), order=5, group=G_ROADS)
    _gp(S, "arena_plaza", "plaza_stone", [(168, 108), (242, 108), (242, 133.5), (232, 138), (174, 138), (163, 131)], 5, G_ROADS)
    _gp(S, "arena_plaza_accent", "plaza_accent", _rect(183.0, 223.0, 126.0, 138.0), 6, G_ROADS)
    _gp(S, "track_south_plaza", "plaza_stone_light", [(259, 112), (354, 112), (357, 128), (300, 128), (262, 127)], 5, G_ROADS)
    _gp(S, "north_plaza_link", "paving_walk", _ellipse(206.0, 118.5, 31.0, 5.0, 26), 6, G_ROADS)
    # ---------------- sports (OSM-derived outdoor courts) ----------------
    spec = site.get("sports", [])
    for k, sp_ in enumerate(spec):
        sid = sp_.get("id", "SP-%d" % k)
        try:
            if "524383311" in str(sid):
                continue  # built explicitly as stadium below
            ol = sp_.get("outline_local_m")
            if not ol or len(ol) < 3:
                continue
            poly = prep_poly([(float(p[0]), float(p[1])) for p in ol])
            camp = sp_.get("campus", "south")
            sport = sp_.get("sport_effective", "")
            try:
                ap = offset_poly(poly, -1.25)
                if poly_valid(ap):
                    _gp(S, sid + "_apron", "sports_apron", ap, 6, G_SPORTS)
            except Exception:
                pass
            # colour assignment: west block of three blue/green stripes, eastern pair rose/green; north courts muted blue / green
            if camp == "south":
                if k < 3:
                    m = ("sports_court_blue", "sports_court_green", "sports_court_blue")[k]
                else:
                    m = ("sports_court_red", "sports_court_green")[(k - 3) % 2]
            else:
                m = ("sports_court_blue", "sports_court_green", "sports_court_blue", "sports_court_green", "sports_court_blue",
                     "sports_court_blue", "sports_court_green", "sports_court_red", "sports_court_green", "sports_court_red")[k % 10]
            if sport == "volleyball":
                m = "sports_court_red"
            _gp(S, sid + "_surface", m, poly, 8, G_SPORTS)
            # court boundary line & centre circle for rectangular ball courts
            try:
                inset = offset_poly(poly, 0.55)
                if poly_valid(inset) and sport in ("basketball", "volleyball", "tennis"):
                    n = len(inset)
                    for i in range(n):
                        a, b = inset[i], inset[(i + 1) % n]
                        x0, y0, x1, y1 = a[0], a[1], b[0], b[1]
                        if abs(x0 - x1) < 1e-6 or abs(y0 - y1) < 1e-6:
                            _gp(S, sid + "_boundary", "sports_line", _rect(min(x0, x1) - 0.045, max(x0, x1) + 0.045, min(y0, y1) - 0.045, max(y0, y1) + 0.045), 10, G_SPORTS)
                    cen = sp_.get("centroid_local_m") or poly_centroid(poly)
                    rr = 1.8 if sport == "basketball" else 1.5
                    o = _ellipse(cen[0], cen[1], rr + 0.05, rr + 0.05, 24); i2 = _ellipse(cen[0], cen[1], rr - 0.05, rr - 0.05, 24)
                    _ring_flat(S, sid + "_centrecircle", "sports_line", o, i2, 10, G_SPORTS)
            except Exception:
                pass
        except Exception as ex:
            if log is not None:
                log.append("sports skip %s: %s" % (sid, ex))
    try:
        _build_track(S, 306.55, 216.95)
    except Exception as ex:
        if log is not None:
            log.append("track build error: %s" % ex)
        raise


def build_entrances_and_furniture(S, site, log=None):
    """Entrance gates, flagpole, landscape stone, lamps, benches, bins, signs; green parterres."""
    # ---------------- south main gate at EN-01 ----------------
    gx, gy = -33.6, -377.1
    o = S.obj("南校区南门（主入口·示意门区）", G_ENTR, "entrance", {"id": "EN-01", "name": "南校区南门", "status": "OSM路径/官方南大门位置", "note": "门柱、岗亭附近门区设施为示意，非测绘"})
    for sg, dims in ((-1, 1.0), (1, 1.0)):
        px = gx + sg * 7.4
        box_obj(o, "gate_stone", px, gy, 0.0, 1.25, 1.25, 3.55, yaw=0.0, top=True)
        box_obj(o, "stone_trim_light", px, gy, 3.55, 1.52, 1.52, 0.24, yaw=0.0, top=True)
        box_obj(o, "stone_trim", px, gy, 3.79, 0.98, 0.98, 0.20, yaw=0.0, top=True)
        box_obj(o, "metal_light", px, gy, 3.99, 0.34, 0.34, 0.25, yaw=0.0, top=True)
        # small warm lantern in each pier
        box_obj(o, "lamp_glass", px, gy - 0.64, 2.25, 0.24, 0.05, 0.36, yaw=0.0, top=True)
    # gate wing name wall east of gate
    box_obj(o, "gate_stone", gx + 15.8, gy + 0.3, 0.0, 10.5, 0.62, 1.55, yaw=0.0, top=True)
    box_obj(o, "stone_trim_light", gx + 15.8, gy + 0.3, 1.55, 10.85, 0.82, 0.14, yaw=0.0, top=True)
    box_obj(o, "sign_brown", gx + 14.8, gy - 0.025, 0.58, 6.4, 0.04, 0.56, yaw=0.0, top=True)
    # folded-back sliding gates (metal bar grilles parked open)
    for sg in (-1, 1):
        x_start = gx + sg * 3.2
        for k in range(11):
            bx = x_start + sg * (k * 0.34)
            box_obj(o, "fence_metal", bx, gy + 0.12, 0.12, 0.055, 0.075, 1.62, yaw=0.0, top=True)
        for zz in (0.22, 0.92, 1.66):
            box_obj(o, "metal_dark", x_start + sg * 1.7, gy + 0.12, zz, 3.55, 0.085, 0.075, yaw=0.0, top=True)
    for k in range(5):
        bx = gx - 2.6 + k * 1.3
        add_cylinder(o, "metal_dark", bx, gy - 1.3, 0.0, 0.72, 0.085, 0.075, n=8, top=True)
        add_cylinder(o, "lamp_glass", bx, gy - 1.3, 0.72, 0.80, 0.07, 0.07, n=8, top=True)
    # ---------------- north gate at EN-04 ----------------
    gx, gy = 179.6, -11.5
    o2 = S.obj("北校区南门（示意门区）", G_ENTR, "entrance", {"id": "EN-04", "name": "北校区南门", "status": "D数据候选入口", "note": "门柱、标识为示意"})
    for sg in (-1, 1):
        px = gx + sg * 4.9
        box_obj(o2, "gate_stone", px, gy, 0.0, 0.92, 0.92, 2.9, top=True)
        box_obj(o2, "stone_trim_light", px, gy, 2.9, 1.16, 1.16, 0.18, top=True)
        box_obj(o2, "metal_light", px, gy, 3.08, 0.42, 0.42, 0.16, top=True)
    box_obj(o2, "gate_stone", gx + 10.6, gy + 0.15, 0.0, 6.8, 0.5, 1.35, top=True)
    box_obj(o2, "sign_blue", gx + 10.6, gy - 0.12, 0.48, 4.0, 0.04, 0.45, top=True)
    for sg in (-1, 1):
        x_start = gx + sg * 2.1
        for k in range(8):
            box_obj(o2, "fence_metal", x_start + sg * k * 0.33, gy + 0.12, 0.10, 0.05, 0.07, 1.42, top=True)
        for zz in (0.2, 0.8, 1.48):
            box_obj(o2, "metal_dark", x_start + sg * 1.15, gy + 0.12, zz, 2.45, 0.075, 0.07, top=True)
    # ---------------- flagpole + landscape stone (illustrative) ----------------
    flag_o = S.obj("南校门广场旗杆（示意）", G_ENTR, "landmark", {"illustrative": True, "note": "位置和形式仅作入口气氛示意"})
    fx, fy = -24.0, -344.0
    add_cylinder(flag_o, "stone_trim_light", fx, fy, 0.0, 0.32, 0.72, 0.58, n=14, top=True)
    add_cylinder(flag_o, "metal_light", fx, fy, 0.32, 9.4, 0.085, 0.055, n=10, top=False)
    add_ellipsoid(flag_o, "flag_gold", fx, fy, 9.48, 0.11, 0.11, 0.11, nlat=5, nlon=8)
    # flag as thin double-sided red cloth with gentle fold
    emit(flag_o, "flag_red", [(fx + 0.05, fy, 9.25), (fx + 2.05, fy, 9.12), (fx + 1.95, fy + 0.10, 8.15), (fx + 0.05, fy + 0.06, 8.22)])
    emit(flag_o, "flag_red", [(fx + 0.05, fy + 0.06, 8.22), (fx + 1.95, fy + 0.10, 8.15), (fx + 2.05, fy, 9.12), (fx + 0.05, fy, 9.25)])
    stone_o = S.obj("入口景石与基座（示意）", G_ENTR, "landmark", {"illustrative": True, "note": "景石为程序化示意，不是实测石头"})
    # moved off the processional sight line (west edge of the forecourt) and kept low-profile
    add_ellipsoid(stone_o, "rock_gray", -58.5, -349.2, 0.62, 1.45, 0.88, 0.66, nlat=6, nlon=10, phase=0.4)
    add_ellipsoid(stone_o, "rock_dark", -57.4, -349.8, 0.38, 0.78, 0.55, 0.42, nlat=5, nlon=8, phase=1.2)
    box_obj(stone_o, "stone_steps", -58.1, -349.4, 0.0, 3.8, 2.2, 0.22, yaw=12.0, top=True)
    # ---------------- street furniture / lamps / benches / bins ----------------
    furn = S.obj("校园路灯、座椅、垃圾箱、标识", G_LAND, "furniture", {"illustrative": True, "note": "沿轴线与广场程序化点缀，非设施实测"})
    def lamp(x, y, h=4.3, yaw=0.0, mat="lamp_post"):
        add_cylinder(furn, mat, x, y, 0.0, 0.22, 0.15, 0.13, n=8, top=True)
        add_cylinder(furn, mat, x, y, 0.22, h, 0.075, 0.055, n=8, top=False)
        a = math.radians(yaw)
        ax, ay = math.cos(a), math.sin(a)
        # short arm and slender luminaire head
        p0 = (x, y, h - 0.10); p1 = (x + ax * 0.85, y + ay * 0.85, h + 0.02)
        add_cylinder(furn, mat, p1[0], p1[1], h - 0.01, h + 0.10, 0.22, 0.19, n=8, top=True)
        emit(furn, mat, [(x - ay * 0.035, y + ax * 0.035, h - 0.06), (x + ay * 0.035, y - ax * 0.035, h - 0.06), (p1[0] + ay * 0.03, p1[1] - ax * 0.03, p1[2] - 0.01), (p1[0] - ay * 0.03, p1[1] + ax * 0.03, p1[2] - 0.01)])
        add_cylinder(furn, "lamp_glass", p1[0], p1[1], h + 0.02, h + 0.135, 0.15, 0.12, n=8, top=True)
    def bench(x, y, yaw=0.0, length=1.85):
        a = math.radians(yaw)
        ca, sa = math.cos(a), math.sin(a)
        box_obj(furn, "bench_wood", x, y, 0.42, length, 0.48, 0.075, yaw=yaw, top=True)
        # backrest
        bx = x - sa * 0.24; by = y + ca * 0.24
        box_obj(furn, "bench_wood", bx, by, 0.50, length, 0.065, 0.40, yaw=yaw, top=True)
        for sg in (-1, 1):
            lx = x + ca * sg * (length / 2 - 0.18) - sa * 0.02
            ly = y + sa * sg * (length / 2 - 0.18) + ca * 0.02
            box_obj(furn, "bench_metal", lx, ly, 0.0, 0.075, 0.46, 0.43, yaw=yaw, top=True)
    def bin_(x, y):
        add_cylinder(furn, "bin_body", x, y, 0.0, 0.82, 0.24, 0.27, n=10, top=True)
        add_cylinder(furn, "metal_dark", x, y, 0.82, 0.91, 0.29, 0.28, n=10, top=True)
    def sign(x, y, yaw=0.0, mat="sign_blue", w=0.92, h=0.42, z=2.25):
        add_cylinder(furn, "metal_dark", x, y, 0.0, z + 0.15, 0.045, 0.04, n=8, top=True)
        box_obj(furn, mat, x, y, z, w, 0.075, h, yaw=yaw, top=True)
        # pale text stripe suggestion (no real lettering geometry)
        box_obj(furn, "sign_text", x - 0.0, y, z + h * 0.42, w * 0.56, 0.085, 0.055, yaw=yaw, top=True)
    # lamps flanking the south axis promenade
    for k in range(9):
        yy = -350.0 + k * 21.5
        xx = -33.6 - (yy + 350.0) * 0.028
        lamp(xx - 7.2, yy, 4.25, yaw=0.0)
        lamp(xx + 7.2, yy, 4.25, yaw=180.0)
    # lamps around Shu Ren plaza & library forecourt
    for k in range(8):
        a = 2 * math.pi * k / 8.0 + 0.2
        px, py = -22.0 + 25.2 * math.cos(a), -172.0 + 20.4 * math.sin(a)
        lamp(px, py, 3.7, yaw=math.degrees(-a) + 180.0)
    # benches and bins around the plaza & axis
    for k in range(6):
        a = 2 * math.pi * k / 6.0 + 0.15
        bench(-22.0 + 20.0 * math.cos(a), -172.0 + 15.5 * math.sin(a), yaw=math.degrees(a) + 90.0)
    for k, a in enumerate((0.55, 2.1, 3.7, 5.25)):
        bin_(-22.0 + 21.6 * math.cos(a), -172.0 + 16.9 * math.sin(a))
    for k, yy in enumerate((-343.0, -300.0, -250.0, -205.0)):
        bench(-25.8 - (yy + 350) * 0.028, yy, yaw=90.0, length=1.6)
        bin_(-26.2 - (yy + 350) * 0.028, yy + 2.2)
    # north arena plaza lamps and benches
    for k in range(7):
        lamp(174.0 + k * 10.5, 113.0, 4.4, yaw=90.0, mat="metal_dark")
        if k % 2 == 1:
            bench(176.0 + k * 10.5, 110.6, yaw=0.0)
        if k % 3 == 0:
            bin_(182.2 + k * 10.5, 111.2)
    for k in range(4):
        lamp(167.5 + k * 3.0, -5.0 - 0.0 * k, 3.6, yaw=180.0)
    # directional signs
    sign(-25.5, -359.5, yaw=0.0, mat="sign_blue", w=1.25, h=0.45, z=2.35)
    sign(-46.0, -361.0, yaw=90.0, mat="sign_brown", w=1.05, h=0.38, z=2.1)
    sign(-27.0, -191.5, yaw=25.0, mat="sign_blue", w=0.95, h=0.40, z=2.25)
    sign(171.8, -5.0, yaw=0.0, mat="sign_blue", w=0.95, h=0.40, z=2.2)
    sign(172.8, 113.5, yaw=55.0, mat="sign_brown", w=1.05, h=0.40, z=2.25)
    # ---------------- green parterres, hedges & planters (3-D low boxes, schematic) ----------------
    land = S.obj("树人广场与主轴绿篱花园（示意）", G_LAND, "landscape", {"illustrative": True, "note": "低矮几何绿篱/花池为示意设计，不复制任何校徽或标识"})
    # parterre at the library forecourt: concentric rounded rectangles of clipped box hedge + corner lawns
    for rx, ry, m, hh, yaw in ((19.8, 15.0, "hedge_green", 0.44, 0.0), (13.0, 9.4, "hedge_light", 0.36, 0.0)):
        nseg = 28
        for k in range(nseg):
            a = 2 * math.pi * (k + 0.5) / nseg
            # square-ish super-ellipse ring with rounded corners
            ca, sa = math.cos(a), math.sin(a)
            px = -22.0 + rx * (abs(ca) ** 0.62) * (1 if ca >= 0 else -1)
            py = -172.0 + ry * (abs(sa) ** 0.62) * (1 if sa >= 0 else -1)
            tang = math.degrees(math.atan2(ry * (abs(sa) ** 0.62) * (1 if sa >= 0 else -1) * sa, rx * (abs(ca) ** 0.62) * (1 if ca >= 0 else -1) * ca)) + 90.0 if False else 0.0
            # approximate tangent from finite differences
            a2 = a + 0.02
            ca2, sa2 = math.cos(a2), math.sin(a2)
            px2 = -22.0 + rx * (abs(ca2) ** 0.62) * (1 if ca2 >= 0 else -1)
            py2 = -172.0 + ry * (abs(sa2) ** 0.62) * (1 if sa2 >= 0 else -1)
            yaw = math.degrees(math.atan2(py2 - py, px2 - px))
            seg_len = 2 * math.pi * math.sqrt((rx * rx + ry * ry) / 2.0) / nseg * 1.12
            box_obj(land, m, px, py, 0.03, seg_len, 0.72 if m == "hedge_green" else 0.62, hh, yaw=yaw, top=True, bottom=False)
    # central circular planter / low fountain-less bed, with a clipped spherical shrub ring
    add_cylinder(land, "stone_trim", -22.0, -172.0, 0.02, 0.34, 4.3, 4.3, n=24, top=True)
    add_cylinder(land, "hedge_green", -22.0, -172.0, 0.34, 0.68, 3.95, 3.95, n=24, top=True)
    add_ellipsoid(land, "leaf_mid", -22.0, -172.0, 0.44, 3.1, 3.1, 0.46, nlat=5, nlon=16)
    # four diagonally-set clipped hedges as an abstract formal-garden pattern (not a crest)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box_obj(land, "hedge_green", -22.0 + sx * 8.6, -172.0 + sy * 6.2, 0.04, 5.8, 0.72, 0.40, yaw=45.0 * sx * sy, top=True)
            box_obj(land, "lawn_green_alt", -22.0 + sx * 8.6, -172.0 + sy * 6.2, 0.03, 5.0, 3.2, 0.04, yaw=45.0 * sx * sy, top=True)
    # lawn beds between teaching wings on south axis
    for sx in (-1, 1):
        for k, yy in enumerate((-247.0, -277.0, -308.0)):
            xx = -37.0 + sx * 17.5
            box_obj(land, "hedge_green", xx + sx * 2.5, yy, 0.03, 0.85, 21.0, 0.42, top=True)
            box_obj(land, "hedge_light", xx - sx * 0.6, yy, 0.03, 0.55, 18.0, 0.30, top=True)
    # oval plaza planter rings
    add_cylinder(land, "stone_trim", -37.0, -294.0, 0.02, 0.25, 0.05, 0.05, n=10, top=True) if False else None
    # hedge blocks at gate forecourt cheeks
    for sg in (-1, 1):
        box_obj(land, "hedge_green", -33.6 + sg * 22.0, -361.0, 0.03, 9.0, 1.1, 0.55, top=True)
    # raised planters at arena steps cheeks (green accents)
    for sg in (-1, 1):
        px = 200.9 + sg * 16.8
        box_obj(land, "stone_trim", px, 123.4, 0.03, 2.2, 7.2, 0.55, top=True)
        box_obj(land, "hedge_green", px, 123.4, 0.55, 1.8, 6.8, 0.28, top=True)


def build_trees(S, site, exclude_polys=None):
    """Create 4 shared low-poly prototypes and 200–400 instanced trees from D's candidate points."""
    protos = _tree_prototypes(S)
    S.tree_variants = protos
    vp = site.get("vegetation_points", [])
    rnd = random.Random(20261224)
    # exclusion shapes for schematic plazas / axes / arenas added by this model
    excl_ell = [(-22.0, -172.0, 26.8, 21.8), (-37.0, -294.0, 23.5, 9.5), (-199.0, -82.0, 38.0, 12.5)]
    excl_rect = [(-66, -3, -379, -351), (-89, 84, -151, -138), (168, 240, 108, 134), (260, 356, 112, 127), (170, 194, -23, -1),
                 (-13, -29, -360, -200), (-48, -18, -360, -200)]
    insts = []
    cache = S.obj("乔木实例合并缓存（供CPU渲染器）", G_LAND, "tree_cache", {"note": "由4种共享低模原型实例化合并；GLB导出改用共享mesh实例节点，不重复导出此缓存"})
    name_map = {"broadcast_leaf_round": "T1_round_evergreen", "small_ornamental": "T4_ornamental_small", "conical_accent": "T3_conical_evergreen"}
    for k, p in enumerate(vp):
        try:
            x, y = float(p["local_m"][0]), float(p["local_m"][1])
            h = float(p.get("height_m") or rnd.uniform(5.5, 8.5))
            r = float(p.get("canopy_radius_m") or rnd.uniform(1.8, 3.2))
            tr = float(p.get("trunk_radius_m") or min(0.24, max(0.09, r * 0.065)))
            proto_in = p.get("prototype") or "broadcast_leaf_round"
            proto = name_map.get(proto_in, "T1_round_evergreen")
            # deterministic variation of prototypes among broadleaf groups for a mixed canopy
            if proto == "T1_round_evergreen" and k % 5 == 2:
                proto = "T2_spreading_deciduous"
            # exclusions
            bad = False
            for (ex, ey, erx, ery) in excl_ell:
                if ((x - ex) / erx) ** 2 + ((y - ey) / ery) ** 2 < 1.0:
                    bad = True; break
            if not bad:
                for (x0, x1, y0, y1) in excl_rect:
                    if x0 <= x <= x1 and y0 <= y <= y1:
                        bad = True; break
            if not bad:
                for bpol in (exclude_polys or []):
                    if point_to_poly_dist(x, y, bpol) < 2.2:
                        bad = True; break
            if bad:
                continue
            rot = rnd.uniform(0, 2 * math.pi)
            inst = {"prototype": proto, "proto": proto_in, "x": round(x, 3), "y": round(y, 3), "z": 0.0,
                    "height": round(h, 2), "height_m": round(h, 2), "canopy_radius": round(r, 2), "canopy_radius_m": round(r, 2),
                    "trunk_radius_m": round(tr, 3), "rotation": round(math.degrees(rot), 1), "rotation_rad": round(rot, 5),
                    "campus": p.get("campus"), "zone": p.get("zone"), "source_point_id": p.get("id", "V-%03d" % k)}
            insts.append(inst)
            pf = protos[proto]["faces"]
            for pts, mat in _inst_tree_faces(pf, x, y, h, r, rot):
                emit(cache, mat, pts)
        except Exception:
            continue
    S.tree_instances = insts
    return insts


# =====================================================================================
# PART 6 — scene assembly
# =====================================================================================
def poly_area(poly):
    return abs(area_2d(poly))


def _load_json(path, default=None):
    try:
        import json
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def build_scene(data_dir=None, verbose=True):
    """Build the complete Hangzhou Gongchen Bridge campus Scene.
    Returns Scene with `.objects`, `.materials`, `.ground`, `.tree_instances`,
    `.tree_variants`, `.meta`, `.stats`.  Deterministic; no external textures/network."""
    import time
    from pathlib import Path
    t0 = time.time()
    if data_dir is None:
        data_dir = Path(__file__).resolve().parent.parent / "data"
    data_dir = Path(data_dir)
    bj = _load_json(data_dir / "buildings.json", {})
    blist = bj.get("buildings", bj if isinstance(bj, list) else [])
    nm = _load_json(data_dir / "name_mapping.json", {}) or {}
    nmap = nm.get("buildings", {})
    if isinstance(nmap, list):
        nmap = {e.get("id"): e for e in nmap if isinstance(e, dict)}
    site = _load_json(data_dir / "site" / "site_features.json", {}) or {}
    S = Scene()
    init_materials(S)
    log = []
    recs = []
    for b in blist:
        bid = b.get("id")
        m = dict(nmap.get(bid, {}) or {})
        rec = dict(b)
        # mapping is authoritative for interpretive attributes (name/height/levels/style/status)
        for k in ("name", "short_name", "category", "category_schema", "campus", "levels", "height_m", "style",
                  "name_status", "status", "evidence", "sources", "notes", "status_note", "summary"):
            if k in m and m[k] is not None:
                rec[k] = m[k]
        rec["_poly"] = prep_poly([(float(p[0]), float(p[1])) for p in b.get("footprint_local_m", [])])
        rec["_raw_map"] = m
        recs.append(rec)
    log.append("buildings loaded: %d ; mapping entries: %d" % (len(recs), len(nmap)))
    # ---------------- buildings ----------------
    dispatch_notes = {}
    for rec in recs:
        bid = rec["id"]
        style = (rec.get("style") or "").strip()
        lv = int(rec.get("levels") or 5)
        name = rec.get("name") or ("HZ-%s 未具名建筑" % bid.replace("HZ-", ""))
        node_name = "%s %s" % (bid, name)
        if not rec.get("summary"):
            cat = rec.get("category") or "校区建筑"
            rec["summary"] = "%s；%s；示意%d层/约%s米；风格=%s；%s" % (
                name, cat, int(rec.get("levels") or 0), rec.get("height_m"), rec.get("style") or "未指定",
                rec.get("status_note") or rec.get("notes") or "资料复原示意，非实测")
        meta = {k: rec.get(k) for k in ("id", "name", "short_name", "category", "category_schema", "campus", "levels", "height_m", "style",
                                        "name_status", "status", "status_note", "evidence", "sources", "notes", "summary", "way_id")}
        meta = {k: v for k, v in meta.items() if v is not None}
        meta["evidence_level"] = meta.get("status") or meta.get("evidence")
        meta["footprint_area_m2"] = round(poly_area(rec["_poly"]), 1)
        meta["note"] = "模型为公开资料/OSM/影像线索的示意重建；形状=OSM轮廓，高度/层数/立面细部为推定或示意"
        obj = S.obj(node_name, G_BLD, "building", meta)
        try:
            if style == "library_landmark":
                dispatch_notes[bid] = build_library(S, obj, rec, log)
            elif style == "auditorium":
                dispatch_notes[bid] = build_auditorium(S, obj, rec, log)
            elif style == "canteen":
                dispatch_notes[bid] = build_canteen(S, obj, rec, log)
            elif style == "office_modern":
                dispatch_notes[bid] = build_office_modern(S, obj, rec, log)
            elif style == "office_stone":
                dispatch_notes[bid] = build_office_stone(S, obj, rec, log)
            elif style == "lab":
                dispatch_notes[bid] = build_lab(S, obj, rec, log)
            elif style == "academic_modern":
                dispatch_notes[bid] = build_academic_modern(S, obj, rec, log)
            elif style == "grandstand":
                dispatch_notes[bid] = build_grandstand(S, obj, rec, log)
            elif style == "arena":
                dispatch_notes[bid] = build_arena(S, obj, rec, log)
            elif style == "dorm_tower":
                dispatch_notes[bid] = build_dorm_tower(S, obj, rec, log)
            elif style == "connector":
                dispatch_notes[bid] = build_connector_modern(S, obj, rec, log) if str(rec.get("way_id")) == "524383327" or lv >= 3 else build_traditional(S, obj, rec, log)
            elif style == "ancillary":
                dispatch_notes[bid] = build_traditional(S, obj, rec, log) if lv >= 2 else build_utility(S, obj, rec, log)
            elif style in ("academic_traditional", "teaching_traditional"):
                dispatch_notes[bid] = build_traditional(S, obj, rec, log)
            elif style == "dorm_service":
                dispatch_notes[bid] = build_dorm_service(S, obj, rec, log)
            else:
                dispatch_notes[bid] = build_traditional(S, obj, rec, log) if lv >= 3 else build_utility(S, obj, rec, log)
            meta["builder_style"] = style or "fallback"
            if isinstance(dispatch_notes.get(bid), dict) and dispatch_notes[bid].get("tower_footprint"):
                rec["_library_tower"] = [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in dispatch_notes[bid]["tower_footprint"]]
        except Exception as ex:
            import traceback
            log.append("BUILDER ERROR %s [%s]: %s" % (bid, style, ex))
            log.append(traceback.format_exc())
            # keep an always-present OSM footprint solid so the 48-building requirement holds
            poly = rec["_poly"]
            H = float(rec.get("height_m") or 18.0)
            extrude_poly(obj, poly, 0.0, H, "wall_grey_fallback" if "wall_grey_fallback" in S.materials else "wall_lightgrey", top=True)
            meta["builder_error"] = str(ex)
    # ---------------- site ----------------
    try:
        build_site(S, recs, site, log)
    except Exception as ex:
        import traceback
        log.append("SITE ERROR: %s" % ex); log.append(traceback.format_exc())
    try:
        build_entrances_and_furniture(S, site, log)
    except Exception as ex:
        import traceback
        log.append("FURNITURE ERROR: %s" % ex); log.append(traceback.format_exc())
    try:
        insts = build_trees(S, site, exclude_polys=None)
    except Exception as ex:
        import traceback
        log.append("TREE ERROR: %s" % ex); log.append(traceback.format_exc())
        insts = []
    # ---------------- stats ----------------
    bld_objs = [o for o in S.objects.values() if o.kind == "building"]
    def tris(o):
        return sum(max(0, len(f.verts) - 2) for f in o.faces)
    b_faces = sum(len(o.faces) for o in bld_objs)
    b_tris = sum(tris(o) for o in bld_objs)
    site_tris = sum(tris(o) for o in S.objects.values() if o.kind not in ("building", "tree_cache"))
    proto_tris = {k: sum(len(f.verts) - 2 for f in v["faces"]) for k, v in S.tree_variants.items()}
    tree_tris = sum(proto_tris.get(t["prototype"], 0) for t in insts)
    S.build_log = log
    S.recs = recs
    S.stats = {"buildings": len(bld_objs), "building_faces": b_faces, "building_triangles": b_tris, "site_object_triangles": site_tris,
               "tree_instances": len(insts), "tree_prototypes": list(S.tree_variants.keys()), "tree_prototype_triangles": proto_tris,
               "tree_triangles_total": tree_tris, "total_triangles_estimate": b_tris + site_tris + tree_tris,
               "materials": len(S.materials), "objects": len(S.objects), "ground_overlays": len(S.ground), "build_seconds": round(time.time() - t0, 2)}
    if verbose:
        try:
            print("[hz_build] stats:", S.stats, flush=True)
            for line in log:
                if "ERROR" in line or "Traceback" in line or "builder_error" in line:
                    print("[hz_build][log]", line.rstrip(), flush=True)
        except Exception:
            pass
    return S
