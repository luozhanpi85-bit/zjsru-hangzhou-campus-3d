# -*- coding: utf-8 -*-
"""Agent G 独立质检 · GLB/glTF 2.0 结构审查（纯 numpy 解析，不依赖建模方代码）
用法: python qa/check_glb.py [glb_path] [--out qa/out_glb.json]
只读被测文件，只写 qa/。
"""
import sys, os, json, struct, math, datetime, collections, re
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa")
GLB = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else os.path.join(ROOT, "model", "hz_campus.glb")
OUT = os.path.join(QA, "out_glb.json")
if "--out" in sys.argv: OUT = sys.argv[sys.argv.index("--out") + 1]

COMP = {5120: ("i1", 1), 5121: ("u1", 1), 5122: ("i2", 2), 5123: ("u2", 2), 5125: ("u4", 4), 5126: ("f4", 4)}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
KNOWN_EXT = {"KHR_materials_unlit", "KHR_materials_emissive_strength", "KHR_materials_transmission", "KHR_materials_volume", "KHR_materials_ior",
             "KHR_materials_specular", "KHR_materials_clearcoat", "KHR_materials_sheen", "KHR_materials_iridescence", "KHR_materials_anisotropy",
             "KHR_materials_dispersion", "KHR_texture_transform", "KHR_texture_basisu", "EXT_texture_webp", "EXT_texture_avif", "KHR_draco_mesh_compression",
             "EXT_mesh_gpu_instancing", "KHR_lights_punctual", "KHR_materials_variants", "KHR_mesh_quantization", "EXT_meshopt_compression"}

findings = []
def add(level, area, msg, evidence=None):
    findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})

res = {"file": GLB, "generated_at": datetime.datetime.now().isoformat(timespec="seconds")}
if not os.path.exists(GLB):
    print("GLB not found:", GLB); res["exists"] = False
    json.dump({"result": res, "findings": [{"level": "阻断", "area": "GLB", "message": "GLB 缺失"}]}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2); sys.exit(1)
res["exists"] = True; res["bytes"] = os.path.getsize(GLB)
data = open(GLB, "rb").read()
magic, version, length = struct.unpack_from("<4sII", data, 0)
res["header"] = {"magic": magic.decode("latin1"), "version": version, "declared_length": length, "actual_length": len(data)}
if magic != b"glTF" or version != 2: add("阻断", "GLB头", f"magic/version 非法: {magic} v{version}")
if length != len(data): add("重要", "GLB头", f"头部声明长度 {length} != 文件实际 {len(data)}")
chunks = []; off = 12
while off + 8 <= len(data):
    clen, ctype = struct.unpack_from("<II", data, off); off += 8
    chunks.append((ctype, off, clen)); off += clen
res["chunks"] = [{"type": hex(t), "len": l} for t, _, l in chunks]
if chunks and chunks[0][0] == 0x4E4F534A:
    J = json.loads(data[chunks[0][1]:chunks[0][1] + chunks[0][2]].decode("utf-8"))
else:
    add("阻断", "GLB块", "缺少 JSON chunk"); raise SystemExit
BIN = b""
if len(chunks) > 1 and chunks[1][0] == 0x004E4942: BIN = data[chunks[1][1]:chunks[1][1] + chunks[1][2]]
res["json_bytes"] = chunks[0][2]; res["bin_bytes"] = len(BIN)
res["asset"] = J.get("asset", {})
if J.get("asset", {}).get("version") != "2.0": add("阻断", "asset", f"asset.version != 2.0: {J.get('asset')}")
res["extensionsUsed"] = J.get("extensionsUsed", []); res["extensionsRequired"] = J.get("extensionsRequired", [])
unk = [e for e in J.get("extensionsRequired", []) if e not in KNOWN_EXT]
if unk: add("阻断", "扩展", f"extensionsRequired 含未知扩展(可能导致无法加载): {unk}")
res["extras_top"] = J.get("extras")

accessors = J.get("accessors", []); views = J.get("bufferViews", []); buffers = J.get("buffers", [])
# --- buffers / views
buf_issues = []
for i, b in enumerate(buffers):
    if "uri" in b: buf_issues.append(("buffer_uri_external", i, b["uri"][:80]))
    if b.get("byteLength", 0) > len(BIN): buf_issues.append(("buffer_overrun", i, b["byteLength"]))
for i, v in enumerate(views):
    if v.get("buffer", 0) >= len(buffers): buf_issues.append(("view_buffer_missing", i, v.get("buffer")))
    if v.get("byteOffset", 0) + v["byteLength"] > len(BIN): buf_issues.append(("view_overrun", i, v["byteLength"]))
res["buffers"] = [{"byteLength": b.get("byteLength"), "uri": b.get("uri", None)} for b in buffers]
if buf_issues: add("阻断", "缓冲", f"buffer/bufferView 越界或外部 URI: {buf_issues[:8]}")

