# -*- coding: utf-8 -*-
"""Export the Hangzhou Gongchen Bridge campus Scene to a standards-compliant glTF 2.0 binary.

Run:  python src/hz_export_glb.py
Outputs (under ../model): hz_campus.glb, hz_campus_meta.json, hz_build_stats.json
The Scene is rebuilt on every run from data/buildings.json + data/name_mapping.json +
data/site/site_features.json, so this script is a standalone reproducible exporter.

Coordinates: Scene world is ENU metres (+X east, +Y north, +Z up, ground z=0).
glTF is +Y up right-handed: (X_gltf, Y_gltf, Z_gltf) = (x_east, z_up, -y_north).
Hence in glTF: +X = east, +Y = up, +Z = south, -Z = north.
Only glTF core material / mesh / node features are used; no external textures or extensions.
"""
import sys
import os
import json
import math
import struct
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
MODEL = os.path.join(ROOT, "model")

import hz_build as B  # noqa: E402
from hz_scene import ear_clip  # noqa: E402


def to_gl(p):
    """ENU metres (x east, y north, z up) -> glTF metres (x, up, -north)."""
    return (p[0], p[2], -p[1])


def srgb_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(hx):
    hx = hx.lstrip("#")
    return [round(srgb_linear(int(hx[i:i + 2], 16)), 5) for i in (0, 2, 4)]


class Acc:
    """Per-material vertex/index accumulator, flat-shaded with shared indexed vertices."""
    __slots__ = ("pos", "nrm", "idx", "vmap")

    def __init__(self):
        self.pos = []
        self.nrm = []
        self.idx = []
        self.vmap = {}

    def tri(self, mat, pts_gl, n_gl):
        if len(pts_gl) < 3:
            return
        keyn = (round(n_gl[0], 2), round(n_gl[1], 2), round(n_gl[2], 2))
        ids = []
        for p in pts_gl:
            k = (round(p[0], 4), round(p[1], 4), round(p[2], 4)) + keyn
            i = self.vmap.get(k)
            if i is None:
                i = len(self.pos) // 3
                self.vmap[k] = i
                self.pos.extend((p[0], p[1], p[2]))
                self.nrm.extend(n_gl)
            ids.append(i)
        # drop degenerate triangles
        a, b, c = pts_gl[0], pts_gl[1], pts_gl[2]
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if cx * cx + cy * cy + cz * cz < 1e-16:
            return
        self.idx.extend(ids)


def newell_normal(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        ax, ay, az = pts[i]
        bx, by, bz = pts[(i + 1) % n]
        nx += (ay - by) * (az + bz)
        ny += (az - bz) * (ax + bx)
        nz += (ax - bx) * (ay + by)
    L = math.sqrt(nx * nx + ny * ny + nz * nz)
    if L < 1e-12:
        return None
    return (nx / L, ny / L, nz / L)


def add_poly(accs, mat, pts_enu):
    if len(pts_enu) < 3:
        return
    n_enu = newell_normal(pts_enu)
    if n_enu is None:
        return
    # rotation keeps orientation; normal transforms identically (x, z, -y)
    n_gl = (n_enu[0], n_enu[2], -n_enu[1])
    acc = accs.get(mat)
    if acc is None:
        acc = Acc()
        accs[mat] = acc
    pts = [to_gl(p) for p in pts_enu]
    for i in range(1, len(pts) - 1):
        acc.tri(mat, [pts[0], pts[i], pts[i + 1]], n_gl)


def add_face_accs(accs, fc):
    v = fc.verts
    if len(v) < 3:
        return
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in v]
    # very big polygons: use fan (our own faces are convex quads/triangles; original scene same)
    add_poly(accs, fc.mat, pts)


def add_ground_poly(accs, mat, pts3):
    if len(pts3) < 3:
        return
    acc = accs.get(mat)
    if acc is None:
        acc = Acc()
        accs[mat] = acc
    poly2 = [(p[0], p[1]) for p in pts3]
    z = pts3[0][2]
    try:
        tris = ear_clip(poly2)
    except Exception:
        tris = []
    n_gl = (0.0, 1.0, 0.0)
    for ia, ib, ic in tris:
        pts = [to_gl((poly2[ia][0], poly2[ia][1], z)), to_gl((poly2[ib][0], poly2[ib][1], z)), to_gl((poly2[ic][0], poly2[ic][1], z))]
        acc.tri(mat, pts, n_gl)


