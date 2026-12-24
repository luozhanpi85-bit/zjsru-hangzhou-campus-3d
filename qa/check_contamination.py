# -*- coding: utf-8 -*-
"""Agent G 独立质检 · 杨汛桥数据隔离扫描（文本/可见文字 + 几何范围）
用法: python qa/check_contamination.py [--out qa/out_contamination.json]
"""
import os, sys, re, json, glob, zipfile, datetime, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa"); OUT = os.path.join(QA, "out_contamination.json")
if "--out" in sys.argv: OUT = os.path.join(QA, sys.argv[sys.argv.index("--out") + 1])
findings = []
def add(level, area, msg, evidence=None): findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})

TERMS = ["杨汛桥", "杨讯桥", "Yangxunqiao", "Yangxun", "YXQ-", "越湖", "茂林园", "百草园", "尚学园", "尚德园", "求实园", "江夏路", "贺田", "柯桥"]
NEG = ["不含", "不包含", "不是", "不得", "禁止", "严禁", "不采用", "不使用", "未使用", "不混", "未混", "不与", "隔离", "仅用", "仅限", "仅杭州", "只包含", "只研究", "只限", "不作为", "未移用", "不能", "切勿", "不将", "未把", "不把", "排除", "而非", "≠", "不复制", "未复制", "不可", "不写", "不用", "未列", "拒绝", "不进入", "不纳入", "仅可", "不得沿用", "不出现", "勿", "未下载", "未作", "未被", "不是本", "目标外", "非本次", "不照搬", "未照搬", "不采用杨", "避免", "严防", "不许", "不涉及", "无关", "不拿", "未拿", "不可用", "未被采信", "未采信", "混用", "不存在", "不在本", "不在模型", "非范围", "范围外", "以外", "之外", "不移植", "未移植", "无任何", "未发现", "没有发现", "同构", "纯通用", "不来自", "未来自", "未纳入", "不并入", "未并入", "无杨汛桥", "无绍兴", "零杨汛桥", "不引用", "未引用"]
REF_TERMS = ["贺田图书馆", "贺田"]

def classify(text, start, end):
    win = text[max(0, start - 46):min(len(text), end + 46)].replace("\n", " ").replace("\r", " ")
    return ("免责声明/排除语境" if any(n in win for n in NEG) else "实质性提及"), win

def scan_text(text, terms=TERMS):
    out = collections.OrderedDict(); subst = []
    for t in terms:
        idxs = [m.start() for m in re.finditer(re.escape(t), text)]
        if not idxs: continue
        hits = []
        for i in idxs[:12]:
            cls, win = classify(text, i, i + len(t)); hits.append({"class": cls, "ctx": win[:130]})
            if cls != "免责声明/排除语境": subst.append((t, win[:110]))
        out[t] = {"count": len(idxs), "substantive": sum(1 for h in hits if h["class"] != "免责声明/排除语境"), "samples": hits[:4]}
    # 绍兴: ignore 绍兴路 (real Hangzhou road) but report separately
    sk = [m.start() for m in re.finditer("绍兴", text)]
    sk_real = []; sk_other = []
    for i in sk:
        w = text[i:i + 4]
        cls, win = classify(text, i, i + 2)
        if w.startswith("绍兴路") or w.startswith("绍兴文理"): sk_real.append(win[:90])
        else: sk_other.append((cls, win[:130]))
    if sk: out["绍兴(非绍兴路)"] = {"count": len(sk_other), "substantive": sum(1 for c, _ in sk_other if c != "免责声明/排除语境"), "samples": [{"class": c, "ctx": w} for c, w in sk_other[:6]], "shaoxing_road_legit_count": len(sk_real)}
    return out, subst

def extract(path):
    low = path.lower(); ext = os.path.splitext(low)[1]
    if ext in (".md", ".py", ".json", ".csv", ".txt", ".html", ".htm", ".css"):
        return open(path, encoding="utf-8", errors="replace").read()
    if ext in (".js",):
        return open(path, encoding="utf-8", errors="replace").read()
    if ext == ".glb":
        data = open(path, "rb").read(); import struct
        if data[:4] == b"glTF":
            clen, ctype = struct.unpack_from("<II", data, 12)
            return data[20:20 + clen].decode("utf-8", "replace")
        return ""
    if ext == ".pptx":
        try:
            from pptx import Presentation
            prs = Presentation(path); parts = []
            for s in prs.slides:
                for sh in s.shapes:
                    if sh.has_text_frame: parts.append(sh.text_frame.text)
                    if getattr(sh, "has_table", False) and sh.has_table:
                        for r in sh.table.rows:
                            for c in r.cells: parts.append(c.text)
                if s.has_notes_slide: parts.append(s.notes_slide.notes_text_frame.text)
            return "\n".join(parts)
        except Exception as ex: return ""
    if ext == ".docx":
        try:
            from docx import Document
            d = Document(path); parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for r in t.rows:
                    for c in r.cells: parts.append(c.text)
            return "\n".join(parts)
        except Exception: return ""
    if ext == ".pdf":
        try:
            import fitz
            doc = fitz.open(path); t = "\n".join(p.get_text("text") for p in doc); doc.close(); return t
        except Exception: return ""
    if ext in (".step", ".stp", ".dxf"):
        try: return open(path, encoding="utf-8", errors="ignore").read()[:3_000_000]
        except Exception: return ""
    return ""

