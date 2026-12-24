# -*- coding: utf-8 -*-
"""Agent G 独立质检 · STEP / DXF 可重开与结构审查（只读 model/，只写 qa/）
用法: python qa/check_cad.py
"""
import os, sys, json, re, datetime, collections, math, traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa")
OUT = os.path.join(QA, "out_cad.json")
findings = []
def add(level, area, msg, evidence=None):
    findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})
res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds")}

# ---------------- STEP ----------------
step_path = None
for cand in ("hz_campus_massing.step", "hz_campus.step", "hz_campus.STEP"):
    if os.path.exists(os.path.join(ROOT, "model", cand)): step_path = os.path.join(ROOT, "model", cand); break
model_files = sorted(os.listdir(os.path.join(ROOT, "model"))) if os.path.isdir(os.path.join(ROOT, "model")) else []
res["model_files"] = [{"name": f, "bytes": os.path.getsize(os.path.join(ROOT, "model", f))} for f in model_files]
if not step_path:
    res["step"] = {"exists": False, "candidates_found": [f for f in model_files if f.lower().endswith((".step", ".stp"))]}
    add("重要", "STEP", f"未找到 STEP 文件（model/ 现有: {model_files}）")
else:
    sp = {"exists": True, "file": os.path.basename(step_path), "bytes": os.path.getsize(step_path)}
    txt = open(step_path, "r", encoding="utf-8", errors="ignore").read()
    sp["header_iso_10303_21"] = txt.lstrip().startswith("ISO-10303-21;")
    sp["has_end_iso"] = "END-ISO-10303-21;" in txt[-200:]
    prods = re.findall(r"PRODUCT\s*\(\s*'([^']*)'", txt)
    sp["product_count"] = len(prods)
    sp["products_with_HZ_id"] = sorted(set(re.findall(r"HZ-[SN]-\d{2}", txt)))
    sp["products_sample"] = prods[:12]
    sp["si_mm_unit_declared"] = bool(re.search(r"SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.\s*\)", txt))
    sp["si_m_unit_only"] = bool(re.search(r"SI_UNIT\s*\(\s*\$\s*,\s*\.METRE\.\s*\)", txt))
    sp["solid_brep_entities_text"] = len(re.findall(r"MANIFOLD_SOLID_BREP\s*\(", txt))
    # re-open with OCP via cadquery
    try:
        import cadquery as cq
        t0 = datetime.datetime.now()
        wp = cq.importers.importStep(step_path)
        shape = wp.val()
        solids = shape.Solids()
        sp["import_seconds"] = round((datetime.datetime.now() - t0).total_seconds(), 1)
        sp["solids_imported"] = len(solids)
        invalid = []; vols = []; zmin = 1e18; zmax = -1e18; xmin = 1e18; xmax = -1e18; ymin = 1e18; ymax = -1e18
        import OCP.BRepCheck as BC
        for i, s in enumerate(solids):
            try:
                ok = s.isValid()
            except Exception:
                ok = None
            v = s.Volume()
            bb = s.BoundingBox()
            vols.append(v)
            xmin = min(xmin, bb.xmin); xmax = max(xmax, bb.xmax); ymin = min(ymin, bb.ymin); ymax = max(ymax, bb.ymax); zmin = min(zmin, bb.zmin); zmax = max(zmax, bb.zmax)
            if ok is False or v <= 0: invalid.append({"i": i, "valid": ok, "volume_mm3": v})
        sp["invalid_or_zero_volume_solids"] = len(invalid); sp["invalid_samples"] = invalid[:8]
        sp["volume_m3_total"] = round(sum(vols) / 1e9, 2); sp["volume_m3_min"] = round(min(vols) / 1e9, 4) if vols else None; sp["volume_m3_max"] = round(max(vols) / 1e9, 2) if vols else None
        sp["bbox_mm"] = {"xmin": round(xmin, 1), "xmax": round(xmax, 1), "ymin": round(ymin, 1), "ymax": round(ymax, 1), "zmin": round(zmin, 1), "zmax": round(zmax, 1)}
        sp["bbox_m"] = {k: round(v / 1000.0, 2) for k, v in sp["bbox_mm"].items()}
        # compare with campus buildings bbox
        B = json.load(open(os.path.join(ROOT, "data/buildings.json"), encoding="utf-8"))["buildings"]
        bx0 = min(b["bbox_local_m"]["min_x"] for b in B); bx1 = max(b["bbox_local_m"]["max_x"] for b in B)
        by0 = min(b["bbox_local_m"]["min_y"] for b in B); by1 = max(b["bbox_local_m"]["max_y"] for b in B)
        sp["inventory_bbox_m"] = {"xmin": round(bx0, 1), "xmax": round(bx1, 1), "ymin": round(by0, 1), "ymax": round(by1, 1)}
        sp["bbox_delta_vs_inventory_m"] = {"xmin": round(xmin / 1000 - bx0, 1), "xmax": round(xmax / 1000 - bx1, 1), "ymin": round(ymin / 1000 - by0, 1), "ymax": round(ymax / 1000 - by1, 1)}
        if len(solids) < 48: add("重要", "STEP", f"STEP 仅导入 {len(solids)} 个实体，少于 48 栋（若为合并体量需报告说明）")
        if invalid: add("重要", "STEP", f"STEP 有 {len(invalid)} 个无效/零体积实体", invalid[:5])
        if not sp["header_iso_10303_21"] or not sp["has_end_iso"]: add("阻断", "STEP", "STEP 文件头/尾不完整")
        if abs(xmin / 1000) > 5000 or abs(xmax / 1000) > 5000: add("重要", "STEP", f"STEP X 范围 {xmin/1000:.1f}..{xmax/1000:.1f} m 超出校园合理范围(±5000)，可能单位/坐标错误")
    except Exception as ex:
        sp["import_error"] = traceback.format_exc()[-1500:]
        add("阻断", "STEP", f"STEP 无法用 OCP/CadQuery 重新打开: {type(ex).__name__}: {ex}")
    res["step"] = sp

