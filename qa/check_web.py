# -*- coding: utf-8 -*-
"""Agent G 独立质检 · 离线单文件 HTML 审查：静态扫描 + Edge headless CDP 实测
用法: python qa/check_web.py [html_path] [--out qa/out_web.json] [--shots qa/shots] [--settle 12]
只读被测页面，只写 qa/。
"""
import os, sys, json, re, time, base64, socket, subprocess, urllib.request, urllib.parse, datetime, shutil, collections, traceback, tempfile
import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa")
ARGS = sys.argv[1:]
HTML = None
for a in ARGS:
    if not a.startswith("--") and ARGS[ARGS.index(a) - 1] not in ("--out", "--shots", "--settle", "--profile") and os.path.exists(a): HTML = a; break
if HTML is None:
    for cand in ("docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html", "web/hz_campus_viewer.html", "web/index.html"):
        if os.path.exists(os.path.join(ROOT, cand)): HTML = os.path.join(ROOT, cand); break
OUT = os.path.join(QA, "out_web.json")
if "--out" in ARGS: OUT = ARGS[ARGS.index("--out") + 1]
SHOTS = os.path.join(QA, "screenshots")
if "--shots" in ARGS: SHOTS = ARGS[ARGS.index("--shots") + 1]
SETTLE = float(ARGS[ARGS.index("--settle") + 1]) if "--settle" in ARGS else 12.0
os.makedirs(SHOTS, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

findings = []
def add(level, area, msg, evidence=None):
    findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})
res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "html": HTML}

if not HTML or not os.path.exists(HTML):
    res["exists"] = False
    add("阻断", "离线HTML", "未找到离线 HTML")
    json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("HTML missing"); sys.exit(1)

res["exists"] = True; res["bytes"] = os.path.getsize(HTML); res["filename"] = os.path.basename(HTML)
raw = open(HTML, "rb").read()
txt = raw.decode("utf-8", errors="replace")

# ---------------- static scan ----------------
S = {}
S["doctype"] = txt.lstrip()[:15].lower().startswith("<!doctype html")
S["title"] = (re.search(r"<title[^>]*>(.*?)</title>", txt, re.S) or [None, ""])[1].strip()[:200]
# external resource-bearing tags
tag_pat = re.compile(r"<(script|link|img|iframe|source|video|audio|embed|object)\b([^>]*)>", re.I)
ext_tags = []; local_refs = []; inline_scripts = 0; src_scripts = 0
for m in tag_pat.finditer(txt):
    tag, attrs = m.group(1).lower(), m.group(2)
    am = re.search(r"\b(src|href|data)\s*=\s*[\"']([^\"']+)[\"']", attrs, re.I)
    if not am: continue
    val = am.group(2).strip()
    if val.startswith(("data:", "blob:", "#")): continue
    if re.match(r"^(https?:)?//", val, re.I): ext_tags.append((tag, val[:160]))
    else: local_refs.append((tag, val[:160]))
S["external_tag_refs"] = ext_tags; S["local_tag_refs_count"] = len(local_refs); S["local_tag_refs_sample"] = local_refs[:12]
scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", txt, re.S | re.I)
S["script_blocks"] = len(scripts)
inline_js = []
for attrs, body in scripts:
    if re.search(r"\bsrc\s*=", attrs): src_scripts += 1
    else:
        inline_scripts += 1; inline_js.append(body)
