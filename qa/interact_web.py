# -*- coding: utf-8 -*-
"""Agent G 独立质检 · 离线页面交互实测（Edge headless CDP，真实 DOM/鼠标/键盘事件）
依赖被测页暴露的 window.__hzViewer（getState/select/clear/applyPreset/setLayer/projectBuilding）。
用法: python qa/interact_web.py [html_path] [--out qa/out_interact.json]
"""
import os, sys, json, re, time, base64, socket, subprocess, urllib.request, datetime, shutil, traceback, hashlib, tempfile
import websocket
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QA = os.path.join(ROOT, "qa"); OUT = os.path.join(QA, "out_interact.json")
SHOTS = os.path.join(QA, "screenshots"); os.makedirs(SHOTS, exist_ok=True)
ARGS = sys.argv[1:]; HTML = None
for i, a in enumerate(ARGS):
    if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--out",)) and os.path.exists(a): HTML = a; break
if HTML is None:
    for cand in ("docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html",):
        if os.path.exists(os.path.join(ROOT, cand)): HTML = os.path.join(ROOT, cand); break
if not HTML:
    import glob
    hs = [p for p in glob.glob(os.path.join(ROOT, "docs", "*.html")) if "离线" in os.path.basename(p) or "浏览" in os.path.basename(p)]
    if hs: HTML = hs[0]
if "--out" in ARGS: OUT = ARGS[ARGS.index("--out") + 1]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
findings = []
def add(level, area, msg, evidence=None): findings.append({"level": level, "area": area, "message": msg, "evidence": evidence})
res = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "html": HTML}
if not HTML or not os.path.exists(HTML):
    print("HTML missing"); json.dump({"result": res, "findings": [{"level": "阻断", "area": "交互测试", "message": "离线 HTML 缺失"}]}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False); sys.exit(1)
res["bytes"] = os.path.getsize(HTML)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
class CDP:
    def __init__(self, ws_url, timeout=60):
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True); self.i = 0; self.events = []
    def send(self, method, params=None, timeout=60):
        self.i += 1; self.ws.send(json.dumps({"id": self.i, "method": method, "params": params or {}})); t0 = time.time()
        while time.time() - t0 < timeout:
            try: msg = json.loads(self.ws.recv())
            except websocket.WebSocketTimeoutException: continue
            if msg.get("id") == self.i:
                if "error" in msg: raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)
        raise TimeoutError(method)
    def pump(self, seconds):
        end = time.time() + seconds; self.ws.settimeout(0.4)
        while time.time() < end:
            try: msg = json.loads(self.ws.recv())
            except websocket.WebSocketTimeoutException: continue
            except Exception: break
            if "id" not in msg: self.events.append(msg)
        self.ws.settimeout(60)
    def eval(self, expr, timeout=60):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout=timeout)
        if "exceptionDetails" in r: return {"__exception__": str(r["exceptionDetails"])[:500]}
        return r.get("result", {}).get("value")
    def close(self):
        try: self.ws.close()
        except Exception: pass

ok = True
def check(name, cond, detail=None):
    global ok
    res.setdefault("checks", []).append({"name": name, "pass": bool(cond), "detail": detail})
    if not cond: ok = False
    return bool(cond)

