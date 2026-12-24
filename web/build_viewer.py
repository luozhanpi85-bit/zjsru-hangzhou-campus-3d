#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_viewer.py — 将杭州校区 GLB / metadata / three.js 通用库合并为单文件离线 HTML。

用法（在任意目录运行均可）：
    python web/build_viewer.py
    python web/build_viewer.py --glb model/hz_campus.glb --meta model/hz_campus_meta.json --out web/hz_campus_viewer.html

说明：
  * 模板 = web/template.html + web/viewer.css + web/viewer.js
  * 通用库 = web/vendor/{three.min.js, GLTFLoader.js, OrbitControls.js}
  * 全部内联；GLB 以 base64 内嵌；页面不产生任何外部请求。
  * 只读 model/ 输入，只写 web/ 输出；不会修改 docs/。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import struct
import sys
from datetime import datetime
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
DEFAULT_GLB = ROOT / "model" / "hz_campus.glb"
DEFAULT_META = ROOT / "model" / "hz_campus_meta.json"
DEFAULT_OUT = WEB / "hz_campus_viewer.html"

VENDOR = {
    "/*__VENDOR_THREE__*/": WEB / "vendor" / "three.min.js",
    "/*__VENDOR_GLTF_LOADER__*/": WEB / "vendor" / "GLTFLoader.js",
    "/*__VENDOR_ORBIT_CONTROLS__*/": WEB / "vendor" / "OrbitControls.js",
}


def die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print("[build_viewer] ERROR: " + msg, file=sys.stderr)
    raise SystemExit(2)