S["inline_scripts"] = inline_scripts; S["src_scripts"] = src_scripts
S["inline_js_bytes"] = sum(len(b) for b in inline_js)
# inline css url()
css_urls = re.findall(r"url\(\s*[\"']?([^)\"']+)[\"']?\s*\)", txt[:min(len(txt), 20_000_000)])
css_ext = [u[:120] for u in css_urls if re.match(r"^(https?:)?//", u.strip())]
S["css_external_url_count"] = len(css_ext); S["css_external_urls_sample"] = css_ext[:8]
# inline data assets
S["data_uri_count"] = len(re.findall(r"data:[a-z]+/[a-zA-Z0-9.+-]+;base64,", txt))
S["long_base64_blocks"] = [len(x) for x in re.findall(r"data:[a-zA-Z0-9.+/-]+;base64,([A-Za-z0-9+/=]{100000,})", txt)][:8]
# JS network APIs / external URLs in all scripts (counts only)
alljs = "\n".join(inline_js)
for pat_name, pat in [("https_url_literals", r"https?://[^\s\"'<>)]+"), ("fetch_call", r"\bfetch\s*\("), ("XMLHttpRequest", r"XMLHttpRequest"), ("WebSocket", r"\bWebSocket\b"), ("sendBeacon", r"sendBeacon"), ("EventSource", r"EventSource"), ("importScripts", r"importScripts"), ("document_write", r"document\.write"), ("eval_call", r"\beval\s*\("), ("new_Function", r"new\s+Function\s*\(")]:
    hits = re.findall(pat, alljs)
    if pat_name == "https_url_literals":
        S["js_https_url_literal_count"] = len(hits); S["js_https_url_domains"] = dict(collections.Counter(re.sub(r"https?://([^/]+).*", r"\1", h) for h in hits).most_common(15))
    else: S[pat_name + "_count"] = len(hits)
# actual executable fetch/XHR in app script (approximate: exclude known library minified region by reporting line contexts)
S["fetch_contexts"] = [alljs[max(0, m.start() - 35):m.start() + 55].replace("\n", " ") for m in list(re.finditer(r"\bfetch\s*\(", alljs))[:6]]
# GLB embedded? magic bytes base64 'Z2xURg' check
S["contains_glb_magic_b64"] = "Z2xURg" in txt
S["contains_gltf_json_hint"] = '"asset"' in txt or "\\\"asset\\\"" in txt
# absolute local machine paths / Yangxunqiao mentions
S["abs_windows_paths_in_html"] = sorted(set(re.findall(r"[A-Za-z]:\\\\[^\s\"'<>]{2,60}", txt)))[:10]
S["abs_windows_paths_in_html_fwd"] = sorted(set(re.findall(r"[A-Za-z]:/[^\s\"'<>]{2,60}", txt)))[:10]
S["yangxunqiao_occurrences"] = {w: txt.count(w) for w in ("杨汛桥", "杨汛", "Yangxun", "贺田", "绍兴") if w in txt}
res["static"] = S
if ext_tags: add("阻断", "离线资源", f"HTML 标签引用外部资源 {len(ext_tags)} 个", ext_tags[:6])
if css_ext: add("阻断", "离线资源", f"CSS url() 引用外部资源 {len(css_ext)}", css_ext[:5])
if local_refs: add("重要", "单文件离线", f"HTML 引用本地相对资源 {len(local_refs)} 个（非单文件自包含）", local_refs[:8])
if not S["doctype"]: add("次要", "HTML", "缺少 <!DOCTYPE html>")

# ---------------- dynamic via CDP ----------------
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class CDP:
    def __init__(self, ws_url, timeout=40):
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True)
        self.i = 0; self.events = []
    def send(self, method, params=None, timeout=40):
        self.i += 1; self.ws.send(json.dumps({"id": self.i, "method": method, "params": params or {}}))
        t0 = time.time()
        while time.time() - t0 < timeout:
            try: msg = json.loads(self.ws.recv())
            except websocket.WebSocketTimeoutException: continue
            if msg.get("id") == self.i:
                if "error" in msg: raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            else: self.events.append(msg)
        raise TimeoutError(method)
    def pump(self, seconds):
        end = time.time() + seconds; self.ws.settimeout(0.5)
        while time.time() < end:
            try: msg = json.loads(self.ws.recv())
            except websocket.WebSocketTimeoutException: continue
            except Exception: break
            if "id" in msg: continue
            self.events.append(msg)
        self.ws.settimeout(40)
    def close(self):
        try: self.ws.close()
        except Exception: pass

D = {"ran": False}
port = free_port()
profile = tempfile.mkdtemp(prefix="hz_qa_edge_web_")
args = [EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--metrics-recording-only", "--mute-audio", "--hide-scrollbars",
        "--allow-file-access-from-files", "--window-size=1600,1000", "about:blank"]