class GltfBuilder:
    def __init__(self, S):
        self.S = S
        self.bin = bytearray()
        self.accessors = []
        self.meshes = []
        self.nodes = []
        self.mat_index = {}
        self.materials = []
        self.stats = {"meshes": 0, "primitives": 0, "vertices": 0, "triangles": 0, "materials": 0, "nodes": 0,
                      "triangles_by_group": {}, "building_triangles": 0, "tree_instance_nodes": 0,
                      "warnings": [], "unknown_materials": []}

    def _pad(self):
        while len(self.bin) % 4:
            self.bin.append(0)

    def material_index(self, name):
        if name in self.mat_index:
            return self.mat_index[name]
        hx = self.S.materials.get(name)
        if hx is None:
            if name not in self.stats["unknown_materials"]:
                self.stats["unknown_materials"].append(name)
            hx = "#b0a89a"
        rgb = hex_lin(hx)
        d = self.S.material_defs.get(name, {}) if hasattr(self.S, "material_defs") else {}
        al = float(d.get("alpha", 1.0))
        mat = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": rgb + [al], "metallicFactor": float(d.get("metallic", 0.0)),
                                                     "roughnessFactor": float(d.get("roughness", 0.86))}, "doubleSided": True}
        em = d.get("emissive") if isinstance(d, dict) else None
        if em:
            try:
                if isinstance(em, str) and em.startswith("#"):
                    mat["emissiveFactor"] = hex_lin(em)
                elif isinstance(em, (list, tuple)) and len(em) >= 3:
                    mat["emissiveFactor"] = [float(em[0]), float(em[1]), float(em[2])]
            except Exception:
                pass
        if al < 0.999:
            mat["alphaMode"] = "BLEND"
        idx = len(self.materials)
        self.materials.append(mat)
        self.mat_index[name] = idx
        return idx

    def add_acc(self, acc):
        n = len(acc.pos) // 3
        if n == 0 or not acc.idx:
            return None
        self._pad()
        po = len(self.bin)
        pbytes = struct.pack("<%df" % len(acc.pos), *acc.pos)
        self.bin.extend(pbytes)
        self._pad()
        no = len(self.bin)
        self.bin.extend(struct.pack("<%df" % len(acc.nrm), *acc.nrm))
        self._pad()
        io = len(self.bin)
        self.bin.extend(struct.pack("<%dI" % len(acc.idx), *acc.idx))
        pos_acc = len(self.accessors)
        self.accessors.append({"bufferView": 0, "byteOffset": po, "componentType": 5126, "count": n, "type": "VEC3",
                               "min": [min(acc.pos[i::3]) for i in range(3)], "max": [max(acc.pos[i::3]) for i in range(3)]})
        self.accessors.append({"bufferView": 0, "byteOffset": no, "componentType": 5126, "count": n, "type": "VEC3"})
        self.accessors.append({"bufferView": 0, "byteOffset": io, "componentType": 5125, "count": len(acc.idx), "type": "SCALAR"})
        self.stats["vertices"] += n
        self.stats["triangles"] += len(acc.idx) // 3
        return len(self.accessors) - 3

    def add_mesh(self, name, accs, group=None, extras=None):
        prims = []
        tri = 0
        for mat, acc in accs.items():
            if not acc.idx:
                continue
            ia = self.add_acc(acc)
            if ia is None:
                continue
            prims.append({"attributes": {"POSITION": ia, "NORMAL": ia + 1}, "indices": ia + 2, "material": self.material_index(mat), "mode": 4})
            tri += len(acc.idx) // 3
        if not prims:
            return None
        mi = len(self.meshes)
        mesh = {"name": name, "primitives": prims}
        if extras:
            mesh["extras"] = extras
        self.meshes.append(mesh)
        self.stats["meshes"] += 1
        self.stats["primitives"] += len(prims)
        if group:
            self.stats["triangles_by_group"][group] = self.stats["triangles_by_group"].get(group, 0) + tri
        return mi

    def add_node(self, node):
        self.nodes.append(node)
        return len(self.nodes) - 1

    def finish(self, extra_json=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.stats["materials"] = len(self.materials)
        self.stats["nodes"] = len(self.nodes)
        j = {"asset": {"version": "2.0", "generator": "HZ Campus procedural builder (Agent E) / custom glTF2 exporter"},
             "scene": 0, "scenes": [{"name": "HZ_Campus_GongchenBridge", "nodes": [self.root_idx]}],
             "nodes": self.nodes, "meshes": self.meshes, "materials": self.materials,
             "accessors": self.accessors, "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(self.bin)}],
             "buffers": [{"byteLength": len(self.bin)}]}
        if extra_json:
            j.update(extra_json)
        jb = json.dumps(j, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        while len(jb) % 4:
            jb += b" "
        total = 12 + 8 + len(jb) + 8 + len(self.bin)
        with open(self.out_path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(jb), b"JSON"))
            f.write(jb)
            f.write(struct.pack("<I4s", len(self.bin), b"BIN\x00"))
            f.write(self.bin)
        self.stats["file_bytes"] = total
        return total


def build_views():
    V = [
        ("overview_hero", "01 校区总体鸟瞰（西南高机位）", (-360, -600, 360), (-5, -55, 8), 36),
        ("south_gate_axis", "02 南校门·中轴仪式序列", (-30, -470, 26), (-30, -165, 12), 50),
        ("library_front", "03 图信中心正立面（树人广场）", (-12, -248, 30), (-27, -112, 21), 43),
        ("teaching_axis", "04 教学主楼组·传统坡屋顶双轴", (-37, -412, 58), (-37, -262, 10), 46),
        ("north_arena", "05 北校区体育馆与田径场", (118, 28, 54), (214, 198, 12), 42),
        ("track_grandstand", "06 田径场与西侧悬挑看台", (400, 108, 44), (284, 208, 6), 46),
        ("north_towers", "07 致勤北楼双塔组团", (142, 250, 78), (247, 360, 36), 42),
        ("north_campus_overview", "08 北校区总体（体育馆/看台/田径场）", (35, -140, 205), (205, 175, 8), 44),
        ("west_living", "09 西区生活与食堂组团", (-360, -215, 56), (-200, -115, 10), 46),
    ]
    out = []
    for key, title, eye, target, fov in V:
        ge = [eye[0], eye[2], -eye[1]]
        gt = [target[0], target[2], -target[1]]
        out.append({"key": key, "title": title, "space": "gltf_y_up_m", "eye": [round(v, 2) for v in ge], "target": [round(v, 2) for v in gt], "fov": fov,
                    "eye_world_enu": list(eye), "target_world_enu": list(target),
                    "cam": {"eye": [round(v, 2) for v in ge], "target": [round(v, 2) for v in gt], "fov": fov}})
    return out


def export_all():
    os.makedirs(MODEL, exist_ok=True)
    t0 = time.time()
    S = B.build_scene()
    gb = GltfBuilder(S)
    G_TERRAIN, G_ROADS, G_WATER, G_SPORTS, G_BLD, G_ENTR, G_LAND = B.G_TERRAIN, B.G_ROADS, B.G_WATER, B.G_SPORTS, B.G_BLD, B.G_ENTR, B.G_LAND
    group_names = [G_TERRAIN, G_ROADS, G_WATER, G_SPORTS, G_BLD, G_ENTR, G_LAND]
    group_title = {G_TERRAIN: "地形与校区用地基底", G_ROADS: "城市道路、校内道路、广场与铺装", G_WATER: "水体（空：校内OSM无水体，未造湖）",
                   G_SPORTS: "室外球场与北校区标准田径场", G_BLD: "48栋建筑逐栋独立节点", G_ENTR: "校门、旗杆、景石及入口设施", G_LAND: "乔木实例、低层绿篱、景观与校园家具"}
    # -------- ground overlays grouped by group & material --------
    ground_by = {g: {} for g in group_names}
    for g in S.ground:
        grp = g.get("group") or G_ROADS
        if grp not in ground_by:
            ground_by[grp] = {}
        add_ground_poly(ground_by[grp], g["mat"], g["pts"])
    mesh_nodes = {g: [] for g in group_names}
    for g in group_names:
        if ground_by.get(g):
            gm = {m: a for m, a in ground_by[g].items() if a.idx}
            if gm:
                mi = gb.add_mesh("mesh_" + g, gm, group=g, extras={"source": "S.ground flat overlays", "group": g})
                if mi is not None:
                    ni = gb.add_node({"name": "GroundOverlays_" + g, "mesh": mi})
                    mesh_nodes[g].append(ni)
    # -------- S.objects except tree cache --------
    for o in S.objects.values():
        if o.kind == "tree_cache":
            continue
        grp = o.group if o.group in mesh_nodes else G_LAND
        accs = {}
        for fc in o.faces:
            add_face_accs(accs, fc)
        mi = gb.add_mesh(o.name, accs, group=grp)
        if mi is None:
            continue
        node = {"name": o.name, "mesh": mi}
        if o.meta:
            node["extras"] = o.meta
        ni = gb.add_node(node)
        mesh_nodes[grp].append(ni)
    # -------- tree prototypes + instances --------
    proto_mesh_idx = {}
    proto_tri_actual = {}
    for pname, pv in S.tree_variants.items():
        accs = {}
        for fc in pv["faces"]:
            add_face_accs(accs, fc)
        proto_tri_actual[pname] = sum(len(a.idx) // 3 for a in accs.values() if a.idx)
        mi = gb.add_mesh("TreeProto_" + pname, accs, group=None, extras={"prototype": pname, "title": pv.get("title"), "note": pv.get("species_note"), "local_units": "canopy_radius=1.0, height=1.0", "instanced_by": "GRP_06_Landscape tree nodes"})
        proto_mesh_idx[pname] = mi
    for i, t in enumerate(S.tree_instances):
        pname = t["prototype"]
        mi = proto_mesh_idx.get(pname)
        if mi is None:
            continue
        ang = math.radians(float(t.get("rotation", 0.0)))
        node = {"name": "Tree_%s_%03d" % (pname.split("_")[0], i + 1), "mesh": mi,
                "translation": [round(float(t["x"]), 3), 0.0, round(-float(t["y"]), 3)],
                "rotation": [0.0, round(math.sin(ang / 2.0), 6), 0.0, round(math.cos(ang / 2.0), 6)],
                "scale": [round(float(t["canopy_radius"]), 3), round(float(t["height"]), 3), round(float(t["canopy_radius"]), 3)],
                "extras": {"prototype": pname, "campus": t.get("campus"), "zone": t.get("zone"), "source_point_id": t.get("source_point_id"), "height_m": t.get("height_m"), "canopy_radius_m": t.get("canopy_radius_m")}}
        mesh_nodes[G_LAND].append(gb.add_node(node))
        gb.stats["tree_instance_nodes"] += 1
        proto_tri = proto_tri_actual.get(pname, 0)
        gb.stats["triangles"] += proto_tri
        gb.stats["triangles_by_group"][G_LAND] = gb.stats["triangles_by_group"].get(G_LAND, 0) + proto_tri
    gb.stats["building_triangles"] = gb.stats["triangles_by_group"].get(G_BLD, 0)
    gb.stats["tree_prototype_triangles_actual_gltf"] = proto_tri_actual
    gb.stats["tree_triangles_total_actual_gltf"] = sum(proto_tri_actual.get(t["prototype"], 0) for t in S.tree_instances)
    # prototype meshes are shared resources, not extra visible geometry: remove their one-off
    # definition triangle counts (they were added in add_acc) because instances were already counted above.
    gb.stats["triangles"] -= sum(proto_tri_actual.values())
    gb.stats["triangle_count_definition"] = "rendered triangles with instanced prototypes counted per instance (prototype mesh definitions themselves are not double-counted)"
    # -------- hierarchy --------
    group_desc = {G_TERRAIN: "terrain_urban + campus ground / inner sward", G_ROADS: "urban major streets, campus OSM roads & footways, schematic plazas/south axis aprons",
                  G_WATER: "empty — no mapped water body inside campus red line; no invented lake. Canal水系 outside boundary omitted.", G_SPORTS: "north 400m-class stadium track & football pitch (schematic dimensions from D), outdoor courts from OSM/D outlines",
                  G_BLD: "48 independent building meshes/nodes (HZ-N-01..15, HZ-S-01..33); each node/mesh name starts with stable id", G_ENTR: "S/N gate zones, south flagpole, landscape stone (illustrative)",
                  G_LAND: "4 shared tree prototype meshes instanced as individual nodes; hedge parterres, furniture, green beds"}
    root_children = []
    for g in group_names:
        gnode = {"name": g, "extras": {"title": group_title[g], "description": group_desc[g], "child_count": len(mesh_nodes[g])}}
        if mesh_nodes[g]:
            gnode["children"] = mesh_nodes[g]
        root_children.append(gb.add_node(gnode))
    gb.root_idx = gb.add_node({"name": "HZ_Campus_Root", "children": root_children,
                               "extras": {"project": "杭州拱宸桥校区三维资料复原示意模型", "coordinate_system_gltf": "+Y up; +X east; +Z south; -Z north; metres", "source_world_enu": "+X east, +Y north, +Z up, metres, ground z=0", "mapping_enu_to_gltf": "(X,Y,Z)_gltf = (x_east, z_up, -y_north)", "asset_kind": "资料复原示意/教学可视化，非测绘"}},)
    gltf_extra = {"extras": {"title": "HZ Campus — Gongchen Bridge, Hangzhou", "schema": "hz_campus_scene_v1", "gltf_up_axis": "+Y", "north_direction_in_gltf": "-Z", "east_direction_in_gltf": "+X", "world_units": "metres", "groups": group_names}}
    gb.out_path = os.path.join(MODEL, "hz_campus.glb")
    total = gb.finish(extra_json=gltf_extra)
    # -------- meta --------
    rec_out = []
    for rec in S.recs:
        d = {}
        for k, v in rec.items():
            if k.startswith("_") or k == "footprint_local_m":
                continue
            d[k] = v
        d["footprint_local_m"] = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in rec["_poly"]]
        d["footprint_vertex_count"] = len(rec["_poly"])
        d["node_name"] = "%s %s" % (rec["id"], rec.get("name") or "")
        rec_out.append(d)
    anchors = {"south_gate_EN01_enu_m": [-33.6, -377.1], "north_gate_EN04_enu_m": [179.6, -11.5], "track_center_enu_m": [306.55, 216.95],
               "track_outer_radius_m": 49.05, "track_inner_radius_m": 39.75, "track_straight_half_length_m": 40.3,
               "shuren_plaza_center_enu_m": [-22.0, -172.0], "south_library_centroid_enu_m": next(([r["centroid_local_m"][0], r["centroid_local_m"][1]] for r in S.recs if r["id"] == "HZ-S-20"), None),
               "west_living_centroid_enu_m": [-234.0, -98.0], "library_tower_approx_footprint_enu_m": next((r.get("_library_tower") for r in S.recs if r["id"] == "HZ-S-20" and r.get("_library_tower")), None),
               "south_flagpole_enu_m": [-24.0, -344.0], "landscape_stone_moved_west_enu_m": [-58.5, -349.2],
               "tree_prototype_instances_actual": len(S.tree_instances), "tree_prototype_candidates_D": 240}
    bounds = {}
    for nm, b in (S.meta.get("boundaries") or {}).items():
        bounds[nm] = b
    # include site boundaries explicitly from disk
    try:
        with open(os.path.join(ROOT, "data", "site", "site_features.json"), "r", encoding="utf-8") as f:
            sf = json.load(f)
        bounds = {"south_ring_local_m": sf["boundaries"]["south"]["ring_local_m"], "north_ring_local_m": sf["boundaries"]["north"]["ring_local_m"]}
    except Exception:
        bounds = {}
    views = build_views()
    stats_all = dict(S.stats)
    stats_all.update({"glb_bytes": total, "glb_mb": round(total / 1048576.0, 3), "gltf_triangles": gb.stats["triangles"], "gltf_vertices_unique": gb.stats["vertices"],
                      "gltf_meshes": gb.stats["meshes"], "gltf_primitives": gb.stats["primitives"], "gltf_nodes": gb.stats["nodes"], "gltf_materials": gb.stats["materials"],
                      "triangles_by_group": gb.stats["triangles_by_group"], "tree_instance_nodes": gb.stats["tree_instance_nodes"], "unknown_materials": gb.stats["unknown_materials"], "export_seconds": round(time.time() - t0, 2)})
    stats_all["total_triangles_estimate"] = gb.stats["triangles"]
    stats_all["tree_prototype_triangles_actual_gltf"] = proto_tri_actual
    stats_all["tree_triangles_total_actual_gltf"] = gb.stats["tree_triangles_total_actual_gltf"]
    stats_all["triangle_count_note"] = "gltf_triangles is the authoritative rendered triangle count (mesh instances counted per instance; GLB stores 4 shared prototype meshes referenced by 219 instance nodes; prototype definitions are not double-counted). It equals the sum of triangles_by_group. verts = unique GPU buffer vertices, shared prototypes stored once."
    scene_stats_out = dict(S.stats)
    scene_stats_out["total_triangles_estimate"] = gb.stats["triangles"]
    terrain_enu = S.meta.get("terrain_urban_enu_bbox")
    terrain_gl = None
    if terrain_enu:
        terrain_gl = {"x_min": terrain_enu[0], "x_max": terrain_enu[1], "z_gltf_min": -terrain_enu[3], "z_gltf_max": -terrain_enu[2],
                      "note": "urban terrain base rectangle in glTF XZ; computed to cover all road ribbons + 18 m margin"}
        stats_all["terrain_urban_enu_bbox"] = terrain_enu
        stats_all["terrain_urban_gltf_xz_bbox"] = terrain_gl
    meta = {"schema": "hz_campus_scene_v1", "title": "杭州拱宸桥校区三维资料复原示意模型", "campus": "浙江树人学院杭州拱宸桥校区（南/北校区）",
            "geometry_conventions": {"source_world": "ENU metres: +X east, +Y north, +Z up, ground z=0; OSM-derived local coordinates (origin data/buildings.json)", "gltf": "glTF 2.0 +Y up right-handed, metres", "enu_to_gltf": "(X,Y,Z)_gltf = (x_east, z_up, -y_north)", "gltf_x": "+X = east", "gltf_y": "+Y = up", "gltf_z": "+Z = south (so north = -Z)", "root_node": "HZ_Campus_Root", "root_index": gb.root_idx,
                                "layer_z_offsets": "flat S.ground overlays encoded at z=GZ(order)=0.014*order metres to give deterministic painter order; buildings sit on ground z=0 and are never moved/rotated from OSM footprint"},
            "terrain_urban_enu_bbox": terrain_enu, "terrain_urban_gltf_xz_bbox": terrain_gl,
            "building_count": 48, "buildings": rec_out, "views": views, "groups": [{"name": g, "title": group_title[g], "description": group_desc[g]} for g in group_names],
            "anchors": anchors, "campus_world_boundaries": bounds, "tree_instances": S.tree_instances, "tree_prototypes": {k: {"title": v.get("title"), "species_note": v.get("species_note"), "triangles": S.stats["tree_prototype_triangles"].get(k)} for k, v in S.tree_variants.items()},
            "stats": stats_all, "data_provenance": {"buildings": "data/buildings.json (B: OSM footprints clipped to campus ways, local metres)", "names_levels_heights": "data/name_mapping.json (Lead; evidence graded, many tentative)", "site": "data/site/site_features.json (D: boundaries/roads/sports/plazas/vegetation candidates/entrances)", "imagery notes": "research/imagery/observations.md + Lead/C imagery notes; forms are schematic, not measured",
                                                   "not_real_survey": True}, "limitations": ["建筑位置/轮廓来自OSM；高度、层数、名称、立面风格和细部为公开资料推定或示意，不是实测。", "未具名/待核实建筑的屋顶形式、立面配色与附加构件（阳台、空调位、屋顶设备、旗杆、绿篱、铺装纹样等）是程序化示意，不代表现状。", "校内道路名义宽度、广场/中轴/入口铺装与景观家具为示意；真实水体未在红线内发现，因此未造湖。", "GLB使用纯色PBR材质(roughness/metallic)+flat normals，无外部贴图。"]}
    meta_path = os.path.join(MODEL, "hz_campus_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    stats_path = os.path.join(MODEL, "hz_build_stats.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump({"generated_at_local": time.strftime("%Y-%m-%dT%H:%M:%S"), "glb": "model/hz_campus.glb", "meta": "model/hz_campus_meta.json", "scene_stats": scene_stats_out, "gltf_stats": gb.stats, "summary": {k: stats_all[k] for k in ("buildings", "gltf_triangles", "glb_bytes", "glb_mb", "gltf_meshes", "gltf_nodes", "gltf_materials", "tree_instances", "tree_prototype_triangles", "tree_prototype_triangles_actual_gltf", "tree_triangles_total", "tree_triangles_total_actual_gltf", "triangles_by_group", "total_triangles_estimate", "export_seconds", "triangle_count_note") if k in stats_all},
                       "build_log": S.build_log}, f, ensure_ascii=False, indent=1)
    S.meta = meta
    S.stats = stats_all
    print("[hz_export_glb] wrote", gb.out_path, "%.2f MB" % (total / 1048576.0), "tris", gb.stats["triangles"], "vertices", gb.stats["vertices"], "meshes", gb.stats["meshes"], "nodes", gb.stats["nodes"], "materials", gb.stats["materials"], "building_tris", gb.stats["building_triangles"], "seconds", round(time.time() - t0, 2))
    if gb.stats["unknown_materials"]:
        print("[hz_export_glb] UNKNOWN MATERIALS:", gb.stats["unknown_materials"])
    for line in S.build_log:
        if "ERROR" in line:
            print("[hz_export_glb][build-log]", line[:500])
    return S, gb, meta


if __name__ == "__main__":
    export_all()
