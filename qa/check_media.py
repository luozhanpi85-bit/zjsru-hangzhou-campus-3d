# -*- coding: utf-8 -*-
"""Agent G 独立质检 · views/ 与 evidence/ 图像数量、清晰度、空白度量化
用法: python qa/check_media.py [--out qa/out_media.json]
"""
import os, sys, json, glob, datetime
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa"); OUT = os.path.join(QA, "out_media.json")
if "--out" in sys.argv: OUT = sys.argv[sys.argv.index("--out") + 1]
findings = []
def add(level, area, msg, evidence=None): findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})

def analyze(path):
    img = Image.open(path); img.load()
    w, h = img.size; mode = img.mode
    rgb = img.convert("RGB")
    scale = min(1.0, 1400.0 / max(w, h))
    if scale < 1.0: rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    a = np.asarray(rgb, dtype=np.float32)
    g = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    # laplacian variance (sharpness proxy)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]) if min(g.shape) > 2 else np.zeros((1, 1))
    mean = a.reshape(-1, 3).mean(axis=0).round(1).tolist()
    std = float(a.std())
    q = (a.astype(np.uint8) // 8).astype(np.int32).reshape(-1, 3); uniq = int(len(np.unique(q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2])))
    dark = float((g < 12).mean()); bright = float((g > 246).mean())
    sat = float(((a.max(axis=2) - a.min(axis=2)) > 18).mean())
    return {"file": os.path.relpath(path, ROOT).replace("\\", "/"), "bytes": os.path.getsize(path), "width": w, "height": h, "megapixels": round(w * h / 1e6, 2), "mode": mode,
            "mean_rgb": mean, "std": round(std, 1), "unique_color_buckets": uniq, "dark_frac": round(dark, 3), "bright_frac": round(bright, 3), "saturated_frac": round(sat, 3),
            "laplacian_var": round(float(lap.var()), 1) if lap.size else 0.0}

res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds")}
for dname in ("views", "evidence", "data/site"):
    d = os.path.join(ROOT, dname); items = []
    if os.path.isdir(d):
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            for p in sorted(glob.glob(os.path.join(d, ext)) + glob.glob(os.path.join(d, "**", ext), recursive=True)):
                try: items.append(analyze(p))
                except Exception as ex: items.append({"file": os.path.relpath(p, ROOT).replace("\\", "/"), "error": str(ex)})
    # dedupe by file
    seen = set(); uniq_items = []
    for it in items:
        if it["file"] in seen: continue
        seen.add(it["file"]); uniq_items.append(it)
    res[dname] = uniq_items

views = res.get("views", [])
res["views_count"] = len(views)
res["views_note"] = "主展示图统计（views/ 下全部栅格图）"
if len(views) < 8: add("阻断" if len(views) < 6 else "重要", "展示图", f"views/ 仅 {len(views)} 张图 < 要求至少 8 张")
bad_res = [v for v in views if ("error" in v) or v.get("width", 0) < 1200 or v.get("height", 0) < 700]
if bad_res: add("重要", "展示图分辨率", f"{len(bad_res)} 张展示图无法读取或分辨率低于 1200×700", [(v["file"], v.get("width"), v.get("height"), v.get("error")) for v in bad_res])
for v in views:
    if "error" in v: continue
    if v.get("std", 99) < 3.0 or v.get("unique_color_buckets", 99) < 6: add("阻断", "展示图空白", f"{v['file']} 疑似空白/近单色 (std={v.get('std')}, buckets={v.get('unique_color_buckets')})")
    elif v.get("laplacian_var", 99) < 4.0: add("重要", "展示图清晰度", f"{v['file']} 疑似模糊/低细节 (lap_var={v.get('laplacian_var')})")
    if v.get("dark_frac", 0) > 0.6: add("次要", "展示图曝光", f"{v['file']} 偏暗 (dark_frac={v['dark_frac']})")
if views:
    res["views_summary"] = {"min_w": min(v["width"] for v in views if "width" in v), "max_w": max(v["width"] for v in views if "width" in v), "min_h": min(v["height"] for v in views if "height" in v), "max_h": max(v["height"] for v in views if "height" in v),
                            "bytes_sum_mb": round(sum(v["bytes"] for v in views if "bytes" in v) / 1e6, 2), "lap_var_min": min(v.get("laplacian_var", 0) for v in views), "std_min": min(v.get("std", 0) for v in views)}
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== MEDIA AUDIT ===")
for dname in ("views", "evidence", "data/site"):
    for it in res.get(dname, []):
        print(dname, it.get("file"), it.get("width"), "x", it.get("height"), "bytes", it.get("bytes"), "std", it.get("std"), "lap", it.get("laplacian_var"), "buckets", it.get("unique_color_buckets"), "sat", it.get("saturated_frac"), it.get("error", ""))
print("summary:", res.get("views_summary")); print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