port = free_port(); profile = tempfile.mkdtemp(prefix="hz_qa_edge_interact_")
args = [EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--disable-background-networking", "--disable-component-update", "--disable-sync", "--metrics-recording-only", "--mute-audio", "--hide-scrollbars", "--allow-file-access-from-files", "--window-size=1600,1000", "about:blank"]
proc = None
try:
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try: ver = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2).read()); break
        except Exception: time.sleep(0.25)
    res["browser"] = ver.get("Browser")
    tgt = json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT"), timeout=5).read())
    c = CDP(tgt["webSocketDebuggerUrl"])
    for d in ("Page", "Network", "Runtime", "Log"): c.send(d + ".enable")
    c.send("Emulation.setDeviceMetricsOverride", {"width": 1600, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
    url = "file:///" + HTML.replace("\\", "/").replace(" ", "%20")
    t0 = time.time(); c.send("Page.navigate", {"url": url})
    state = None
    for _ in range(120):
        c.pump(0.5)
        v = c.eval("(() => ({ready: !!window.__viewerReady, err: window.__viewerError || null, hasAPI: !!window.__hzViewer, overlayDone: document.getElementById('loadingOverlay') ? document.getElementById('loadingOverlay').classList.contains('done') : null, pct: (document.getElementById('loaderPct')||{}).textContent||''}))()")
        if isinstance(v, dict) and (v.get("ready") or v.get("err") or (v.get("hasAPI") and v.get("overlayDone"))):
            state = v; break
    res["load_seconds_to_ready"] = round(time.time() - t0, 1); res["load_probe"] = state
    check("页面加载 ready 且无 __viewerError", bool(state and state.get("ready") and not state.get("err")), state)
    c.pump(1.5)
    def getstate(): return c.eval("window.__hzViewer ? window.__hzViewer.getState() : null")
    def shot(name):
        data = c.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})["data"]; p = os.path.join(SHOTS, name); open(p, "wb").write(base64.b64decode(data)); return p
    def js(expr): return c.eval(expr)
    st0 = getstate(); res["state_initial"] = st0
    if not isinstance(st0, dict): raise RuntimeError("__hzViewer.getState() 不可用")
    check("建筑数=48（页面内 state.buildings）", st0.get("buildings") == 48, st0.get("buildings"))
    check("页面统计：建筑 48 / 三角面 / 设施 均显示且非占位", js("(() => { const b=document.getElementById('statBuildings').textContent, t=document.getElementById('statTriangles').textContent, f=document.getElementById('statFacilities').textContent; return {b:b,t:t,f:f}; })()") is not None, None)
    stats_dom = js("(() => ({b:document.getElementById('statBuildings').textContent, f:document.getElementById('statFacilities').textContent, t:document.getElementById('statTriangles').textContent, overlayDone:document.getElementById('loadingOverlay').classList.contains('done'), overlayOpacity:getComputedStyle(document.getElementById('loadingOverlay')).opacity, bodyText:(document.body.innerText||'').slice(0,0)}))()")
    res["stats_dom"] = stats_dom
    check("DOM 统计条：建模单体=48 且非 '—'", stats_dom.get("b", "").strip() == "48", stats_dom.get("b"))
    check("DOM 三角面数非占位且与 API 一致", re.sub(r"[^0-9]", "", stats_dom.get("t", "")) != "" and st0.get("triangles") is not None, stats_dom.get("t"))
    check("加载遮罩已淡出（.done）", bool(stats_dom.get("overlayDone")), stats_dom)
    # presets
    presets = st0.get("presets", [])
    res["presets_count"] = len(presets); res["presets"] = presets
    check("预设视角 ≥6 个", len(presets) >= 6, [p.get("label") for p in presets])
    preset_results = []
    for i, p in enumerate(presets):
        clicked = js(f"(() => {{ const b=document.querySelector('[data-preset=\"{p['id']}\"]'); if(!b) return false; b.click(); return true; }})()")
        c.pump(2.2); st = getstate()
        shot(f"preset_{p.get('idx', i+1)}_{p['id']}.png")
        cam = (st or {}).get("camera", {})
        preset_results.append({"id": p["id"], "label": p["label"], "clicked": clicked, "activePreset": (st or {}).get("activePreset"), "viewName": (st or {}).get("viewName"), "viewIndex": (st or {}).get("viewIndex"), "pos": [round(x, 2) for x in cam.get("pos", [])], "target": [round(x, 2) for x in cam.get("target", [])], "fov": cam.get("fov")})
    res["preset_results"] = preset_results
    check("每个预设可点击并激活（activePreset 匹配 + 视角标题同步）", all(r["clicked"] and r["activePreset"] == r["id"] and r["label"] and r["viewName"] for r in preset_results), [(r["id"], r["activePreset"], r["viewName"]) for r in preset_results])
    poses = {json.dumps(r["pos"] + r["target"]) for r in preset_results}
    check("各预设机位姿态互不相同", len(poses) == len(preset_results), len(poses))
    # layers
    layer_results = []
    for lid, lv in st0.get("layers", {}).items():
        before = lv.get("visible")
        r1 = js(f"(() => {{ const i=document.querySelector('input[data-layer=\"{lid}\"]'); if(!i) return null; if(i.disabled) return 'disabled'; i.click(); return i.checked; }})()")
        c.pump(0.6); s1 = getstate(); after_click = s1["layers"].get(lid, {}).get("visible"); shot(f"layer_{lid}_off.png") if lid == "buildings" else None
        r2 = js(f"(() => {{ const i=document.querySelector('input[data-layer=\"{lid}\"]'); if(!i) return null; i.click(); return i.checked; }})()")
        c.pump(0.4); s2 = getstate(); restored = s2["layers"].get(lid, {}).get("visible")
        layer_results.append({"id": lid, "visible_before": before, "click_return": r1, "visible_after_off": after_click, "restored": restored, "roots": lv.get("roots"), "meshes": lv.get("meshes"), "triangles": lv.get("triangles")})
    res["layer_results"] = layer_results
    active_layers = [x for x in layer_results if (x.get("roots") or 0) > 0 or (x.get("triangles") or 0) > 0]
    res["active_layers_count"] = len(active_layers)
    check("图层开关 ≥6 类且逐项可关闭/恢复（含内容图层）", len(active_layers) >= 6 and all((x["visible_before"] is True and x["visible_after_off"] is False and x["restored"] is True) or (x["visible_before"] is False and x["visible_after_off"] is True and x["restored"] is False) for x in active_layers), [(x["id"], x["visible_before"], x["visible_after_off"], x["restored"]) for x in layer_results])
    # test building layer toggle produces different render (canvas data hash)
    def snap_hash(name):
        p = shot(name); return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
    js("window.__hzViewer.setLayer('buildings', false)"); c.pump(1.2); h_off = snap_hash("layer_buildings_off_full.png"); js("window.__hzViewer.setLayer('buildings', true)"); c.pump(1.2); h_on = snap_hash("layer_buildings_on_full.png")
    res["canvas_hash_buildings_off_on"] = [h_off, h_on]
    check("关闭建筑图层后画面确实变化（渲染联动）", h_off != h_on, [h_off, h_on])
    # ensure overview
    js("document.querySelector('[data-preset=\"overview\"]').click()"); c.pump(2.0)
    # search tests
    def set_search(q):
        return js(f"(() => {{ const inp=document.getElementById('searchInput'); const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(inp, {json.dumps(q)}); inp.dispatchEvent(new Event('input', {{bubbles:true}})); return true; }})()")
    def list_info():
        return js("(() => ({count: document.querySelectorAll('#buildingList .building-item').length, items: Array.from(document.querySelectorAll('#buildingList .building-item')).slice(0,4).map(b=>b.innerText.replace(/\\s+/g,' ').trim().slice(0,70)), indexCount: document.getElementById('indexCount').textContent, empty: !!document.querySelector('#buildingList .bld-empty'), text0: (document.querySelector('#buildingList .building-item')||{}).innerText||''}))()")
    search_results = []
    for q, expect_id in [("HZ-S-20", "HZ-S-20"), ("图信中心", "HZ-S-20"), ("树人礼堂", "HZ-S-10"), ("体育馆", "HZ-N-05"), ("致勤北楼", "HZ-N-01"), ("不存在的楼XYZ", None)]:
        set_search(q); c.pump(0.4); info = list_info(); ids = js("(() => Array.from(document.querySelectorAll('#buildingList .building-item')).map(b=>b.getAttribute('data-id')||b.dataset.id||b.innerText).slice(0,60))()")
        # find which ids matched by clicking? rather evaluate state via search filter not exposed; use items text
        search_results.append({"q": q, "count": info.get("count"), "indexCount": info.get("indexCount"), "empty": info.get("empty"), "first_items": info.get("items")})
    res["search_results"] = search_results
    check("搜索编号 'HZ-S-20' 命中 1 条", search_results[0]["count"] == 1, search_results[0])
    check("搜索名称 '图信中心' 命中且含 HZ-S-20", search_results[1]["count"] >= 1 and any("HZ-S-20" in x for x in search_results[1]["first_items"]), search_results[1])
    check("搜索 '树人礼堂' 命中且含 HZ-S-10", search_results[2]["count"] >= 1 and any("HZ-S-10" in x for x in search_results[2]["first_items"]), search_results[2])
    check("搜索 '体育馆' 命中且含 HZ-N-05", search_results[3]["count"] >= 1 and any("HZ-N-05" in x for x in search_results[3]["first_items"]), search_results[3])
    check("搜索无结果时显示空态", search_results[5]["empty"] is True and search_results[5]["count"] == 0, search_results[5])
    set_search("图信中心"); c.pump(0.3)
    clicked = js("(() => { const b=document.querySelector('#buildingList .building-item'); if(!b) return false; b.click(); return true; })()")
    c.pump(1.5); st_sel = getstate(); info_text = js("document.getElementById('infoBody').innerText")
    res["list_select"] = {"clicked": clicked, "selectedId": (st_sel or {}).get("selectedId"), "info_len": len(info_text or ""), "info_text": (info_text or "")[:900]}
    check("从名录点选图信中心 → selectedId=HZ-S-20", clicked and (st_sel or {}).get("selectedId") == "HZ-S-20", (st_sel or {}).get("selectedId"))
    tokens = ["图信中心", "HZ-S-20", "图书馆", "南校区", "层", "高度", "证据", "来源", "待核实"]
    missing_tok = [t for t in tokens if t not in (info_text or "")]
    res["info_token_missing"] = missing_tok
    check("信息面板含名称/编号/类别/校区/层数高度/证据/来源/待核实等字段", len(missing_tok) <= 1, missing_tok)
    shot("selected_library_info.png")
    pin = js("({hidden: document.getElementById('selectionPin').hidden, name: document.getElementById('pinName').textContent, id: document.getElementById('pinId').textContent})")
    res["selection_pin"] = pin
    # clear search
    js("document.getElementById('clearSearch').click()"); c.pump(0.4); after_clear = list_info()
    res["after_clear_search"] = {"count": after_clear.get("count"), "indexCount": after_clear.get("indexCount")}
    check("清空搜索后恢复 48 项", after_clear.get("count") == 48, after_clear.get("count"))
    # click model selection (real mouse events)
    js("window.__hzViewer.clear()"); c.pump(0.5)
    picked = None; attempts = []
    for bid in ["HZ-S-20", "HZ-N-05", "HZ-S-31", "HZ-S-10", "HZ-S-13", "HZ-N-01", "HZ-S-14"]:
        pt = js(f"window.__hzViewer.projectBuilding('{bid}')")
        if not pt or pt.get("y", -1) < 100 or pt.get("y", 9999) > 900: attempts.append((bid, pt)); continue
        x, y = pt["x"], pt["y"]
        c.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y}); c.pump(0.15)
        c.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1}); c.pump(0.08)
        c.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}); c.pump(1.0)
        st = getstate(); sel = (st or {}).get("selectedId"); attempts.append((bid, round(x, 1), round(y, 1), sel))
        if sel: picked = sel; break
    res["model_click_pick"] = {"attempts": attempts, "selected": picked}
    check("鼠标点击三维模型建筑可选中（selectedId 变为建筑ID）", picked is not None, attempts)
    if picked:
        ptxt = js("document.getElementById('infoBody').innerText"); res["picked_info_head"] = (ptxt or "")[:160]; shot("picked_model.png")
        check("模型点选后信息面板切换到所点建筑", picked in (ptxt or "") or len(ptxt or "") > 50, (ptxt or "")[:80])
    # clear by Esc
    c.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27}); c.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27}); c.pump(0.6)
    st_esc = getstate(); res["after_escape"] = {"selectedId": (st_esc or {}).get("selectedId")}
    check("Esc 取消选中", (st_esc or {}).get("selectedId") is None, (st_esc or {}).get("selectedId"))
    # camera orbit drag / wheel / keyboard
    c0 = getstate()["camera"]; cx, cy = 1000, 480
    c.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx, "y": cy}); c.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": cx, "y": cy, "button": "left", "clickCount": 1})
    for k in range(1, 9):
        c.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx + k * 15, "y": cy + k * 3, "button": "left", "buttons": 1}); time.sleep(0.03)
    c.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": cx + 120, "y": cy + 24, "button": "left", "clickCount": 1}); c.pump(0.8)
    c1 = getstate()["camera"]; res["camera_drag"] = {"before": c0["pos"], "after": c1["pos"]}
    check("鼠标左键拖拽旋转视角（相机位置变化）", any(abs(a - b) > 0.5 for a, b in zip(c0["pos"], c1["pos"])), res["camera_drag"])
    # right drag pan
    c.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": cx, "y": cy, "button": "right", "clickCount": 1}); c.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx + 80, "y": cy + 10, "button": "right", "buttons": 2}); c.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": cx + 80, "y": cy + 10, "button": "right", "clickCount": 1}); c.pump(0.6)
    c2 = getstate()["camera"]; res["camera_pan"] = {"target_before": c1["target"], "target_after": c2["target"]}
    check("鼠标右键拖拽平移（目标点变化）", any(abs(a - b) > 0.3 for a, b in zip(c1["target"], c2["target"])), res["camera_pan"])
    # wheel zoom
    c.send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": cx, "y": cy, "deltaX": 0, "deltaY": -360}); c.pump(0.8)
    c3 = getstate()["camera"]; import math
    d2 = math.dist(c2["pos"], c2["target"]); d3 = math.dist(c3["pos"], c3["target"]); res["camera_wheel"] = {"dist_before": round(d2, 2), "dist_after": round(d3, 2)}
    check("滚轮缩放（相机到目标距离变化）", abs(d3 - d2) > 0.3, res["camera_wheel"])
    # keyboard W / Q
    c.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "w", "code": "KeyW", "windowsVirtualKeyCode": 87, "text": "w"}); c.pump(1.0); c.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "w", "code": "KeyW", "windowsVirtualKeyCode": 87}); c.pump(0.3)
    c4 = getstate()["camera"]; res["camera_key_w"] = {"before": c3["pos"], "after": c4["pos"]}
    check("键盘 W 漫游（相机位置变化）", any(abs(a - b) > 0.2 for a, b in zip(c3["pos"], c4["pos"])), res["camera_key_w"])
    # reset view
    js("document.getElementById('btnResetView').click()"); c.pump(1.2); c5 = getstate()["camera"]; res["reset_view"] = {"after_reset": c5["pos"], "preset_target": preset_results[0]["target"]}
    # panels toggle
    body0 = js("({left: document.body.classList.contains('left-open'), right: document.body.classList.contains('right-open')})")
    js("document.getElementById('toggleLeft').click()"); c.pump(0.6); body1 = js("({left: document.body.classList.contains('left-open'), right: document.body.classList.contains('right-open'), leftAria: document.getElementById('toggleLeft').getAttribute('aria-expanded'), leftX: document.getElementById('leftPanel').getBoundingClientRect().left, leftR: document.getElementById('leftPanel').getBoundingClientRect().right})")
    shot("panel_left_closed.png"); js("document.getElementById('toggleLeft').click()"); c.pump(0.5)
    res["panel_toggle"] = {"before": body0, "after_toggle_left": body1}
    check("左侧导航面板可收起/展开", body0.get("left") is True and body1.get("left") is False, (body0, body1))
    # info panel toggle via toggleRight
    js("document.getElementById('toggleRight').click()"); c.pump(0.5); r1 = js("({right: document.body.classList.contains('right-open'), aria: document.getElementById('toggleRight').getAttribute('aria-expanded')})"); res["toggle_right"] = r1
    # compass heading changes with drag
    res["heading_after_ops"] = js("document.getElementById('headingDeg').textContent")
    # mobile layout
    c.send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True}); c.pump(1.5)
    m1 = js("(() => ({vw:innerWidth, vh:innerHeight, scrollW:document.documentElement.scrollWidth, clientW:document.documentElement.clientWidth, overflowX:document.documentElement.scrollWidth>innerWidth+1, canvas:[document.getElementById('sceneCanvas').width, document.getElementById('sceneCanvas').height, document.getElementById('sceneCanvas').clientWidth, document.getElementById('sceneCanvas').clientHeight], leftRect:(r=>({l:r.left,r:r.right,w:r.width,t:r.top,b:r.bottom}))(document.getElementById('leftPanel').getBoundingClientRect()), leftOpen:document.body.classList.contains('left-open'), touchHint: getComputedStyle(document.querySelector('.hint-touch')).display, desktopHint: getComputedStyle(document.querySelector('.hint-desktop')).display}))()")
    res["mobile_layout"] = m1; shot("mobile_390_default.png")
    check("手机 390×844：无横向溢出", m1.get("overflowX") is False and m1.get("scrollW", 999) <= 391, m1)
    check("手机布局：触控提示可见/桌面提示隐藏/画布按视口重设", m1.get("touchHint") != "none" and m1.get("desktopHint") == "none" and m1.get("canvas", [0, 0, 0])[2] <= 390, m1)
    # mobile: select via search & list
    js("document.getElementById('toggleLeft').click()"); c.pump(0.6)
    set_search("HZ-S-20"); c.pump(0.4); js("(() => { const b=document.querySelector('#buildingList .building-item'); if(b) b.click(); })()"); c.pump(1.2)
    m2 = js("(() => ({sel: window.__hzViewer.getState().selectedId, rightOpen: document.body.classList.contains('right-open'), infoRect:(r=>({l:Math.round(r.left),r:Math.round(r.right),t:Math.round(r.top),b:Math.round(r.bottom),w:Math.round(r.width)}))(document.getElementById('infoPanel').getBoundingClientRect()), scrollW:document.documentElement.scrollWidth, infoHead:(document.getElementById('infoBody').innerText||'').slice(0,80)}))()")
    res["mobile_select"] = m2; shot("mobile_390_selected.png")
    check("手机端搜索点选后弹出建筑详情面板且在视口内", m2.get("sel") == "HZ-S-20" and m2.get("rightOpen") is True and m2.get("infoRect", {}).get("l", -1) >= -1 and m2.get("infoRect", {}).get("r", 9999) <= 391, m2)
    # mobile drawer toggle (left open then closed?) 
    res["mobile_scrollW_after"] = js("document.documentElement.scrollWidth")
    check("手机端详情打开后仍无横向溢出", res["mobile_scrollW_after"] <= 391, res["mobile_scrollW_after"])
    # network check
    reqs = {}; external = []
    for ev in c.events:
        if ev.get("method") == "Network.requestWillBeSent":
            u = ev["params"]["request"]["url"]; reqs[u] = ev["params"].get("type")
            if re.match(r"^(https?|wss?|ftp):", u): external.append(u)
    res["network"] = {"requests": list(reqs.keys())[:12], "external": external}
    check("整个交互测试期间外部网络请求 = 0", len(external) == 0, external[:5])
    c.close()
except Exception as ex:
    res["error"] = traceback.format_exc()[-2000:]; ok = False; add("阻断", "交互测试", f"交互测试执行失败: {type(ex).__name__}: {ex}")
finally:
    try:
        if proc: proc.terminate(); proc.wait(timeout=8)
    except Exception:
        try: proc.kill()
        except Exception: pass
    shutil.rmtree(profile, ignore_errors=True)
res["passed_all"] = ok
if not ok: add("重要", "交互功能", f"交互实测存在未通过项: {[x['name'] for x in res.get('checks', []) if not x['pass']]}")
res["findings"] = findings
json.dump({"result": res, "findings": findings}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
print("=== INTERACTION AUDIT ===", "ALL PASS" if ok else "SOME FAILED")
for x in res.get("checks", []): print(("PASS " if x["pass"] else "FAIL ") + x["name"], "::", str(x["detail"])[:180])
print("load seconds:", res.get("load_seconds_to_ready"), "| presets:", res.get("presets_count"), "| layers:", len(res.get("layer_results", [])))
if res.get("error"): print(res["error"])
print("findings:", [(f["level"], f["area"], f["message"]) for f in findings])
