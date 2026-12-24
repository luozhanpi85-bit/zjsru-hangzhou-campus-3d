# -*- coding: utf-8 -*-
"""Lightweight scene / mesh container for the Hangzhou Gongchenqiao campus model.

World axes: +X east, +Y north, +Z up, unit = metre.  This module is
interface-compatible with the generic Scene/Object3D/Face pattern used by the
campus CPU renderer and GLB exporter (Scene.materials, Scene.objects,
Scene.ground, Scene.tree_instances, Scene.meta; Object3D faces carry
Face.verts / Face.mat / Face.outline).  No geometry or data from any other
campus is contained here.
"""
from __future__ import annotations
import math
from collections import OrderedDict


def hex_rgb(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def srgb_to_linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def vadd(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def vlen(a):
    return math.sqrt(vdot(a, a))


def vnorm(a):
    l = vlen(a)
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0)


def signed_area_2d(poly):
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i][0], poly[i][1]
        x2, y2 = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return s * 0.5


def area_2d(poly):
    return abs(signed_area_2d(poly))


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-30) + xi):
            inside = not inside
        j = i
    return inside


def dist_point_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def point_to_poly_dist(px, py, poly):
    """Positive inside, negative outside (approx nearest boundary)."""
    d = min(dist_point_segment(px, py, poly[i][0], poly[i][1],
                               poly[(i + 1) % len(poly)][0], poly[(i + 1) % len(poly)][1])
            for i in range(len(poly)))
    return d if point_in_poly(px, py, poly) else -d


def convex_hull(points):
    pts = sorted(set((round(p[0], 6), round(p[1], 6)) for p in points))
    if len(pts) <= 1:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _cross2(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _pt_in_tri(p, a, b, c, eps=1e-9):
    d1 = _cross2(a, b, p)
    d2 = _cross2(b, c, p)
    d3 = _cross2(c, a, p)
    return d1 >= -eps and d2 >= -eps and d3 >= -eps


def ear_clip(poly):
    """Triangulate a simple 2-D polygon; returns index triples into `poly`.

    Handles clockwise input (triangles are always CCW in the returned index
    space).  Robust to collinear/duplicate points left by polygon offsets.
    """
    n = len(poly)
    if n < 3:
        return []
    idx = list(range(n))
    if signed_area_2d(poly) < 0:
        idx.reverse()
    tris = []
    guard = 0
    while len(idx) > 3 and guard < n * n * 4 + 20:
        guard += 1
        m = len(idx)
        best = None
        # First pass: strict ear; second pass: tolerate nearly collinear ears.
        for eps in (1e-11, -1e-8):
            for ii in range(m):
                ia, ib, ic = idx[(ii - 1) % m], idx[ii], idx[(ii + 1) % m]
                a, b, c = poly[ia], poly[ib], poly[ic]
                cr = _cross2(a, b, c)
                if eps > 0:
                    if cr <= eps:
                        continue
                else:
                    if cr < eps:
                        continue
                ok = True
                for jj in idx:
                    if jj in (ia, ib, ic):
                        continue
                    p = poly[jj]
                    if _pt_in_tri(p, a, b, c, 1e-10 if eps > 0 else 1e-7):
                        ok = False
                        break
                if ok:
                    best = ii
                    break
            if best is not None:
                break
        if best is not None:
            ia, ib, ic = idx[(best - 1) % m], idx[best], idx[(best + 1) % m]
            tris.append((ia, ib, ic))
            idx.pop(best)
        else:
            # degenerate remainder: fan it
            break
    if len(idx) == 3:
        tris.append((idx[0], idx[1], idx[2]))
    elif len(idx) > 3:
        for k in range(1, len(idx) - 1):
            tris.append((idx[0], idx[k], idx[k + 1]))
    return tris


def is_convex(poly):
    s = signed_area_2d(poly)
    sign = 1 if s > 0 else -1
    n = len(poly)
    for i in range(n):
        a, b, c = poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        cr = ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) * sign
        if cr < -1e-7:
            return False
    return True


class Face:
    __slots__ = ("verts", "mat", "outline")

    def __init__(self, verts, mat, outline=False):
        self.verts = verts
        self.mat = mat
        self.outline = outline


class Object3D:
    def __init__(self, name, group, kind="building", meta=None):
        self.name = name
        self.group = group
        self.kind = kind
        self.meta = meta or {}
        self.faces = []


