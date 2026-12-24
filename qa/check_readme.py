# -*- coding: utf-8 -*-
"""Agent G 独立质检 · 交付清单 / README 路径一致性 / 脚本静态检查
用法: python qa/check_readme.py [--out qa/out_readme.json]
"""
import os, sys, re, json, glob, py_compile, ast, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa"); OUT = os.path.join(QA, "out_readme.json")
if "--out" in sys.argv: OUT = sys.argv[sys.argv.index("--out") + 1]
findings = []
def add(level, area, msg, evidence=None): findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})
res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds")}
ROOT_REL = lambda p: os.path.relpath(p, ROOT).replace("\\", "/")
# inventory
inv = {}
for d in ("model", "web", "docs", "views", "evidence", "src", "data", "qa"):
    p = os.path.join(ROOT, d); arr = []
    if os.path.isdir(p):
        for dp, dn, fn in os.walk(p):
            if "\\qa" in dp or dp.endswith("qa"): continue
            for f in fn:
                fp = os.path.join(dp, f)
                try: arr.append({"path": ROOT_REL(fp), "bytes": os.path.getsize(fp)})
                except Exception: pass
    inv[d] = arr
res["inventory"] = inv
res["inventory_summary"] = {d: {"files": len(v), "bytes": sum(x["bytes"] for x in v)} for d, v in inv.items()}
res["root_files"] = [{"name": f, "bytes": os.path.getsize(os.path.join(ROOT, f))} for f in sorted(os.listdir(ROOT)) if os.path.isfile(os.path.join(ROOT, f))]
# zero-byte files
zero = [x["path"] for v in inv.values() for x in v if x["bytes"] == 0]
res["zero_byte_files"] = zero
if zero: add("重要", "交付文件", f"存在 0 字节文件: {zero[:10]}")