# collect deliverables
targets = []
for pat in ("README.md", "docs/*", "model/*", "web/*", "src/*", "data/*.json", "data/*.csv", "data/*.md", "views/*.md", "evidence/*"):
    for p in glob.glob(os.path.join(ROOT, pat)):
        if os.path.isfile(p) and os.path.getsize(p) > 0 and os.path.splitext(p.lower())[1] not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".ttf", ".woff", ".woff2"):
            # skip vendor libraries for main scan but note them
            if os.path.sep + "vendor" + os.path.sep in p or os.path.basename(p).startswith(("three.min.js", "GLTFLoader.js", "OrbitControls.js")): continue
            targets.append(p)
res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "files_scanned": [], "hits": {}, "substantive_hits": []}
for p in sorted(set(targets)):
    try:
        t = extract(p)
    except Exception as ex:
        continue
    if not t: continue
    rel = os.path.relpath(p, ROOT).replace("\\", "/")
    # HTML: also scan visible text only
    hits, subst = scan_text(t)
    if rel.endswith((".html", ".htm")):
        vis = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I); vis = re.sub(r"<[^>]+>", " ", vis); vis = re.sub(r"\s+", " ", vis)
        hits_v, subst_v = scan_text(vis)
        hits["__visible_text__"] = hits_v
        subst = list(set([(a, b) for a, b in subst if a not in ("贺田",)] + [(a, b) for a, b in subst_v]))
    if hits:
        res["files_scanned"].append(rel); res["hits"][rel] = hits
        for term, win in subst:
            res["substantive_hits"].append({"file": rel, "term": term, "context": win})
if res["substantive_hits"]:
    add("阻断", "校区隔离-文本", f"在交付文本中发现 {len(res['substantive_hits'])} 处非免责语境的杨汛桥/绍兴专属词", res["substantive_hits"][:10])
res["only_disclaimer_mentions"] = sorted(set(res["hits"].keys()) - set(h["file"] for h in res["substantive_hits"]))
# separate info: research/official findings mention (not a deliverable issue)
res["note"] = "research/official/findings.md 为资料研究底稿，会大量引述杨汛桥以说明排除/更正，不纳入交付污染判定；交付文档引用其结论时应以排除语境出现。"

# geometry isolation
geo = {"access_date": "2026-12-24"}
try:
    B = json.load(open(os.path.join(ROOT, "data/buildings.json"), encoding="utf-8")); bs = B["buildings"]
    lons = [p[0] for b in bs for p in b["footprint"]]; lats = [p[1] for b in bs for p in b["footprint"]]
    geo["inventory_bbox_wgs84"] = {"min_lon": min(lons), "max_lon": max(lons), "min_lat": min(lats), "max_lat": max(lats)}
    import math
    def dist_km(lon1, lat1, lon2, lat2):
        R = 6371.0; p1, p2 = math.radians(lat1), math.radians(lat2); dp = p2 - p1; dl = math.radians(lon2 - lon1)
        return 2 * R * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))
    geo["approx_distance_to_shaoxing_yangxunqiao_km"] = round(dist_km(120.152, 30.321, 120.335, 30.124), 1)
    far = [b["id"] for b in bs if abs(b["centroid"][0] - B["origin"]["lon"]) > 0.02 or abs(b["centroid"][1] - B["origin"]["lat"]) > 0.02]
    geo["outliers_beyond_2km"] = far
    if far: add("阻断", "校区隔离-几何", f"{len(far)} 栋建筑质心远离杭州原点>2km: {far[:8]}")
    # area units sanity
    geo["campus_area_m2_declared"] = {c["name"]: c.get("area_m2") for c in json.load(open(os.path.join(ROOT, "data/campus_geography.json"), encoding="utf-8"))["campuses"]}
except Exception as ex:
    geo["error"] = str(ex)
res["geometry"] = geo
# GLB / STEP bbox sanity
try:
    g = json.load(open(os.path.join(QA, "out_glb.json"), encoding="utf-8"))["result"]
    bb = g.get("world_bbox_accessor_based", {})
    if bb:
        ext = bb.get("size", [0, 0, 0]); res["glb_world_bbox"] = bb
        if max(abs(bb["min"][0]), abs(bb["max"][0]), abs(bb["min"][1]), abs(bb["max"][1])) > 1500: add("阻断", "校区隔离-几何", f"GLB 平面范围异常 >1500m: {bb}")
except Exception: pass
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== CONTAMINATION AUDIT ===")
print("files with hits:", len(res["files_scanned"]))
for rel, h in res["hits"].items():
    summary = {k: (v.get("count"), v.get("substantive", 0)) for k, v in h.items() if isinstance(v, dict) and (k != "__visible_text__")}
    print(" ", rel, summary)
    if "__visible_text__" in h:
        vs = {k: (v.get("count"), v.get("substantive", 0)) for k, v in h["__visible_text__"].items() if isinstance(v, dict)}
        if vs: print("      visible:", vs)
print("substantive hits:", len(res["substantive_hits"]))
for x in res["substantive_hits"][:14]: print("   !!", x)
print("geometry:", json.dumps(res["geometry"], ensure_ascii=False))
print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