proc = None
try:
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ver = None
    for _ in range(80):
        try:
            ver = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2).read()); break
        except Exception: time.sleep(0.25)
    if not ver: raise RuntimeError("Edge CDP endpoint not ready")
    D["browser"] = ver.get("Browser"); D["protocol"] = ver.get("Protocol-Version"); D["user_agent"] = ver.get("User-Agent")
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")
    tgt = json.loads(urllib.request.urlopen(req, timeout=5).read())
    c = CDP(tgt["webSocketDebuggerUrl"])
    for dom in ("Page", "Network", "Runtime", "Log"): c.send(dom + ".enable")
    c.send("Network.setCacheDisabled", {"cacheDisabled": True})
    c.send("Emulation.setDeviceMetricsOverride", {"width": 1600, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
    url = "file:///" + HTML.replace("\\", "/").replace(" ", "%20")
    c.send("Page.navigate", {"url": url})
    c.pump(SETTLE)
    def evaljs(expr, timeout=30):
        r = c.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout=timeout)
        if "exceptionDetails" in r: return {"__exception__": str(r["exceptionDetails"])[:400]}
        return r.get("result", {}).get("value")
    time.sleep(1.0); c.pump(0.6)
    # collect network events
    reqs = {}; fails = []; resources = []
    for ev in c.events:
        m = ev.get("method"); p = ev.get("params", {})
        if m == "Network.requestWillBeSent":
            r = p["request"]; reqs[p["requestId"]] = {"url": r["url"], "type": p.get("type"), "method": r.get("method")}
        elif m == "Network.loadingFailed":
            fails.append({"id": p.get("requestId"), "err": p.get("errorText"), "type": p.get("type"), "url": reqs.get(p.get("requestId"), {}).get("url"), "canceled": p.get("canceled")})
    allreq = list(reqs.values())
    def scheme(u):
        mm = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", u); return mm.group(1).lower() if mm else "?"
    by_scheme = collections.Counter(scheme(r["url"]) for r in allreq)
    external = [r for r in allreq if scheme(r["url"]) in ("http", "https", "ws", "wss", "ftp")]
    D["requests_total"] = len(allreq); D["requests_by_scheme"] = dict(by_scheme); D["external_network_requests"] = len(external); D["external_request_samples"] = external[:15]
    D["file_requests"] = [r["url"] for r in allreq if scheme(r["url"]) == "file"][:20]; D["data_or_blob_requests"] = by_scheme.get("data", 0) + by_scheme.get("blob", 0)
    D["loading_failed"] = fails[:15]; D["loading_failed_count"] = len(fails)
    # console / exceptions
    console = []; excs = []
    for ev in c.events:
        m = ev.get("method"); p = ev.get("params", {})
        if m == "Runtime.consoleAPICalled":
            try: txtc = " ".join(str(a.get("value", a.get("description", "")))[:300] for a in p.get("args", []))
            except Exception: txtc = ""
            console.append({"type": p.get("type"), "text": txtc[:400]})
        elif m == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails", {}); excs.append((d.get("text", "") + " " + str((d.get("exception") or {}).get("description", "")))[:500])
        elif m == "Log.entryAdded":
            e = p.get("entry", {})
            if e.get("level") in ("error", "warning"): console.append({"type": "log_" + e.get("level"), "text": (e.get("text", "") + " " + str(e.get("url", "")))[:400]})
    D["console_errors"] = [x for x in console if x["type"] in ("error", "assert", "log_error")][:12]; D["console_warning_count"] = sum(1 for x in console if "warning" in x["type"] or x["type"] == "log_warning"); D["console_total"] = len(console)
    D["exceptions"] = excs[:10]
    # generic page probe
    probe_js = r"""
    (() => {
      const out = {};
      out.title = document.title; out.url = location.href;
      out.readyState = document.readyState;
      out.viewport = [innerWidth, innerHeight];
      out.canvases = Array.from(document.querySelectorAll('canvas')).map(c => ({w:c.width,h:c.height,cw:c.clientWidth,ch:c.clientHeight,id:c.id,cls:c.className}));
      out.buttons = Array.from(document.querySelectorAll('button')).slice(0,80).map(b => (b.innerText||b.textContent||'').trim().slice(0,30));
      out.inputs = Array.from(document.querySelectorAll('input,select')).slice(0,20).map(i => ({tag:i.tagName,type:i.type||'',id:i.id,placeholder:i.placeholder||''}));
      out.bodyTextLen = (document.body.innerText||'').length;
      out.bodyTextHead = (document.body.innerText||'').slice(0,1200);
      out.globals = Object.keys(window).filter(k => /^(HZ|hz|APP|app|VIEW|view|CAMPUS|campus|__)/.test(k)).slice(0,40);
      out.localStorageKeys = (()=>{try{return Object.keys(localStorage)}catch(e){return []}})();
      return out;
    })()
    """
    D["page"] = evaljs(probe_js)
    # screenshot desktop
    shot1 = c.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})["data"]
    p1 = os.path.join(SHOTS, "web_desktop_1600x1000.png"); open(p1, "wb").write(base64.b64decode(shot1)); D["screenshot_desktop"] = p1
    # mobile emulation
    c.send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
    c.pump(2.0)
    mx = evaljs("(() => ({vw:innerWidth,vh:innerHeight,scrollW:document.documentElement.scrollWidth,clientW:document.documentElement.clientWidth,scrollH:document.documentElement.scrollHeight,bodyW:document.body.getBoundingClientRect().width,overflowX:document.documentElement.scrollWidth>innerWidth+1,cw:Array.from(document.querySelectorAll('canvas')).map(c=>[c.width,c.height,c.clientWidth,c.clientHeight])}))()")
    D["mobile_layout"] = mx
    shot2 = c.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})["data"]
    p2 = os.path.join(SHOTS, "web_mobile_390x844.png"); open(p2, "wb").write(base64.b64decode(shot2)); D["screenshot_mobile"] = p2
    D["ran"] = True
    c.close()