def acc_array(idx):
    acc = accessors[idx]; bv = views[acc["bufferView"]]; dt, sz = COMP[acc["componentType"]]; nc = NCOMP[acc["type"]]
    count = acc["count"]; elem = sz * nc
    v_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", elem)
    if stride == elem:
        a = np.frombuffer(BIN, dtype="<" + dt, count=count * nc, offset=v_off).reshape(count, nc)
    else:
        raw = np.frombuffer(BIN, dtype=np.uint8, count=count * stride, offset=v_off).reshape(count, stride)
        a = np.frombuffer(raw[:, :elem].tobytes(), dtype="<" + dt).reshape(count, nc)
    if "sparse" in acc:
        sp = acc["sparse"]; ib = views[sp["indices"]["bufferView"]]; vb = views[sp["values"]["bufferView"]]
        idt, _ = COMP[sp["indices"]["componentType"]]; ids = np.frombuffer(BIN, dtype="<" + idt, count=sp["count"], offset=ib.get("byteOffset", 0) + sp["indices"].get("byteOffset", 0))
        vals = np.frombuffer(BIN, dtype="<" + dt, count=sp["count"] * nc, offset=vb.get("byteOffset", 0) + sp["values"].get("byteOffset", 0)).reshape(sp["count"], nc)
        a = a.copy(); a[ids] = vals
    return a

# --- accessors global checks
acc_report = {"count": len(accessors)}
nonfinite = []; out_of_range = []; bounds_mismatch = []
float_checked = 0
for i, acc in enumerate(accessors):
    if acc.get("bufferView", -1) >= len(views): out_of_range.append(i); continue
    ctype = acc["componentType"]
    if ctype == 5126:
        try: a = acc_array(i)
        except Exception as ex: out_of_range.append((i, str(ex))); continue
        float_checked += 1
        bad = int((~np.isfinite(a)).sum())
        if bad: nonfinite.append((i, bad, acc.get("type")))
    if "min" in acc or "max" in acc:
        a = acc_array(i)
        if ctype == 5126:
            mn = np.array(acc.get("min", [np.nan]), dtype=np.float64); mx = np.array(acc.get("max", [np.nan]), dtype=np.float64)
            amn = a.min(axis=0).astype(np.float64); amx = a.max(axis=0).astype(np.float64)
            if not (np.allclose(mn, amn, rtol=1e-4, atol=1e-4) and np.allclose(mx, amx, rtol=1e-4, atol=1e-4)):
                bounds_mismatch.append((i, mn.tolist(), amn.tolist(), mx.tolist(), amx.tolist()))
res["accessor_float_checked"] = float_checked; res["accessor_nonfinite"] = len(nonfinite); res["accessor_nonfinite_detail"] = nonfinite[:10]
res["accessor_bounds_mismatch_count"] = len(bounds_mismatch); res["accessor_bounds_mismatch"] = [b for b in bounds_mismatch[:5]]
res["accessor_bad_index"] = len(out_of_range)
if nonfinite: add("阻断", "数值有限性", f"{len(nonfinite)} 个 float accessor 含 NaN/Inf", nonfinite[:10])
if out_of_range: add("阻断", "accessor", f"{len(out_of_range)} 个 accessor 引用非法", out_of_range[:5])
if bounds_mismatch: add("次要", "accessor", f"{len(bounds_mismatch)} 个 accessor 声明的 min/max 与实际解码不一致", bounds_mismatch[:3])

# --- scenes/nodes
nodes = J.get("nodes", []); meshes = J.get("meshes", []); materials = J.get("materials", []); textures = J.get("textures", []); images = J.get("images", [])
res["counts"] = {k: len(J.get(k, [])) for k in ("scenes", "nodes", "meshes", "materials", "textures", "images", "samplers", "animations", "skins", "cameras")}
res["counts"]["accessors"] = len(accessors); res["counts"]["bufferViews"] = len(views)
scenes = J.get("scenes", []); scene_idx = J.get("scene", 0)
if not scenes: add("阻断", "场景", "无 scenes")
roots = scenes[scene_idx].get("nodes", []) if scenes else []
parent = {}
for i, n in enumerate(nodes):
    for c in n.get("children", []): parent[c] = i