class Scene:
    def __init__(self):
        self.materials = OrderedDict()      # name -> hex colour (sRGB)
        self.material_defs = OrderedDict()  # name -> pbr params
        self.objects = OrderedDict()
        self.ground = []                    # flat overlay polygons for the CPU renderer / GLB layers
        self.tree_instances = []
        self.tree_variants = OrderedDict()
        self.meta = {}
        self.stats = {}

    # ---------------------------------------------------------------- materials
    def mat(self, name, color, metallic=0.0, roughness=0.86, alpha=1.0, emissive=None):
        if not color.startswith("#"):
            color = "#" + color
        self.materials[name] = color
        self.material_defs[name] = {"metallic": metallic, "roughness": roughness,
                                    "alpha": alpha, "emissive": emissive}

    # ---------------------------------------------------------------- objects
    def obj(self, name, group, kind="building", meta=None):
        if name not in self.objects:
            self.objects[name] = Object3D(name, group, kind, meta)
        elif meta:
            self.objects[name].meta.update(meta)
        return self.objects[name]

    def add_face(self, obj_name, mat, pts, group="misc", outline=True,
                 outward=None, up=False, double=False, kind="building", meta=None):
        o = self.obj(obj_name, group, kind, meta)
        pts = [tuple(float(v) for v in p) for p in pts]
        if len(pts) < 3:
            return
        n = vcross(vsub(pts[1], pts[0]), vsub(pts[2], pts[0]))
        if outward is not None:
            if vdot(n, outward) < 0:
                pts.reverse()
        elif up:
            if n[2] < 0:
                pts.reverse()
        o.faces.append(Face(pts, mat, outline))

    # ---------------------------------------------------------------- flat overlays
    def add_ground(self, name, mat, poly2d, z=0.0, order=0, outline=None, outline_width=0,
                   group="ground", outline_only=False):
        self.ground.append({"name": name, "mat": mat,
                            "pts": [(float(x), float(y), float(z)) for x, y in poly2d],
                            "order": order, "outline": outline, "outline_width": outline_width,
                            "group": group, "outline_only": outline_only})

    def add_ribbon(self, name, mat, path_xy, width, z=0.0, order=31, outline=None, outline_width=0,
                   group="roads", cap_ends=True):
        """Flat ribbon as quads + joint octagons (no cracks at bends)."""
        if len(path_xy) < 2:
            return
        hw = width / 2.0
        for i in range(len(path_xy) - 1):
            ax, ay = path_xy[i]
            bx, by = path_xy[i + 1]
            dx, dy = bx - ax, by - ay
            l = math.hypot(dx, dy)
            if l < 1e-6:
                continue
            nx, ny = -dy / l * hw, dx / l * hw
            quad = [(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]
            self.add_ground(name, mat, quad, z, order, outline, outline_width, group)
        for (x, y) in path_xy[1:-1]:
            poly = [(x + hw * math.cos(k * math.pi / 4), y + hw * math.sin(k * math.pi / 4)) for k in range(8)]
            self.add_ground(name, mat, poly, z, order, None, 0, group)
        if cap_ends:
            for (x, y) in (path_xy[0], path_xy[-1]):
                poly = [(x + hw * math.cos(k * math.pi / 4), y + hw * math.sin(k * math.pi / 4)) for k in range(8)]
                self.add_ground(name, mat, poly, z, order, None, 0, group)

    # ---------------------------------------------------------------- simple solids
    def add_box(self, obj_name, mat, cx, cy, z0, sx, sy, sz, yaw_deg=0.0, group="misc",
                outline=False, top=True, bottom=False, kind="building", meta=None, mats_by_face=None,
                top_mat=None):
        a = math.radians(yaw_deg)
        ca, sa = math.cos(a), math.sin(a)

        def P(lx, ly, lz):
            return (cx + ca * lx - sa * ly, cy + sa * lx + ca * ly, z0 + lz)

        hx, hy = sx / 2, sy / 2
        c = [P(-hx, -hy, 0), P(hx, -hy, 0), P(hx, hy, 0), P(-hx, hy, 0),
             P(-hx, -hy, sz), P(hx, -hy, sz), P(hx, hy, sz), P(-hx, hy, sz)]
        center = (cx, cy, z0 + sz / 2)
        mbf = mats_by_face or {}
        quads = [
            ([c[0], c[1], c[5], c[4]], mbf.get("south", mat)),
            ([c[1], c[2], c[6], c[5]], mbf.get("east", mat)),
            ([c[2], c[3], c[7], c[6]], mbf.get("north", mat)),
            ([c[3], c[0], c[4], c[7]], mbf.get("west", mat)),
        ]
        if top:
            quads.append(([c[4], c[5], c[6], c[7]], top_mat or mbf.get("top", mat)))
        if bottom:
            quads.append(([c[0], c[3], c[2], c[1]], mbf.get("bottom", mat)))
        for verts, m in quads:
            fc = (sum(p[0] for p in verts) / len(verts), sum(p[1] for p in verts) / len(verts),
                  sum(p[2] for p in verts) / len(verts))
            self.add_face(obj_name, m, verts, group=group, outline=outline,
                          outward=vsub(fc, center), kind=kind, meta=meta)


def oriented_frame(poly):
    """Longest-edge oriented bounding frame. poly is [(x,y)] in metres."""
    n = len(poly)
    best_i, best_l = 0, -1
    for i in range(n):
        ax, ay = poly[i][0], poly[i][1]
        bx, by = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        l = math.hypot(bx - ax, by - ay)
        if l > best_l:
            best_l, best_i = l, i
    ax, ay = poly[best_i][0], poly[best_i][1]
    bx, by = poly[(best_i + 1) % n][0], poly[(best_i + 1) % n][1]
    ux, uy = (bx - ax) / best_l, (by - ay) / best_l
    if ux < 0 or (abs(ux) < 0.25 and uy < 0):
        ux, uy = -ux, -uy
    vx, vy = -uy, ux
    aa = [p[0] * ux + p[1] * uy for p in poly]
    bb = [p[0] * vx + p[1] * vy for p in poly]
    amin, amax, bmin, bmax = min(aa), max(aa), min(bb), max(bb)
    ac, bc = (amin + amax) / 2, (bmin + bmax) / 2
    c = (ux * ac + vx * bc, uy * ac + vy * bc)
    rect_ratio = area_2d(poly) / max(1e-9, (amax - amin) * (bmax - bmin))
    return {"u": (ux, uy), "v": (vx, vy), "c": c,
            "amin": amin - ac, "amax": amax - ac, "bmin": bmin - bc, "bmax": bmax - bc,
            "la": amax - amin, "wb": bmax - bmin, "rect": rect_ratio,
            "L": lambda a, b, z=0.0: (c[0] + ux * a + vx * b, c[1] + uy * a + vy * b, z)}