# required deliverables
model_files = [x["path"] for x in inv["model"]]
glb = [x for x in model_files if x.lower().endswith(".glb")]
step = [x for x in model_files if x.lower().endswith((".step", ".stp"))]
dxf = [x for x in model_files if x.lower().endswith(".dxf")]
meta = [x for x in model_files if x.endswith(".json")]
htmls = [x for x in inv["docs"] + inv["web"] if x["path"].lower().endswith(".html") and "_dev" not in x["path"] and not x["path"].endswith("template.html")]
pptx = [x for x in inv["docs"] if x["path"].lower().endswith(".pptx")]
pdf = [x for x in inv["docs"] if x["path"].lower().endswith(".pdf")]
readme = [x for x in res["root_files"] if x["name"].lower() == "readme.md"]
views = [x for x in inv["views"] if x["path"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
res["deliverables"] = {"glb": glb, "step": step, "dxf": dxf, "meta_json": meta, "html": htmls, "pptx": pptx, "pdf": pdf, "readme_md": [x["name"] for x in readme], "views_count": len(views), "views_files": [x["path"] for x in views]}
if not glb: add("阻断", "交付物", "缺少 GLB 模型")
if not htmls: add("阻断", "交付物", "缺少离线 HTML")
if not step: add("次要", "交付物", "未提供 STEP（schema 标为可选；若工具受限需在文档说明）")
if not dxf: add("次要", "交付物", "未提供 DXF（schema 标为可选；若工具受限需在文档说明）")
if not readme: add("阻断", "交付物", "根目录缺少 README.md")
if len(views) < 8: add("重要", "交付物", f"views/ 展示图仅 {len(views)} 张 < 8")
if not meta: add("重要", "交付物", "model/ 缺少 meta/manifest JSON")

# README path extraction
def check_paths(md_path, base_dirs):
    txt = open(md_path, encoding="utf-8-sig").read()
    cand = []
    # markdown links
    for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", txt):
        tgt = m.group(2).strip()
        if re.match(r"^(https?:|mailto:|#|data:)", tgt): continue
        cand.append((tgt.split("#")[0], "md_link", m.group(1)[:40]))
    # backticked tokens
    for m in re.finditer(r"`([^`\n]{1,160})`", txt):
        tok = m.group(1).strip()
        if any(c in tok for c in "*?<>|"): continue
        if re.match(r"^(https?:|python|pip|cd |curl|npm|node |powershell|pwsh)", tok): continue
        KNOWN_DIRS = ("docs/", "views/", "model/", "src/", "qa/", "web/", "data/", "research/", "evidence/")
        is_file = bool(re.search(r"\.(md|html|htm|png|jpg|jpeg|glb|gltf|step|stp|dxf|pptx|pdf|docx|xlsx|csv|json|py|js|css|txt|svg)$", tok, re.I))
        is_dirish = ("/" in tok and " " not in tok and not tok.endswith("/") and tok.startswith(KNOWN_DIRS))
        if is_file or is_dirish:
            if " " in tok and not re.search(r"\.(md|html|glb|step|dxf|pptx|pdf|docx|xlsx|csv|json|py)$", tok, re.I): continue
            cand.append((tok, "code", ""))
    seen = set(); rows = []; missing = []
    for tok, kind, label in cand:
        t = tok.strip().strip("`").replace("\\", "/").lstrip("./")
        if t in seen: continue
        seen.add(t)
        # strip line refs like path:12-30
        t2 = re.sub(r":\d+(-\d+)?$", "", t)
        found = None
        for base in base_dirs:
            p = os.path.normpath(os.path.join(base, t2))
            if os.path.exists(p): found = p; break
        # glob?
        if not found and any(c in t2 for c in "*"):
            g = glob.glob(os.path.join(ROOT, t2)); found = g[0] if g else None
        # 文档里的省略写法（如 docs/01_…核验报告.pdf）按前缀+后缀唯一匹配真实文件
        if not found and ("…" in t2 or "..." in t2):
            parts = re.split(r"…|\.\.\.", t2); pre = parts[0]; suf = parts[-1]
            g = [f for f in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True) if os.path.isfile(f) and ROOT_REL(f).startswith(pre) and ROOT_REL(f).endswith(suf)]
            found = g[0] if len(g) == 1 else None
        rows.append({"token": tok, "kind": kind, "found": bool(found), "resolved": ROOT_REL(found) if found else None})
        if not found: missing.append(tok)
    return {"md": ROOT_REL(md_path), "tokens": len(seen), "found": len(seen) - len(missing), "missing": missing, "rows": rows}

res["readme_checks"] = []
if readme:
    rp = os.path.join(ROOT, "README.md")
    chk = check_paths(rp, [ROOT, os.path.join(ROOT, "docs"), os.path.join(ROOT, "web"), os.path.join(ROOT, "model"), os.path.join(ROOT, "views")]); res["readme_checks"].append(chk)
    if chk["missing"]: add("重要", "README路径", f"README.md 中 {len(chk['missing'])}/{chk['tokens']} 个路径/文件名未能解析到实际文件", chk["missing"][:15])
    rtxt = open(rp, encoding="utf-8-sig").read()
    res["readme_flags"] = {"len": len(rtxt), "has_hangzhou": "杭州" in rtxt or "拱宸桥" in rtxt, "has_disclaimer": any(w in rtxt for w in ("示意", "非测绘", "资料复原")), "has_pending": any(w in rtxt for w in ("待核实", "未核实", "估测", "示意", "推定", "待核")), "has_date": "2026" in rtxt}
    for k, v in res["readme_flags"].items():
        if k in ("has_hangzhou", "has_disclaimer", "has_pending", "has_date") and not v: add("重要", "README内容", f"README 缺少要点: {k}")
# other md docs paths (docs/*.md, web/README.md etc.)
for mp in glob.glob(os.path.join(ROOT, "docs", "*.md")) + glob.glob(os.path.join(ROOT, "web", "*.md")) + glob.glob(os.path.join(ROOT, "model", "*.md")):
    chk = check_paths(mp, [ROOT, os.path.dirname(mp), os.path.join(ROOT, "docs"), os.path.join(ROOT, "web"), os.path.join(ROOT, "model")]); res["readme_checks"].append(chk)
    if chk["missing"]: add("次要", "文档路径", f"{ROOT_REL(mp)} 有 {len(chk['missing'])} 个路径 token 未能解析（可能是通配/示意性写法）", chk["missing"][:10])

# src scripts static checks
scripts = []
for p in sorted(glob.glob(os.path.join(ROOT, "src", "*.py"))):
    d = {"file": os.path.basename(p), "bytes": os.path.getsize(p), "lines": 0, "compile_ok": False, "abs_paths": [], "banned_tokens": [], "has_main": False}
    try:
        s = open(p, encoding="utf-8-sig").read(); d["lines"] = s.count("\n") + 1
        ast.parse(s); d["compile_ok"] = True
        d["abs_paths"] = sorted(set(re.findall(r"[\"']([A-Za-z]:[\\/][^\"']{1,70})[\"']", s)))[:8]
        d["banned_tokens"] = sorted(set(re.findall(r"杨汛桥|Yangxunqiao|YXQ-[A-Z]\d+", s)))[:6]
        d["has_main"] = "__main__" in s
    except Exception as ex:
        d["error"] = str(ex); add("阻断", "重建脚本", f"{os.path.basename(p)} 语法错误: {ex}")
    scripts.append(d)
    if d["abs_paths"]:
        # Windows 系统字体路径属于可移植的环境依赖（脚本应带 fallback）；项目目录/用户目录绝对路径才是真正不可移植
        is_font_only = all(re.search(r"(?i)[\\/]fonts[\\/]|msyh|simhei|simsun", a) for a in d["abs_paths"])
        if is_font_only:
            add("次要", "脚本环境依赖", f"{os.path.basename(p)} 引用 Windows 字体绝对路径（环境依赖，Linux/无微软雅黑环境需字体回退）: {d['abs_paths'][:4]}")
        else:
            add("重要", "脚本路径", f"{os.path.basename(p)} 含硬编码绝对路径 {d['abs_paths'][:4]}")
res["src_scripts"] = scripts
if not scripts: add("重要", "重建脚本", "src/ 下未找到 Python 重建脚本")

# name consistency: filenames must contain 杭州校区 (not 杨汛桥)
bad_names = []
for v in inv.values():
    for x in v:
        if any(w in x["path"] for w in ("杨汛桥", "Yangxunqiao", "YXQ")): bad_names.append(x["path"])
res["files_with_forbidden_name"] = bad_names
if bad_names: add("阻断", "命名隔离", f"交付目录出现杨汛桥命名的文件: {bad_names[:10]}")

res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== README/PATHS AUDIT ===")
print("inventory summary:", json.dumps(res["inventory_summary"], ensure_ascii=False))
print("deliverables:", json.dumps({k: v for k, v in res["deliverables"].items() if k != "views_files"}, ensure_ascii=False))
for c in res["readme_checks"]:
    print("paths:", c["md"], "tokens", c["tokens"], "found", c["found"], "missing:", c["missing"][:12])
print("readme flags:", res.get("readme_flags"))
for s in scripts: print("script:", s["file"], s["lines"], "lines compile", s["compile_ok"], "abs", s["abs_paths"][:3], "banned", s["banned_tokens"], s.get("error", ""))
print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