# ---------------- DXF ----------------
dxf_path = None
for cand in ("hz_campus_site.dxf", "hz_campus.dxf"):
    if os.path.exists(os.path.join(ROOT, "model", cand)): dxf_path = os.path.join(ROOT, "model", cand); break
if not dxf_path:
    res["dxf"] = {"exists": False}
    add("重要", "DXF", "未找到 DXF 文件")
else:
    import ezdxf
    dp = {"exists": True, "file": os.path.basename(dxf_path), "bytes": os.path.getsize(dxf_path)}
    try:
        doc = ezdxf.readfile(dxf_path)
        dp["dxfversion"] = doc.dxfversion; dp["encoding"] = doc.encoding
        msp = doc.modelspace()
        dp["insunits"] = doc.header.get("$INSUNITS", None); dp["measurement"] = doc.header.get("$MEASUREMENT", None)
        dp["layers"] = sorted(l.dxf.name for l in doc.layers)
        dp["linetypes"] = sorted(l.dxf.name for l in doc.linetypes)
        ents = list(msp)
        dp["entity_count"] = len(ents)
        type_ct = collections.Counter(e.dxftype() for e in ents); dp["entity_types"] = dict(type_ct)
        by_layer = collections.Counter(e.dxf.layer for e in ents); dp["entities_by_layer"] = dict(by_layer)
        # closed polylines (building outlines)
        closed_lw = [e for e in ents if e.dxftype() == "LWPOLYLINE" and e.closed]
        dp["closed_lwpolyline"] = len(closed_lw)
        closed_by_layer = collections.Counter(e.dxf.layer for e in closed_lw); dp["closed_by_layer"] = dict(closed_by_layer)
        texts = []
        for e in ents:
            if e.dxftype() == "TEXT": texts.append(e.dxf.text)
            elif e.dxftype() == "MTEXT": texts.append(e.text)
        dp["text_count"] = len(texts)
        hz_text = sorted(set(t for t in texts if re.search(r"HZ-[SN]-\d{2}", t)))
        dp["text_with_HZ_id_unique"] = len(hz_text); dp["text_with_HZ_id_samples"] = hz_text[:10]
        dp["blocks"] = len(list(doc.blocks)); dp["insert_count"] = type_ct.get("INSERT", 0)
        auditor = doc.audit()
        dp["audit_errors"] = len(auditor.errors); dp["audit_fixes"] = len(auditor.fixes)
        dp["audit_error_samples"] = [str(e) for e in auditor.errors[:5]]
        try:
            from ezdxf import bbox as ezbbox
            ext = ezbbox.extents(msp, fast=True)
            dp["extents"] = {"xmin": round(ext.extmin.x, 2), "ymin": round(ext.extmin.y, 2), "zmin": round(ext.extmin.z, 2), "xmax": round(ext.extmax.x, 2), "ymax": round(ext.extmax.y, 2), "zmax": round(ext.extmax.z, 2)} if ext.has_data else None
        except Exception as ex:
            dp["extents_error"] = str(ex)
        # polyline bbox layer samples
        if dp["insunits"] != 6: add("重要", "DXF", f"$INSUNITS={dp['insunits']}，不是米制(6)")
        if dp["audit_errors"]: add("重要", "DXF", f"ezdxf audit 报 {dp['audit_errors']} 个错误", dp["audit_error_samples"])
        if dp["closed_lwpolyline"] < 48: add("重要", "DXF", f"闭合多段线 {dp['closed_lwpolyline']} 条，少于 48 栋建筑轮廓")
        if dp["text_with_HZ_id_unique"] < 48: add("次要", "DXF", f"模型空间含 HZ 编号的文字仅 {dp['text_with_HZ_id_unique']} 个")
        if dp.get("extents"):
            e = dp["extents"]
            if max(abs(e["xmin"]), abs(e["xmax"]), abs(e["ymin"]), abs(e["ymax"])) > 5000: add("重要", "DXF", f"DXF 范围超界(可能单位错误): {e}")
    except Exception as ex:
        dp["import_error"] = traceback.format_exc()[-1200:]
        add("阻断", "DXF", f"DXF 无法重开: {type(ex).__name__}: {ex}")
    res["dxf"] = dp

# optional other CAD
res["other_cad"] = [f for f in model_files if f.lower().endswith((".ifc", ".dwg", ".stp"))]
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== CAD AUDIT ===")
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:6000])