def local_mat(n):
    if "matrix" in n: return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    T = np.eye(4); R = np.eye(4); S = np.eye(4)
    if "translation" in n: T[:3, 3] = n["translation"]
    if "scale" in n: S[0, 0], S[1, 1], S[2, 2] = n["scale"]
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        R[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return T @ R @ S
world = {}
def get_world(i):
    if i in world: return world[i]
    L = local_mat(nodes[i]); world[i] = (get_world(parent[i]) @ L) if i in parent else L
    return world[i]
for i in range(len(nodes)): get_world(i)
bad_xform = [i for i, m in world.items() if not np.isfinite(m).all()]
if bad_xform: add("阻断", "节点变换", f"{len(bad_xform)} 个节点世界矩阵含非有限值", bad_xform[:8])

def prim_stats(p, mi):
    """returns dict(pos_count, tri_count, issues)"""
    out = {"tri": 0, "verts": 0, "issues": []}
    mode = p.get("mode", 4)
    if "indices" in p:
        idx = acc_array(p["indices"]).reshape(-1); n = len(idx)
        pos_count = accessors[p["attributes"]["POSITION"]]["count"]
        if idx.size and int(idx.max()) >= pos_count: out["issues"].append(("index_out_of_range", mi, p["indices"], int(idx.max()), pos_count))
    else:
        n = accessors[p["attributes"]["POSITION"]]["count"]
    out["verts"] = accessors[p["attributes"]["POSITION"]]["count"]
    out["tri"] = n // 3 if mode == 4 else max(0, n - 2) if mode in (5, 6) else 0
    if mode != 4: out["issues"].append(("non_triangle_mode", mi, mode))
    if "material" not in p: out["issues"].append(("no_material", mi))
    elif p["material"] >= len(materials): out["issues"].append(("bad_material_index", mi, p["material"]))
    for att, ai in p.get("attributes", {}).items():
        if ai >= len(accessors): out["issues"].append(("bad_attr_index", mi, att, ai))
    return out

prim_issues = []; mesh_tri = []; mesh_vert = []; mesh_attrs_union = collections.Counter()
for mi, m in enumerate(meshes):
    tt = 0; vv = 0
    for p in m.get("primitives", []):
        s = prim_stats(p, mi); tt += s["tri"]; vv += s["verts"]; prim_issues += s["issues"]
        for a in p.get("attributes", {}): mesh_attrs_union[a] += 1
        if p.get("mode", 4) == 4:
            pos = acc_array(p["attributes"]["POSITION"])
            if "indices" not in p and len(pos) % 3 != 0: prim_issues.append(("non_multiple_of_3", mi))
    mesh_tri.append(tt); mesh_vert.append(vv)
res["unique_meshes"] = {"count": len(meshes), "triangles_unique": int(sum(mesh_tri)), "vertices_unique": int(sum(mesh_vert)),
                        "min_tri": int(min(mesh_tri) if mesh_tri else 0), "max_tri": int(max(mesh_tri) if mesh_tri else 0), "attr_usage": dict(mesh_attrs_union)}
if prim_issues: add("重要", "网格", f"图元问题 {len(prim_issues)} 条", prim_issues[:10])

# materials / textures / images
mat_names = [m.get("name", "") for m in materials]
res["materials"] = {"count": len(materials), "unnamed": sum(1 for x in mat_names if not x), "duplicate_names": [k for k, v in collections.Counter(mat_names).items() if v > 1 and k],
                    "pbr_count": sum(1 for m in materials if "pbrMetallicRoughness" in m), "with_texture": sum(1 for m in materials if "baseColorTexture" in m.get("pbrMetallicRoughness", {})),
                    "alpha_modes": dict(collections.Counter(m.get("alphaMode", "OPAQUE") for m in materials)),
                    "double_sided": sum(1 for m in materials if m.get("doubleSided")),
                    "examples": mat_names[:10]}
img_ext = []; img_embedded = 0; img_datauri = 0; img_ok = 0
for i, im in enumerate(images):
    if "bufferView" in im: img_embedded += 1
    elif "uri" in im:
        if im["uri"].startswith("data:"): img_datauri += 1
        else: img_ext.append((i, im["uri"][:120]))
    else: img_ext.append((i, "no bufferView/uri"))
for t in textures:
    if t.get("source", -1) >= len(images) and "source" in t: img_ext.append(("texture_bad_source", t.get("source")))
res["images"] = {"count": len(images), "embedded_bufferView": img_embedded, "data_uri": img_datauri, "external_or_invalid": img_ext}
res["textures"] = len(textures); res["materials_list_names"] = mat_names
if img_ext: add("阻断", "贴图资源", f"存在外部/无效贴图引用 {len(img_ext)}: {img_ext[:5]}")
if "images" in J and any("uri" in im for im in images): res["image_uris"] = [im["uri"][:60] for im in images if "uri" in im]

# instancing via EXT_mesh_gpu_instancing
gpu_inst = []
for i, n in enumerate(nodes):
    ex = n.get("extensions", {})
    if "EXT_mesh_gpu_instancing" in ex:
        at = ex["EXT_mesh_gpu_instancing"].get("attributes", {})
        cnt = accessors[at["TRANSLATION"]]["count"] if "TRANSLATION" in at else None
        gpu_inst.append({"node": i, "name": n.get("name"), "mesh": n.get("mesh"), "count": cnt})
res["gpu_instancing_nodes"] = len(gpu_inst); res["gpu_instancing_total"] = sum(g["count"] or 0 for g in gpu_inst); res["gpu_instancing_pairs"] = len({(g["mesh"], g["count"]) for g in gpu_inst})
res["gpu_instancing_examples"] = gpu_inst[:6]

# node names / duplicates / refs
node_names = [n.get("name", "") for n in nodes]
res["node_unnamed"] = sum(1 for x in node_names if not x)
dup_node_names = [k for k, v in collections.Counter(node_names).items() if v > 1 and k]
res["duplicate_node_names"] = dup_node_names[:20]; res["duplicate_node_names_n"] = len(dup_node_names)
# bad child/mesh refs
bad_refs = []
for i, n in enumerate(nodes):
    if "mesh" in n and n["mesh"] >= len(meshes): bad_refs.append(("mesh", i, n["mesh"]))
    for c in n.get("children", []):
        if c >= len(nodes): bad_refs.append(("child", i, c))
if bad_refs: add("阻断", "节点", f"节点引用非法: {bad_refs[:8]}")
# cycles
def has_cycle():
    state = [0] * len(nodes)
    def dfs(u):
        state[u] = 1
        for c in nodes[u].get("children", []):
            if state[c] == 1: return True
            if state[c] == 0 and dfs(c): return True
        state[u] = 2; return False
    return any(state[i] == 0 and dfs(i) for i in range(len(nodes)))
if has_cycle(): add("阻断", "节点", "节点层级存在环")

# root groups
res["scene_roots"] = [{"i": r, "name": nodes[r].get("name"), "children": len(nodes[r].get("children", [])), "mesh": nodes[r].get("mesh")} for r in roots]
grp_names = [nodes[r].get("name", "") for r in roots]
res["grp_root_count"] = sum(1 for g in grp_names if g.startswith("GRP_"))
def _depth(i):
    d = 0
    while i in parent: i = parent[i]; d += 1
    return d
grp_nodes = [{"i": i, "name": n.get("name"), "depth": _depth(i), "children": len(n.get("children", []))} for i, n in enumerate(nodes) if str(n.get("name", "")).startswith("GRP_")]
res["grp_nodes"] = grp_nodes; res["grp_nodes_count"] = len(grp_nodes)
if res["grp_root_count"] == len(roots) and res["grp_root_count"] > 0:
    res["group_layout"] = "flat: scene roots are GRP_*"
elif len(roots) == 1 and len([g for g in grp_nodes if g["depth"] == 1]) >= 2:
    res["group_layout"] = "wrapped: single scene root '%s' -> %d GRP_* children" % (grp_names[0], len([g for g in grp_nodes if g["depth"] == 1]))
else:
    res["group_layout"] = "other"
    add("重要", "分组", f"GRP_* 分组结构不符合预期: roots={grp_names}, grp_nodes={len(grp_nodes)}")

# bbox helper
def node_world_bbox_subtree(i):
    """conservative world bbox from accessor min/max corners of every mesh in subtree"""
    pts = []
    stack = [i]
    while stack:
        u = stack.pop(); n = nodes[u]
        if "mesh" in n and n["mesh"] < len(meshes):
            M = world[u]
            for p in meshes[n["mesh"]].get("primitives", []):
                a = accessors[p["attributes"]["POSITION"]]
                if "min" in a and "max" in a:
                    mn = a["min"]; mx = a["max"]
                    for cx in (mn[0], mx[0]):
                        for cy in (mn[1], mx[1]):
                            for cz in (mn[2], mx[2]):
                                v = M @ np.array([cx, cy, cz, 1.0]); pts.append(v[:3])
        stack.extend(n.get("children", []))
    if not pts: return None
    P = np.array(pts); return P.min(axis=0), P.max(axis=0)

# scene-wide bbox from all vertices is expensive; use accessor bounds transformed for roots with meshes
all_min = np.array([1e18] * 3); all_max = np.array([-1e18] * 3)
for r in roots:
    bb = node_world_bbox_subtree(r)
    if bb:
        all_min = np.minimum(all_min, bb[0]); all_max = np.maximum(all_max, bb[1])
res["world_bbox_accessor_based"] = {"min": all_min.round(3).tolist(), "max": all_max.round(3).tolist(), "size": (all_max - all_min).round(3).tolist()}

# building nodes
ID_RE = re.compile(r"^(HZ-[SN]-\d{2})")
bnodes = {}
for i, n in enumerate(nodes):
    nm = n.get("name", "")
    m = ID_RE.match(nm)
    ex = n.get("extras") or {}
    bid = ex.get("id") if isinstance(ex, dict) else None
    if m or (isinstance(bid, str) and bid.startswith("HZ-")):
        key = m.group(1) if m else bid
        bnodes.setdefault(key, []).append(i)
res["glb_building_ids"] = sorted(bnodes.keys()); res["glb_building_nodes"] = sum(len(v) for v in bnodes.values())
dup_glb = {k: v for k, v in bnodes.items() if len(v) > 1}
res["dup_building_nodes"] = dup_glb
# reference lists
ref_b = json.load(open(os.path.join(ROOT, "data/buildings.json"), encoding="utf-8"))["buildings"]
ref_ids = [x["id"] for x in ref_b]; ref_map = {x["id"]: x for x in ref_b}
try:
    nm_map = json.load(open(os.path.join(ROOT, "data/name_mapping.json"), encoding="utf-8"))["buildings"]
except Exception:
    nm_map = {}
missing_in_glb = sorted(set(ref_ids) - set(bnodes)); extra_in_glb = sorted(set(bnodes) - set(ref_ids))
res["glb_vs_inventory"] = {"inventory": len(ref_ids), "glb": len(bnodes), "matched": len(set(ref_ids) & set(bnodes)),
                           "missing_in_glb": missing_in_glb, "extra_in_glb": extra_in_glb,
                           "bidirectional_match_rate": round(100.0 * (len(set(ref_ids) & set(bnodes)) / max(1, len(set(ref_ids) | set(bnodes)))), 2)}
if missing_in_glb or extra_in_glb: add("阻断", "建筑双向匹配", f"GLB 与建筑清单不一致: 缺 {missing_in_glb[:10]} 多 {extra_in_glb[:10]}")
if dup_glb: add("阻断", "重复ID", f"GLB 中同一建筑ID对应多个节点: {dup_glb}")

# per-building details
bdetails = []; ex_missing = collections.Counter(); name_mismatch = []; cat_mis = []; campus_mis = []; ev_mis = []
axis_ext = []
for bid in sorted(bnodes):
    i = bnodes[bid][0]; n = nodes[i]; ex = n.get("extras") or {}
    for k in ("id", "name", "category", "campus", "evidence", "status"):
        if k not in ex or ex[k] in (None, ""): ex_missing[k] += 1
    bb = node_world_bbox_subtree(i)
    # triangle count in subtree & own mesh list
    tri = 0; nmesh = 0; stack = [i]; direct_mesh = "mesh" in n
    while stack:
        u = stack.pop(); nu = nodes[u]
        if "mesh" in nu: tri += mesh_tri[nu["mesh"]]; nmesh += 1
        stack.extend(nu.get("children", []))
    d = {"id": bid, "node_index": i, "node_name": n.get("name"), "node_children": len(n.get("children", [])), "subtree_meshes": nmesh, "subtree_triangles": tri,
         "direct_mesh": direct_mesh, "extras": ex}
    if nm_map.get(bid):
        e = nm_map[bid]
        if ex.get("name") and ex.get("name") != e.get("name"):
            # allow prefix style differences
            name_mismatch.append((bid, ex.get("name"), e.get("name")))
        if ex.get("category") and ex.get("category") != e.get("category"): cat_mis.append((bid, ex.get("category"), e.get("category")))
        if ex.get("campus") and ex.get("campus") != e.get("campus"): campus_mis.append((bid, ex.get("campus"), e.get("campus")))
        if ex.get("evidence") and ex.get("evidence") != e.get("evidence"): ev_mis.append((bid, ex.get("evidence"), e.get("evidence")))
    if bb is not None:
        mn, mx = bb; ext = mx - mn
        d["world_bbox_min"] = mn.round(3).tolist(); d["world_bbox_max"] = mx.round(3).tolist(); d["extent"] = ext.round(3).tolist()
        axis_ext.append(ext)
    bdetails.append(d)
res["building_node_summary"] = {"extras_missing_fields": dict(ex_missing), "name_mismatch_vs_mapping": len(name_mismatch), "name_mismatch_examples": name_mismatch[:6],
                                 "category_mismatch": len(cat_mis), "category_mismatch_examples": cat_mis[:6], "campus_mismatch": len(campus_mis), "evidence_mismatch": len(ev_mis), "evidence_mismatch_examples": ev_mis[:4]}
if ex_missing: add("重要", "extras", f"建筑节点 extras 缺字段计数: {dict(ex_missing)}")
if name_mismatch: add("重要", "extras", f"extras.name 与 name_mapping 不一致 {len(name_mismatch)} 栋", name_mismatch[:8])
if cat_mis: add("重要", "extras", f"extras.category 与 name_mapping 不一致 {len(cat_mis)} 栋", cat_mis[:8])
if campus_mis: add("阻断", "extras", f"extras.campus 与 name_mapping 不一致 {len(campus_mis)} 栋", campus_mis[:8])
if ev_mis: add("次要", "extras", f"extras.evidence 与 name_mapping 不完全一致 {len(ev_mis)} 栋", ev_mis[:8])

# axis determination & placement check vs local coordinates
if axis_ext:
    A = np.array(axis_ext)
    hs = np.array([nm_map.get(b["id"], {}).get("height_m") or ref_map[b["id"]].get("height_m") or np.nan for b in bdetails], dtype=float)
    ok_h = np.isfinite(hs) & (hs > 0)
    best_axis = None; best_corr = -9; corrs = {}
    for ax in range(3):
        if ok_h.sum() > 5 and A[ok_h, ax].std() > 0:
            c = float(np.corrcoef(A[ok_h, ax], hs[ok_h])[0, 1]); corrs["XYZ"[ax]] = round(c, 3)
            if c > best_corr: best_corr = c; best_axis = ax
    # determine horizontal mapping by testing residuals: glTF Y-up uses (x, -z) for (east, north)
    def _test_map(mode):
        errs = []
        for b in bdetails:
            if "world_bbox_min" not in b: continue
            mn = b["world_bbox_min"]; mx = b["world_bbox_max"]
            if mode == "YUP": cx, cy = (mn[0] + mx[0]) / 2, -(mn[2] + mx[2]) / 2
            else: cx, cy = (mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2
            ref = ref_map[b["id"]]["centroid_local_m"]; errs.append((b["id"], cx - ref[0], cy - ref[1]))
        E = np.array([[e[1], e[2]] for e in errs]); med = np.median(E, axis=0); resid = np.hypot(E[:, 0] - med[0], E[:, 1] - med[1])
        return errs, med, resid
    errs_y, med_y, res_y = _test_map("YUP"); errs_z, med_z, res_z = _test_map("ZUP")
    mode = "YUP" if res_y.max() <= res_z.max() else "ZUP"
    errs, med, resid = (errs_y, med_y, res_y) if mode == "YUP" else (errs_z, med_z, res_z)
    vax = 1 if mode == "YUP" else 2
    res["axis_check"] = {"extent_mean_xyz": A.mean(axis=0).round(2).tolist(), "corr_with_height_by_axis": corrs, "best_vertical_axis": "XYZ"[best_axis] if best_axis is not None else None,
                         "detected_convention": ("glTF +Y up: world=(east_x, up_y, -north_z)  [GLB 按 glTF 规范转轴]" if mode == "YUP" else "world=(east_x, north_y, up_z) [Z-up]"),
                         "residual_max_YUP_m": round(float(res_y.max()), 2), "residual_max_ZUP_m": round(float(res_z.max()), 2)}
    res["placement_xy"] = {"convention": mode, "median_offset_xy_m": med.round(3).tolist(), "residual_max_m": round(float(resid.max()), 2), "residual_mean_m": round(float(resid.mean()), 2), "residual_p95_m": round(float(np.percentile(resid, 95)), 2),
                           "worst": sorted([(errs[i][0], round(float(resid[i]), 2)) for i in range(len(errs))], key=lambda t: -t[1])[:8]}
    res["placement_xy"]["note"] = "bbox 中心 vs 多边形质心：L 形/凹凸轮廓天然有偏差，仅作粗参考；精确定位以下方 footprint_alignment（顶点到 OSM 轮廓距离）为准。"
    if mode == "YUP":
        res["axis_check"]["note"] = "schema §7 写 +Z up；glTF 2.0 规范为 +Y up。本 GLB 采用标准 glTF +Y up，须在 README/meta 声明并确认加载器无需错轴。"
    # ---- decoded vertex height check (真实顶点，不只看 bbox) ----
    hrows = []
    for b in bdetails:
        i = b["node_index"]; meta_h = nm_map.get(b["id"], {}).get("height_m")
        ys = []; hi = []; total = 0; stack = [i]; xs_all = []; zs_all = []
        while stack:
            u = stack.pop(); nu = nodes[u]
            if "mesh" in nu:
                for p in meshes[nu["mesh"]].get("primitives", []):
                    pos = acc_array(p["attributes"]["POSITION"]); yv = pos[:, vax].astype(np.float64); ys.append(yv); total += len(yv); xs_all.append(pos[:, 0].astype(np.float64)); zs_all.append(pos[:, 2].astype(np.float64))
                    if meta_h and float(yv.max()) > meta_h + 0.3:
                        hi.append({"material": materials[p["material"]]["name"] if "material" in p else None, "verts_above": int((yv > meta_h + 0.3).sum()), "ymax": round(float(yv.max()), 2)})
            stack.extend(nu.get("children", []))
        y = np.concatenate(ys); ymax = float(y.max()); p99 = float(np.percentile(y, 99)); p50 = float(np.percentile(y, 50)); ymin = float(y.min())
        ratio = round(ymax / meta_h, 2) if meta_h else None; r99 = round(p99 / meta_h, 2) if meta_h else None
        row = {"id": b["id"], "node_name": b["node_name"], "meta_height_m": meta_h, "glb_vertices": int(total), "glb_ymin": round(ymin, 3), "glb_ymax": round(ymax, 2), "glb_p99": round(p99, 2), "glb_p50": round(p50, 2),
               "ratio_ymax_to_meta": ratio, "ratio_p99_to_meta": r99, "verts_above_meta_plus_0.3": int((y > meta_h + 0.3).sum()) if meta_h else 0,
               "pct_above": round(100.0 * float((y > meta_h + 0.3).mean()), 2) if meta_h else 0.0, "high_prims": sorted(hi, key=lambda x: -x["ymax"])[:5]}
        hrows.append(row)
        try:
            if "footprint_alignment" not in locals(): footprint_alignment = []
            import shapely
            from shapely.geometry import Polygon as _Poly
            poly = _Poly(ref_map[b["id"]]["footprint_local_m"])
            pts = np.column_stack([np.concatenate(xs_all), -np.concatenate(zs_all)])
            ins = shapely.contains_xy(poly, pts[:, 0], pts[:, 1])
            outp = pts[~ins]
            if len(outp):
                dd = shapely.distance(shapely.points(outp[:, 0], outp[:, 1]), poly)
                footprint_alignment.append({"id": b["id"], "verts": int(len(pts)), "frac_outside": round(1.0 - float(ins.mean()), 3), "outside_dist_p50_m": round(float(np.percentile(dd, 50)), 2), "outside_dist_p95_m": round(float(np.percentile(dd, 95)), 2), "outside_dist_max_m": round(float(dd.max()), 2), "frac_beyond_1m": round(float((dd > 1.0).mean()), 3), "frac_beyond_3m": round(float((dd > 3.0).mean()), 3)})
            else:
                footprint_alignment.append({"id": b["id"], "verts": int(len(pts)), "frac_outside": 0.0, "outside_dist_p50_m": 0.0, "outside_dist_p95_m": 0.0, "outside_dist_max_m": 0.0, "frac_beyond_1m": 0.0, "frac_beyond_3m": 0.0})
        except Exception as ex:
            res.setdefault("footprint_alignment_error", str(ex))
    res["height_check"] = hrows
    if "footprint_alignment" in locals():
        res["footprint_alignment"] = footprint_alignment
        far = [f for f in footprint_alignment if f["outside_dist_p95_m"] > 2.5 or f["frac_beyond_3m"] > 0.03]
        res["footprint_alignment_summary"] = {"max_outside_p95_m": max(f["outside_dist_p95_m"] for f in footprint_alignment), "max_outside_dist_m": max(f["outside_dist_max_m"] for f in footprint_alignment),
                                               "mean_frac_outside": round(float(np.mean([f["frac_outside"] for f in footprint_alignment])), 3), "buildings_with_far_geometry": len(far)}
        if far: add("重要", "建筑定位/比例", f"{len(far)} 栋建筑有顶点超出 OSM 轮廓较远（p95>2.5m 或 >3m 顶点占比>3%），疑似错位/体量越界/飞刺", sorted(far, key=lambda f: -f["outside_dist_p95_m"])[:8])
    spikes = [r for r in hrows if r["ratio_ymax_to_meta"] and r["ratio_ymax_to_meta"] >= 1.5 and r["ratio_p99_to_meta"] <= 1.15 and r["pct_above"] < 2.0]
    over = [r for r in hrows if r["ratio_ymax_to_meta"] and r["ratio_ymax_to_meta"] >= 1.5 and r not in spikes]
    mid = [r for r in hrows if r["ratio_ymax_to_meta"] and 1.15 <= r["ratio_ymax_to_meta"] < 1.5]
    small = [r for r in hrows if r["ratio_ymax_to_meta"] and 1.05 < r["ratio_ymax_to_meta"] < 1.15]
    under = [r for r in hrows if r["ratio_ymax_to_meta"] and r["ratio_ymax_to_meta"] < 0.85]
    def _brief(r): return (r["id"], r["node_name"], "GLB_max=%.2f" % r["glb_ymax"], "meta=%.1f" % r["meta_height_m"], "ratio=%s" % r["ratio_ymax_to_meta"], "p99=%.2f" % r["glb_p99"], "above=%.2f%%" % r["pct_above"], r["high_prims"][:2])
    if spikes: add("阻断", "模型几何-飞刺", f"{len(spikes)} 栋存在远超声明高度且仅极少数顶点的孤立高耸几何（疑似飞刺/退化面）: " + ", ".join(f"{r['id']} max {r['glb_ymax']}m vs 声明 {r['meta_height_m']}m (p99 {r['glb_p99']}m, 超高顶点 {r['pct_above']}%)" for r in spikes), [_brief(r) for r in spikes])
    if over: add("阻断", "高度一致性", f"{len(over)} 栋 GLB 实际高度（解码顶点）≥1.5× 声明高度: " + ", ".join(f"{r['id']} {r['glb_ymax']}m/{r['meta_height_m']}m={r['ratio_ymax_to_meta']}×" for r in over), [_brief(r) for r in over])
    if mid: add("重要", "高度一致性", f"{len(mid)} 栋 GLB 实际高度 1.15–1.5× 声明高度: " + ", ".join(f"{r['id']} {r['glb_ymax']}m/{r['meta_height_m']}m={r['ratio_ymax_to_meta']}×" for r in mid), [_brief(r) for r in mid])
    if small: add("次要", "高度一致性", f"{len(small)} 栋 GLB 实际高度 1.05–1.15× 声明高度（檐口/塔冠附加）: " + ", ".join(f"{r['id']} {r['glb_ymax']}m/{r['meta_height_m']}m={r['ratio_ymax_to_meta']}×" for r in small), [_brief(r) for r in small])
    if under: add("重要", "高度一致性", f"{len(under)} 栋 GLB 实际高度 <0.85× 声明高度", [_brief(r) for r in under])
    abn = [(r["id"], r["glb_ymin"]) for r in hrows if r["glb_ymin"] > 0.6 or r["glb_ymin"] < -0.3]
    res["ground_check"] = {"ymin_min": round(min(r["glb_ymin"] for r in hrows), 3), "ymin_max": round(max(r["glb_ymin"] for r in hrows), 3), "abnormal": abn}
    if abn: add("重要", "物理落地", f"{len(abn)} 栋建筑底部高程异常(>0.6m 悬空或<-0.3m 沉入): {abn[:8]}")

res["building_details_coverage"] = {"with_bbox": sum(1 for b in bdetails if "world_bbox_min" in b), "direct_mesh_nodes": sum(1 for b in bdetails if b["direct_mesh"]),
                                   "with_children": sum(1 for b in bdetails if b["node_children"] > 0), "tri_min": min(b["subtree_triangles"] for b in bdetails) if bdetails else None,
                                   "tri_median": sorted(b["subtree_triangles"] for b in bdetails)[len(bdetails)//2] if bdetails else None, "tri_max": max(b["subtree_triangles"] for b in bdetails) if bdetails else None,
                                   "tri_total": sum(b["subtree_triangles"] for b in bdetails)}

# scene instancing summary
mesh_refs = collections.Counter(n["mesh"] for n in nodes if isinstance(n.get("mesh"), int))
res["mesh_instance_summary"] = {"nodes_with_mesh": sum(mesh_refs.values()), "distinct_meshes_used": len(mesh_refs), "meshes_instanced_gt1": sum(1 for v in mesh_refs.values() if v > 1),
                                "top_instanced": [(meshes[k].get("name", f"mesh{k}"), v, mesh_tri[k]) for k, v in mesh_refs.most_common(8)],
                                "name_prefix_counts": dict(collections.Counter(x.split("_")[0] for x in node_names if x).most_common(15))}
total_scene_tri = sum(mesh_tri[n["mesh"]] for n in nodes if isinstance(n.get("mesh"), int)) + sum(mesh_tri[g["mesh"]] * (g["count"] or 1) for g in gpu_inst if isinstance(g.get("mesh"), int))
res["scene_instanced_triangles"] = int(total_scene_tri)
res["scene_instanced_vertices"] = int(sum(mesh_vert[n["mesh"]] for n in nodes if isinstance(n.get("mesh"), int)))
# names sanity: meshes unnamed count, material names etc.
res["mesh_unnamed"] = sum(1 for m in meshes if not m.get("name"))

res["building_details"] = bdetails
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("=== GLB AUDIT ===", GLB)
print("bytes", res["bytes"], "chunks", res["chunks"], "asset", res["asset"].get("version"), "generator", res["asset"].get("generator"))
print("counts", json.dumps(res["counts"], ensure_ascii=False))
print("extensionsUsed", res["extensionsUsed"], "required", res["extensionsRequired"])
print("nonfinite accessors", res["accessor_nonfinite"], "bounds mismatch", res["accessor_bounds_mismatch_count"], "float accessors checked", res["accessor_float_checked"])
print("materials", json.dumps(res["materials"], ensure_ascii=False)[:500])
print("images", res["images"], "textures", res["textures"])
print("roots", [(g["name"], g["children"]) for g in res["scene_roots"]])
print("unique meshes", res["unique_meshes"])
print("scene instanced triangles", res["scene_instanced_triangles"], "gpu instancing", res["gpu_instancing_nodes"], res["gpu_instancing_total"], res["gpu_instancing_examples"])
print("mesh instances", json.dumps(res["mesh_instance_summary"], ensure_ascii=False)[:500])
print("glb buildings", res["glb_building_nodes"], res["glb_vs_inventory"], "dup", res["dup_building_nodes"])
print("building summary", res["building_node_summary"])
print("coverage", res["building_details_coverage"])
if "axis_check" in res: print("axis", res["axis_check"])
if "placement_xy" in res: print("placement", res["placement_xy"])
if "ground_check" in res: print("ground_check", res["ground_check"])
if "height_check" in res: print("height outliers:", [(r["id"], r["glb_ymax"], r["meta_height_m"], r["ratio_ymax_to_meta"], r["glb_p99"], r["pct_above"]) for r in res["height_check"] if r["ratio_ymax_to_meta"] and r["ratio_ymax_to_meta"] > 1.05])
print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