except Exception as ex:
    D["error"] = traceback.format_exc()[-1800:]
    add("重要", "离线HTML动态测试", f"CDP 测试失败: {type(ex).__name__}: {ex}")
finally:
    try:
        if proc: proc.terminate(); proc.wait(timeout=8)
    except Exception:
        try: proc.kill()
        except Exception: pass
    shutil.rmtree(profile, ignore_errors=True)

res["dynamic"] = D
if D.get("ran"):
    if D["external_network_requests"] > 0: add("阻断", "离线网络", f"离线页面运行时发出外部网络请求 {D['external_network_requests']} 个", D["external_request_samples"][:8])
    if D["requests_by_scheme"].get("file", 0) > 1: add("次要", "单文件自包含", f"运行时除页面本身外还加载了 {D['requests_by_scheme'].get('file',0)-1} 个本地文件", D["file_requests"][:8])
    if D["loading_failed_count"]: add("重要", "离线资源", f"运行时资源加载失败 {D['loading_failed_count']} 项", D["loading_failed"][:6])
    if D["exceptions"]: add("阻断", "页面脚本", f"页面运行抛出未捕获异常 {len(D['exceptions'])} 个", D["exceptions"][:4])
    if D["console_errors"]: add("重要", "页面控制台", f"控制台 error {len(D['console_errors'])} 条", D["console_errors"][:4])
    canv = (D.get("page") or {}).get("canvases", [])
    if not canv: add("阻断", "页面渲染", "页面未创建 canvas，3D 视图可能未初始化")
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== WEB AUDIT ===", HTML)
print("static:", json.dumps({k: v for k, v in res.get("static", {}).items() if k not in ("bodyTextHead",)}, ensure_ascii=False)[:1800])
if D.get("ran"):
    print("browser:", D.get("browser"), "| requests:", D.get("requests_total"), D.get("requests_by_scheme"), "| external:", D.get("external_network_requests"), "| failed:", D.get("loading_failed_count"))
    print("exceptions:", D.get("exceptions")[:3])
    print("console errors:", D.get("console_errors")[:4])
    print("page:", json.dumps(D.get("page"), ensure_ascii=False)[:1200])
    print("mobile:", D.get("mobile_layout"))
else:
    print("dynamic error:", D.get("error"))
print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