def inspect_glb(glb: bytes) -> dict:
    """校验 GLB 头与 JSON chunk，返回结构摘要；拒绝外链资源与不支持的压缩扩展。"""
    if len(glb) < 20:
        die("GLB 文件过短")
    magic, version, length = struct.unpack_from("<4sII", glb, 0)
    if magic != b"glTF":
        die("不是 glTF 二进制文件（magic 不是 glTF）")
    if version != 2:
        die(f"仅支持 glTF 2.0，当前 version={version}")
    if length != len(glb):
        print(f"[build_viewer] WARN: GLB 头记录长度 {length} 与文件实际长度 {len(glb)} 不一致，按实际字节继续")
    off = 12
    json_chunk = None
    bin_len = 0
    while off + 8 <= len(glb):
        clen, ctype = struct.unpack_from("<II", glb, off)
        off += 8
        chunk = glb[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:  # JSON
            json_chunk = chunk
        elif ctype == 0x004E4942:  # BIN
            bin_len = len(chunk)
    if json_chunk is None:
        die("GLB 缺少 JSON chunk")
    try:
        doc = json.loads(json_chunk.decode("utf-8").rstrip(" \t\r\n\x00"))
    except Exception as exc:  # noqa: BLE001
        die(f"GLB JSON chunk 解析失败: {exc}")
    required = doc.get("extensionsRequired", []) or []
    unsupported = [x for x in required if x not in ("KHR_materials_unlit", "KHR_mesh_quantization", "KHR_texture_transform")]
    if unsupported:
        die("GLB 需要额外的扩展解码器，无法用内嵌 GLTFLoader 解析: " + ", ".join(unsupported)
            + "。请让导出脚本输出未压缩/标准材质版本。")
    ext_uris = []
    for i, b in enumerate(doc.get("buffers", []) or []):
        u = b.get("uri")
        if u and not u.startswith("data:"):
            ext_uris.append(f"buffers[{i}].uri={u}")
    for i, im in enumerate(doc.get("images", []) or []):
        u = im.get("uri")
        if u and not u.startswith("data:"):
            ext_uris.append(f"images[{i}].uri={u}")
    if ext_uris:
        die("GLB 引用了外部资源，无法保证离线单文件自包含: " + "; ".join(ext_uris))
    nodes = doc.get("nodes", []) or []
    scenes = doc.get("scenes", []) or []
    roots = []
    if scenes:
        roots = [nodes[i].get("name", f"node{i}") for i in scenes[0].get("nodes", []) if i < len(nodes)]
    return {
        "version": version,
        "bytes": len(glb),
        "bin_bytes": bin_len,
        "nodes": len(nodes),
        "meshes": len(doc.get("meshes", []) or []),
        "materials": len(doc.get("materials", []) or []),
        "accessors": len(doc.get("accessors", []) or []),
        "animations": len(doc.get("animations", []) or []),
        "extensions_required": required,
        "extensions_used": doc.get("extensionsUsed", []) or [],
        "scene_root_names": roots,
        "scene_root_children": [nodes[i].get("name", f"node{i}") for i in (nodes[scenes[0]["nodes"][0]].get("children", []) if roots and scenes and scenes[0].get("nodes") and scenes[0]["nodes"][0] < len(nodes) else [])] if scenes and scenes[0].get("nodes") else [],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build standalone offline Hangzhou campus viewer")
    ap.add_argument("--glb", type=Path, default=DEFAULT_GLB, help="输入 GLB（默认 model/hz_campus.glb）")
    ap.add_argument("--meta", type=Path, default=DEFAULT_META, help="输入 metadata JSON（默认 model/hz_campus_meta.json）")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出单文件 HTML（默认 web/hz_campus_viewer.html）")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    glb_path = args.glb if args.glb.is_absolute() else (Path.cwd() / args.glb if args.glb.exists() else ROOT / args.glb)
    meta_path = args.meta if args.meta.is_absolute() else (Path.cwd() / args.meta if args.meta.exists() else ROOT / args.meta)
    out_path = args.out if args.out.is_absolute() else (Path.cwd() / args.out)
    if not glb_path.exists():
        die(f"找不到 GLB: {glb_path}（可先等待模型导出，或使用 --glb 指定开发样本）")
    if not meta_path.exists():
        die(f"找不到 metadata: {meta_path}")
    # 只允许写 web/ 内（本 agent 的写入边界）
    try:
        out_resolved = out_path.resolve()
        web_resolved = WEB.resolve()
        if web_resolved not in out_resolved.parents:
            die(f"输出路径必须位于 web/ 目录内: {out_path}")
    except Exception:  # noqa: BLE001
        pass

    glb = glb_path.read_bytes()
    glb_info = inspect_glb(glb)
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        die(f"metadata JSON 解析失败: {exc}")

    template = (WEB / "template.html").read_text(encoding="utf-8")
    css = (WEB / "viewer.css").read_text(encoding="utf-8")
    js = (WEB / "viewer.js").read_text(encoding="utf-8")
    for token, path in VENDOR.items():
        if not path.exists():
            die(f"缺少通用库文件: {path}")
    if "/*__APP_CSS__*/" not in template or "/*__APP_JS__*/" not in template:
        die("模板缺少 APP_CSS / APP_JS 占位")

    # 内联内容不得包含可提前闭合标签的序列
    for name, text in [("viewer.css", css), ("viewer.js", js), ("template.html", template)] + [
        (p.name, p.read_text(encoding="utf-8")) for p in VENDOR.values()
    ]:
        if name != "template.html" and re.search(r"(?i)</script", text):
            die(f"{name} 含有 </script 序列，无法安全内联")

    replacements: dict[str, str] = {}
    replacements["/*__APP_CSS__*/"] = css
    replacements["/*__APP_JS__*/"] = js
    for token, path in VENDOR.items():
        replacements[token] = path.read_text(encoding="utf-8")

    # JSON 内联转义（防止 </script>、HTML 注释等破坏脚本块）
    meta_text = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
    meta_text = meta_text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    replacements["/*__HZ_META_JSON__*/"] = meta_text
    b64 = base64.b64encode(glb).decode("ascii")
    replacements["/*__HZ_GLB_BASE64__*/"] = b64

    html = template
    for token, content in replacements.items():
        count = html.count(token)
        if count != 1:
            die(f"模板占位 {token} 期望出现 1 次，实际 {count} 次")
        html = html.replace(token, content, 1)

    leftover = re.findall(r"/\*__[A-Z0-9_]+__\*/", html)
    if leftover:
        die("仍有未替换占位: " + ", ".join(sorted(set(leftover))))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    out_bytes = out_path.read_bytes()

    summary = {
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "output": str(out_path),
        "output_bytes": len(out_bytes),
        "output_sha256": hashlib.sha256(out_bytes).hexdigest(),
        "glb_source": str(glb_path),
        "glb_bytes": len(glb),
        "glb_info": glb_info,
        "meta_source": str(meta_path),
        "meta_buildings": len(meta.get("buildings", []) or []) if isinstance(meta.get("buildings"), list) else None,
        "meta_views": len(meta.get("views", []) or []) if isinstance(meta.get("views"), list) else None,
        "inlined": {
            "template_bytes": len(template.encode("utf-8")),
            "css_bytes": len(css.encode("utf-8")),
            "app_js_bytes": len(js.encode("utf-8")),
            "vendor_bytes": {p.name: p.stat().st_size for p in VENDOR.values()},
            "meta_json_bytes": len(meta_text.encode("utf-8")),
            "glb_base64_bytes": len(b64),
        },
    }
    report_path = out_path.parent / "build_report.json"
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not args.quiet:
        gb = glb_info
        print("[build_viewer] OK")
        print(f"  output : {out_path}  ({len(out_bytes)/1024/1024:.2f} MB, {len(out_bytes):,} bytes)")
        print(f"  sha256 : {summary['output_sha256'][:16]}…")
        print(f"  glb    : {len(glb):,} bytes | nodes={gb['nodes']} meshes={gb['meshes']} materials={gb['materials']} bin={gb['bin_bytes']:,}")
        print(f"  glb root: {gb['scene_root_names']} -> {gb['scene_root_children']}")
        if gb["extensions_required"]:
            print(f"  extensionsRequired: {gb['extensions_required']}")
        print(f"  meta   : buildings={summary['meta_buildings']} views={summary['meta_views']} ({meta_path})")
        print(f"  report : {report_path}")


if __name__ == "__main__":
    main()
