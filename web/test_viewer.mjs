#!/usr/bin/env node
/**
 * test_viewer.mjs — 用本机 Edge (headless, CDP) 以 file:// 实测离线单页。
 * 零 npm 依赖：内置 fetch / WebSocket (Node 22+；本机 Node 24)。
 * 用法：
 *   node web/test_viewer.mjs --html web/hz_campus_viewer.html
 * 输出：web/_test_desktop.png、web/_test_mobile.png、_test_desktop_selected.png、_test_mobile_menu.png、_test_mobile_detail.png、_test_report.json
 */
import { spawn } from 'node:child_process';
import net from 'node:net';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const WEB = path.dirname(__filename);
const ROOT = path.dirname(WEB);
const args = process.argv.slice(2);
function arg(name, dflt) { const i = args.indexOf('--' + name); return i >= 0 && args[i + 1] ? args[i + 1] : dflt; }
const HTML_PATH = path.resolve(arg('html', fs.existsSync(path.join(WEB, 'hz_campus_viewer.html')) ? path.join(WEB, 'hz_campus_viewer.html') : path.join(WEB, '_dev', 'preview.html')));
const OUT_DIR = path.resolve(arg('outdir', WEB));
const EDGE_CANDIDATES = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
];
const EDGE = EDGE_CANDIDATES.find(p => fs.existsSync(p));
if (!EDGE) { console.error('未找到 Microsoft Edge'); process.exit(2); }
if (!fs.existsSync(HTML_PATH)) { console.error('找不到待测 HTML: ' + HTML_PATH); process.exit(2); }
fs.mkdirSync(OUT_DIR, { recursive: true });

const report = { html: HTML_PATH, started_at: new Date().toISOString(), tests: [], errors: [], requests: [], console: [], screenshots: [] };
let assertions = 0, failed = 0;
function check(name, cond, detail) {
  assertions++;
  if (cond) report.tests.push({ name, pass: true, detail: detail === undefined ? '' : detail });
  else { failed++; report.tests.push({ name, pass: false, detail: detail === undefined ? '' : detail }); console.error('  ✗ ' + name + (detail !== undefined ? ' :: ' + JSON.stringify(detail) : '')); }
  if (cond) console.log('  ✓ ' + name + (detail !== undefined && (typeof detail === 'string' || typeof detail === 'number' || typeof detail === 'boolean') ? ' :: ' + detail : ''));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => { const p = srv.address().port; srv.close(() => resolve(p)); });
  });
}

class CDP {
  constructor(wsUrl) {
    this.wsUrl = wsUrl; this.id = 0; this.pending = new Map(); this.handlers = new Map(); this.ws = null;
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((res, rej) => { this.ws.addEventListener('open', res, { once: true }); this.ws.addEventListener('error', rej, { once: true }); });
    this.ws.addEventListener('message', ev => {
      let m; try { m = JSON.parse(ev.data); } catch { return; }
      if (m.id && this.pending.has(m.id)) {
        const { resolve, reject, timer, method } = this.pending.get(m.id); clearTimeout(timer); this.pending.delete(m.id);
        if (m.error) reject(new Error(method + ': ' + (m.error.message || JSON.stringify(m.error)))); else resolve(m.result);
      } else if (m.method) {
        const hs = this.handlers.get(m.method); if (hs) for (const h of hs) { try { h(m.params); } catch (e) { console.error('handler error', e); } }
      }
    });
  }
  on(method, fn) { if (!this.handlers.has(method)) this.handlers.set(method, []); this.handlers.get(method).push(fn); }
  send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++this.id;
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error('CDP timeout: ' + method)); }, 45000);
      this.pending.set(id, { resolve, reject, timer, method });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async eval(expression) {
    const r = await this.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('JS exception: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  }
  close() { try { this.ws.close(); } catch {} }
}

async function main() {
  const port = await freePort();
  const profile = path.join(os.tmpdir(), 'hz_viewer_edge_' + Date.now());
  fs.mkdirSync(profile, { recursive: true });
  const edgeArgs = [
    '--headless=new', '--remote-debugging-port=' + port, '--user-data-dir=' + profile,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking',
    '--disable-component-update', '--disable-sync', '--disable-default-apps', '--disable-features=Translate,MediaRouter,OptimizationHints',
    '--metrics-recording-only', '--mute-audio', '--hide-scrollbars', '--window-size=1440,900', '--force-device-scale-factor=1',
    '--ignore-gpu-blocklist', '--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
    'about:blank'
  ];
  console.log('Launch Edge headless:', EDGE);
  const proc = spawn(EDGE, edgeArgs, { stdio: 'ignore', windowsHide: true });
  let cdp = null;
  try {
    let targets = null;
    for (let i = 0; i < 80; i++) {
      try { const r = await fetch(`http://127.0.0.1:${port}/json/list`); if (r.ok) { targets = await r.json(); if (targets.some(t => t.type === 'page')) break; } } catch {}
      await sleep(250);
    }
    if (!targets) throw new Error('Edge 调试端口未就绪');
    const page = targets.find(t => t.type === 'page');
    cdp = new CDP(page.webSocketDebuggerUrl);
    await cdp.connect();

    cdp.on('Runtime.consoleAPICalled', p => {
      const text = (p.args || []).map(a => a.value !== undefined ? String(a.value) : (a.description || a.type)).join(' ');
      report.console.push({ type: p.type, text });
    });
    cdp.on('Runtime.exceptionThrown', p => {
      const d = p.exceptionDetails || {};
      report.errors.push({ source: 'exception', text: d.exception?.description || d.text || 'unknown', url: d.url, line: d.lineNumber });
    });
    cdp.on('Log.entryAdded', p => {
      const e = p.entry || {};
      if (e.level === 'error') report.errors.push({ source: 'log', text: e.text, url: e.url });
    });
    cdp.on('Network.requestWillBeSent', p => {
      report.requests.push({ url: p.request.url, method: p.request.method, type: p.type || '', resourceType: p.type || '' });
    });
    cdp.on('Network.loadingFailed', p => { report.errors.push({ source: 'network', text: p.errorText + ' ' + (p.requestId || ''), canceled: p.canceled }); });
    cdp.on('Network.responseReceived', p => {
      if (p.response && p.response.status >= 400) report.errors.push({ source: 'http', text: 'HTTP ' + p.response.status + ' ' + p.response.url });
    });

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Log.enable');
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });

    async function setViewport(w, h, mobile, dpr) {
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: dpr, mobile: !!mobile, screenWidth: w, screenHeight: h });
      if (mobile) await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
      else await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: false });
    }
    await setViewport(1440, 900, false, 1);
    const fileUrl = pathToFileURL(HTML_PATH).href;
    console.log('Navigate:', fileUrl);
    await cdp.send('Page.navigate', { url: fileUrl });
    const t0 = Date.now();
    let ready = false, lastErr = null;
    while (Date.now() - t0 < 60000) {
      try {
        const r = await cdp.eval('({ready: !!window.__viewerReady, err: window.__viewerError || null, rs: document.readyState})');
        if (r && r.ready) { ready = true; break; }
        if (r && r.err) { lastErr = r.err; break; }
      } catch (e) { /* navigation in progress */ }
      await sleep(250);
    }
    report.load_ms = Date.now() - t0;
    if (!ready) {
      let domErr = '';
      try { domErr = await cdp.eval('({stage: document.getElementById("loaderStage")?.textContent, code: document.getElementById("loaderErrorCode")?.textContent, body: document.body.innerText.slice(0,500)})'); } catch {}
      throw new Error('页面未就绪: ' + (lastErr || JSON.stringify(domErr)));
    }
    await sleep(1500); // 等布局过渡结束 + 首帧稳定
    check('页面以 file:// 加载就绪', true, 'load ' + report.load_ms + ' ms');

    async function shot(name) {
      const r = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true });
      const fp = path.join(OUT_DIR, name);
      fs.writeFileSync(fp, Buffer.from(r.data, 'base64'));
      report.screenshots.push({ name, path: fp, bytes: fs.statSync(fp).size });
      console.log('  📸 ' + fp + ' (' + (fs.statSync(fp).size / 1024).toFixed(1) + ' KB)');
      return fp;
    }
    const S = () => cdp.eval('window.__hzViewer.getState()');
    const waitUntil = async (expr, timeout = 6000) => {
      const t = Date.now();
      while (Date.now() - t < timeout) {
        try { if (await cdp.eval(expr)) return true; } catch {}
        await sleep(120);
      }
      return false;
    };

    // ---------- 1. 初始状态 / 总览 ----------
    const s0 = await S();
    report.initial_state = s0;
    console.log('Initial state:', JSON.stringify({ buildings: s0.buildings, found: s0.buildingsFound, triangles: s0.triangles, layers: s0.layers, axisFix: s0.axisFix, presets: s0.presets.map(p => p.id + ':' + p.source) }));
    check('建筑单体数读取（demo 为 48）', s0.buildings === 48 && s0.buildingsFound === 48, `${s0.buildingsFound}/${s0.buildings}`);
    check('三角面数 > 0 且为几何实测', s0.triangles > 0, s0.triangles);
    check('初始视角为全校鸟瞰且标记 active', s0.activePreset === 'overview' && s0.viewName === '全校鸟瞰', s0.viewName);
    check('预设视角按钮 8 个', (await cdp.eval('document.querySelectorAll("#presetGrid .preset-btn").length')) === 8);
    const presetLabels = await cdp.eval('Array.from(document.querySelectorAll("#presetGrid .preset-btn .p-label")).map(x=>x.textContent)');
    report.preset_labels = presetLabels;
    for (const label of ['全校鸟瞰', '南校门入口', '教学核心院落', '图信中心近景', '北校区体育区', '西区生活区', '中轴人视', '北校区鸟瞰']) check('预设视角包含「' + label + '」', presetLabels.includes(label));
    check('页面含非测绘声明', await cdp.eval('document.body.innerText.includes("资料复原示意") && document.body.innerText.includes("非测绘")'));
    check('无杨汛桥相关文字', !(await cdp.eval('document.documentElement.outerHTML.includes("杨汛桥") || document.body.innerText.includes("杨汛桥")')));
    check('右侧信息面板默认展开（桌面）', await cdp.eval('document.body.classList.contains("right-open") && document.body.classList.contains("left-open")'));
    check('信息面板总览渲染', (await cdp.eval('document.querySelector("#infoBody .info-title")?.textContent || ""')).length > 0, await cdp.eval('document.querySelector("#infoBody .info-title")?.textContent'));
    check('北向标存在且显示角度', /^\d{3}°$/.test(s0.headings), s0.headings);
    await shot('_test_desktop.png');

    // ---------- 2. 预设视角切换 ----------
    const crumbAfter = [];
    let allPresetOk = true;
    const ids = ['overview', 'gate', 'courtyard', 'library', 'sports', 'west', 'axis', 'north'];
    for (const pid of ids) {
      await cdp.eval(`document.querySelector('#presetGrid .preset-btn[data-preset="${pid}"]').click()`);
      await sleep(1180);
      const st = await S();
      await shot('_test_view_' + pid + '.png');
      const ok = st.activePreset === pid && st.viewName === st.presets.find(p => p.id === pid).label;
      crumbAfter.push({ pid, viewName: st.viewName, camera: st.camera.pos.map(v => Math.round(v)) });
      if (!ok) allPresetOk = false;
    }
    check('8 个预设点击均切换视角与标题', allPresetOk, crumbAfter.map(x => x.pid + '→' + x.viewName).join(' | '));
    report.preset_cameras = crumbAfter;
    // 回到全校鸟瞰
    await cdp.eval('document.querySelector(\'#presetGrid .preset-btn[data-preset="overview"]\').click()');
    await sleep(1200);

    // ---------- 3. 图层开关 ----------
    const layerIds = ['buildings', 'roads', 'terrain', 'landscape', 'sports', 'signage'];
    const layerInfo = await cdp.eval(`Array.from(document.querySelectorAll('#layerList input[data-layer]')).map(i => ({id:i.dataset.layer, disabled:i.disabled, checked:i.checked, meta:i.parentElement.querySelector('.layer-meta').textContent, label:i.parentElement.querySelector('.layer-name').textContent}))`);
    report.layer_rows = layerInfo;
    for (const id of layerIds) {
      const info = layerInfo.find(x => x.id === id);
      check('图层开关存在且已启用：' + id, !!info && !info.disabled && info.checked, info ? info.label + ' · ' + info.meta : 'missing');
      if (info && !info.disabled) {
        await cdp.eval(`document.querySelector('#layerList input[data-layer="${id}"]').click()`);
        await sleep(120);
        const stOff = await S();
        const off = stOff.layers[id] && stOff.layers[id].visible === false;
        await cdp.eval(`document.querySelector('#layerList input[data-layer="${id}"]').click()`);
        await sleep(120);
        const stOn = await S();
        check('图层开关可关闭/恢复：' + id, off && stOn.layers[id].visible === true);
      }
    }
    check('日光阴影开关存在', await cdp.eval('!!document.querySelector("#shadowToggle") && document.querySelector("#shadowToggle").checked'));
    await cdp.eval('document.querySelector("#shadowToggle").click()');
    await sleep(100);
    check('日光阴影可关闭', (await S()).shadowOn === false);
    await cdp.eval('document.querySelector("#shadowToggle").click()');
    await sleep(100);
    check('日光阴影可恢复', (await S()).shadowOn === true);

    // ---------- 4. 搜索 + 列表选择 + 详情 ----------
    await cdp.eval(`(() => { const i = document.querySelector('#searchInput'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(i,'图信'); i.dispatchEvent(new Event('input',{bubbles:true})); })()`);
    await sleep(250);
    const filteredNames = await cdp.eval('Array.from(document.querySelectorAll("#buildingList .building-item .bld-name")).map(x=>x.textContent)');
    const indexCount = await cdp.eval('document.querySelector("#indexCount").textContent');
    report.search_tu = { query: '图信', names: filteredNames, indexCount };
    check('按名称搜索“图信”命中图信中心', filteredNames.length >= 1 && filteredNames.some(n => /图信/.test(n)), JSON.stringify(filteredNames));
    await cdp.eval('document.querySelector("#buildingList .building-item").click()');
    await sleep(1250);
    let sSel = await S();
    report.selected_library = { id: sSel.selectedId, viewName: sSel.viewName };
    check('点击名录条目选中并打开详情', !!sSel.selectedId, sSel.selectedId);
    const detail = await cdp.eval(`({
      name: document.querySelector('#infoBody .detail-name')?.textContent || '',
      id: document.querySelector('#infoBody .detail-id')?.textContent || '',
      evCount: document.querySelectorAll('#infoBody .ev-card').length,
      evKeys: Array.from(document.querySelectorAll('#infoBody .ev-key')).map(x=>x.textContent),
      evGrades: Array.from(document.querySelectorAll('#infoBody .ev-card .grade-badge')).map(x=>x.textContent),
      sections: Array.from(document.querySelectorAll('#infoBody .info-section-title')).map(x=>x.childNodes[0].textContent),
      metrics: Array.from(document.querySelectorAll('#infoBody .metric-value')).map(x=>x.textContent),
      callout: document.querySelector('#infoBody .callout')?.textContent || '',
      summary: document.querySelector('#infoBody .info-prose')?.textContent || '',
      activeItems: document.querySelectorAll('#buildingList .building-item.active').length,
      pinHidden: document.querySelector('#selectionPin').hidden,
      pinText: document.querySelector('#selectionPin').textContent,
      rightOpen: document.body.classList.contains('right-open')
    })`);
    report.detail_snapshot = detail;
    check('详情显示名称/编号', detail.name.includes('图信') && detail.id.length > 0, detail.name + ' · ' + detail.id);
    check('详情显示 5 项分项证据等级', detail.evCount === 5 && detail.evKeys.join(',') === '名称,轮廓,层数,高度,立面', detail.evKeys.join(',') + ' / ' + detail.evGrades.join(''));
    check('详情含来源摘要、待核实提示与定位说明', detail.sections.includes('来源摘要') && detail.sections.includes('待核实提示') && detail.sections.includes('定位与说明'), detail.sections.join(' | '));
    check('详情含层数/估高指标', detail.metrics.length === 2 && detail.metrics.join(' ').length > 0, detail.metrics.join(' / '));
    check('选中建筑高亮 pin 可见', detail.pinHidden === false && detail.pinText.length > 0, detail.pinText);
    await shot('_test_desktop_selected.png');

    // ---------- 5. Esc 取消 + 点选模型 + 点击空白取消 ----------
    await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
    await sleep(350);
    check('Esc 取消选中并恢复总览', (await S()).selectedId === null && await cdp.eval('!!document.querySelector("#infoBody .overview")'));
    await cdp.eval(`(() => { const i = document.querySelector('#searchInput'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(i,''); i.dispatchEvent(new Event('input',{bubbles:true})); })()`);
    await cdp.eval('document.querySelector(\'#presetGrid .preset-btn[data-preset="overview"]\').click()');
    await sleep(1250);
    const pickTarget = await cdp.eval(`(() => {
      const b = window.__hzViewer.findBuilding('图信') || window.__hzViewer.findBuilding('图书馆'); if (!b) return null;
      window.__hzViewer.clear();
      const p = window.__hzViewer.projectBuilding(b.id);
      // 真实建筑形体有退台与翼楼：包围盒顶部中心可能悬在屋面上方。向下/向两侧取样，找到命中该建筑的屋面像素再点选。
      const offs = [[0,4],[0,10],[0,18],[0,28],[0,40],[0,54],[0,70],[-8,16],[8,16],[-16,28],[16,28],[-22,42],[22,42],[0,-6]];
      let first = null, own = null;
      for (const [dx, dy] of offs) {
        const x = p.x + dx, y = p.y + dy; const id = window.__hzViewer.pickAt(x, y);
        if (id) { if (!first) first = { id, name: '', x, y, probe: [dx, dy] }; if (id === b.id) { own = { id, name: b.name, x, y, probe: [dx, dy] }; break; } }
      }
      return own || first;
    })()`);
    report.pick_target = pickTarget;
    if (pickTarget) {
      await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: pickTarget.x, y: pickTarget.y });
      await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: pickTarget.x, y: pickTarget.y, button: 'left', buttons: 1, clickCount: 1 });
      await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: pickTarget.x, y: pickTarget.y, button: 'left', buttons: 0, clickCount: 1 });
      await sleep(500);
      const afterPick = await S();
      report.pick_result = { selectedId: afterPick.selectedId };
      check('鼠标点选场景中的建筑可选中', afterPick.selectedId === pickTarget.id, 'click(' + Math.round(pickTarget.x) + ',' + Math.round(pickTarget.y) + ') → ' + afterPick.selectedId);
      // 点击空白处取消
      const stageRect = await cdp.eval('(() => { const r = document.querySelector("#stage").getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; })()');
      let cleared = false, tried = [];
      for (const [fx, fy] of [[0.06, 0.92], [0.94, 0.82], [0.5, 0.94], [0.08, 0.55]]) {
        const x = stageRect.x + stageRect.w * fx, y = stageRect.y + stageRect.h * fy;
        await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
        await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
        await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
        await sleep(220);
        const st = await S(); tried.push({ fx, fy, sel: st.selectedId });
        if (st.selectedId === null) { cleared = true; break; }
        // 如果点到别的建筑，先 Esc 再换点
        await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
        await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
        await sleep(150);
      }
      report.blank_click_tries = tried;
      check('点击空白处取消选中', cleared, JSON.stringify(tried));
    } else {
      check('找到可点击的图信中心建筑', false);
    }

    // ---------- 6. 键盘漫游 ----------
    await cdp.eval('window.__hzViewer.clear(); document.querySelector(\'#presetGrid .preset-btn[data-preset="overview"]\').click()');
    await sleep(1200);
    const camBefore = (await S()).camera.pos;
    await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'w', code: 'KeyW', windowsVirtualKeyCode: 87, nativeVirtualKeyCode: 87 });
    await sleep(650);
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'w', code: 'KeyW', windowsVirtualKeyCode: 87, nativeVirtualKeyCode: 87 });
    await sleep(150);
    const camAfter = (await S()).camera.pos;
    const moved = Math.hypot(camAfter[0] - camBefore[0], camAfter[1] - camBefore[1], camAfter[2] - camBefore[2]);
    report.keyboard_roam = { before: camBefore.map(v => +v.toFixed(2)), after: camAfter.map(v => +v.toFixed(2)), moved_m: +moved.toFixed(2) };
    check('W 键漫游移动相机', moved > 1, moved.toFixed(1) + ' m');
    // Shift+E 上升
    const camBeforeE = camAfter.slice();
    await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Shift', code: 'ShiftLeft', windowsVirtualKeyCode: 16, modifiers: 8 });
    await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'E', code: 'KeyE', windowsVirtualKeyCode: 69, modifiers: 8 });
    await sleep(500);
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'E', code: 'KeyE', windowsVirtualKeyCode: 69 });
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Shift', code: 'ShiftLeft', windowsVirtualKeyCode: 16 });
    await sleep(120);
    const camAfterE = (await S()).camera.pos;
    report.keyboard_qe = { before: camBeforeE.map(v => +v.toFixed(2)), after: camAfterE.map(v => +v.toFixed(2)), dy: +(camAfterE[1] - camBeforeE[1]).toFixed(2) };
    check('Shift+E 上升相机', camAfterE[1] - camBeforeE[1] > 1, (camAfterE[1] - camBeforeE[1]).toFixed(1) + ' m');
    await cdp.eval('document.querySelector(\'#presetGrid .preset-btn[data-preset="overview"]\').click()');
    await sleep(1200);

    // ---------- 7. 移动端布局 ----------
    await setViewport(390, 844, true, 2);
    await waitUntil('innerWidth === 390 && !document.body.classList.contains("left-open") && !document.body.classList.contains("right-open") && document.getElementById("leftPanel").getBoundingClientRect().right <= 0', 8000);
    await sleep(250);
    const mob = await cdp.eval(`(() => {
      const lp = document.getElementById('leftPanel'), ip = document.getElementById('infoPanel'), st = document.getElementById('stage'), hd = document.getElementById('topbar') || document.querySelector('.topbar');
      const lpr = lp.getBoundingClientRect(), ipr = ip.getBoundingClientRect(), stR = st.getBoundingClientRect(), hr = hd.getBoundingClientRect();
      return {vw: innerWidth, vh: innerHeight, bodyClass: document.body.className, leftVis: getComputedStyle(lp).visibility, leftRight: Math.round(lpr.right), infoVis: getComputedStyle(ip).visibility, infoTop: Math.round(ipr.top), infoBottom: Math.round(ipr.bottom), stage: {x:Math.round(stR.x),y:Math.round(stR.y),w:Math.round(stR.width),h:Math.round(stR.height)}, headerH: Math.round(hr.height), title: document.querySelector('.brand-title.title-short')?.textContent, titleVisible: document.querySelector('.brand-title.title-short') && getComputedStyle(document.querySelector('.brand-title.title-short')).display !== 'none', disclaimer: getComputedStyle(document.querySelector('.disclaimer-badge')).display, toggleLeftVisible: getComputedStyle(document.getElementById('toggleLeft')).display !== 'none', hintTouch: getComputedStyle(document.querySelector('.hint-touch')).display, hintDesktop: getComputedStyle(document.querySelector('.hint-desktop')).display};
    })()`);
    report.mobile_layout = mob;
    check('手机宽度(<760) 侧栏默认收起、不遮挡主视图', mob.vw === 390 && mob.leftVis === 'hidden' && mob.leftRight <= 0, JSON.stringify(mob.leftVis + ' right=' + mob.leftRight));
    check('手机端主视图占满宽度', mob.stage.w === 390 && mob.stage.x === 0, JSON.stringify(mob.stage));
    check('手机端标题与顶部操作可见', mob.titleVisible && mob.toggleLeftVisible && mob.disclaimer !== 'none', mob.title);
    check('手机端显示触控提示隐藏鼠标/键盘提示', mob.hintTouch !== 'none' && mob.hintDesktop === 'none');
    await shot('_test_mobile.png');
    // 手机端预设机位抽查：南校门入口近景（构图应仍以校门为主体）
    await cdp.eval('document.querySelector(\'#presetGrid .preset-btn[data-preset="gate"]\').click()');
    await sleep(1700);
    const mobGate = await cdp.eval('(() => { const st = window.__hzViewer.getState(); return {preset: st.activePreset, viewName: st.viewName, fov: st.camera.fov}; })()');
    report.mobile_gate_preset = mobGate;
    check('手机端切换到南校门入口预设', mobGate.preset === 'gate' && mobGate.viewName === '南校门入口', JSON.stringify(mobGate));
    await shot('_test_mobile_gate.png');
    await cdp.eval('document.querySelector(\'#presetGrid .preset-btn[data-preset="overview"]\').click()');
    await sleep(1500);

    // 打开侧栏抽屉
    await cdp.eval('document.getElementById("toggleLeft").click()');
    await waitUntil('Math.abs(document.getElementById("leftPanel").getBoundingClientRect().left) <= 1');
    await sleep(150);
    const mobDrawer = await cdp.eval(`(() => { const lp = document.getElementById('leftPanel'); const r = lp.getBoundingClientRect(); return {leftOpen: document.body.classList.contains('left-open'), vis: getComputedStyle(lp).visibility, left: Math.round(r.left), width: Math.round(r.width), backdrop: getComputedStyle(document.getElementById('drawerBackdrop')).display}; })()`);
    report.mobile_drawer = mobDrawer;
    check('手机端侧栏可展开且不超宽', mobDrawer.leftOpen && mobDrawer.vis === 'visible' && Math.abs(mobDrawer.left) <= 1 && mobDrawer.width <= 330 && mobDrawer.backdrop !== 'none', JSON.stringify(mobDrawer));
    await shot('_test_mobile_menu.png');
    // 抽屉内搜索并点选
    await cdp.eval(`(() => { const i = document.querySelector('#searchInput'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(i,'图信'); i.dispatchEvent(new Event('input',{bubbles:true})); })()`);
    await sleep(250);
    const mobFiltered = await cdp.eval('Array.from(document.querySelectorAll("#buildingList .building-item .bld-name")).map(x=>x.textContent)');
    check('手机端搜索仍可用', mobFiltered.length >= 1 && mobFiltered.some(n => /图信/.test(n)), JSON.stringify(mobFiltered));
    await cdp.eval('document.querySelector("#buildingList .building-item").click()');
    await waitUntil('document.body.classList.contains("right-open") && Math.round(document.getElementById("infoPanel").getBoundingClientRect().bottom) <= innerHeight + 1 && Math.round(document.getElementById("stage").getBoundingClientRect().bottom) <= Math.round(document.getElementById("infoPanel").getBoundingClientRect().top) + 1', 8000);
    await sleep(1200);
    const mobDetail = await cdp.eval(`(() => { const ip = document.getElementById('infoPanel'); const r = ip.getBoundingClientRect(); return {sel: window.__hzViewer.getState().selectedId, rightOpen: document.body.classList.contains('right-open'), leftOpen: document.body.classList.contains('left-open'), vis: getComputedStyle(ip).visibility, top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height), vh: innerHeight, name: document.querySelector('#infoBody .detail-name')?.textContent || '', hasClose: !!document.getElementById('closeInfo')}; })()`);
    report.mobile_detail = mobDetail;
    check('手机端选中建筑后显示底部详情并收起抽屉', !!mobDetail.sel && mobDetail.rightOpen && !mobDetail.leftOpen && mobDetail.vis === 'visible', JSON.stringify({sel: mobDetail.sel, name: mobDetail.name}));
    check('手机端详情为底部抽屉且不遮满屏', mobDetail.height <= Math.round(mobDetail.vh * 0.51) + 2 && mobDetail.bottom <= mobDetail.vh + 1 && mobDetail.top > 100, 'top=' + mobDetail.top + ' h=' + mobDetail.height + ' vh=' + mobDetail.vh);
    const mobStageAfter = await cdp.eval(`(() => { const r = document.getElementById('stage').getBoundingClientRect(); const p = document.getElementById('infoPanel').getBoundingClientRect(); return {stageBottom: Math.round(r.bottom), stageH: Math.round(r.height), sheetTop: Math.round(p.top), canvasAspect: +(document.getElementById('sceneCanvas').width / document.getElementById('sceneCanvas').height).toFixed(2)}; })()`);
    report.mobile_detail_stage = mobStageAfter;
    check('手机端抽屉展开时画布自动让出底部（选中建筑不被遮挡）', mobStageAfter.stageBottom <= mobStageAfter.sheetTop + 1 && mobStageAfter.stageH >= 200, JSON.stringify(mobStageAfter));
    await shot('_test_mobile_detail.png');
    // 移动端 Esc 与关闭
    await cdp.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await waitUntil('!document.body.classList.contains("right-open")');
    await sleep(250);
    const mobAfterEsc = await cdp.eval('({sel: window.__hzViewer.getState().selectedId, rightOpen: document.body.classList.contains("right-open")})');
    check('手机端 Esc 取消并收起底部详情', mobAfterEsc.sel === null && !mobAfterEsc.rightOpen, JSON.stringify(mobAfterEsc));

    // ---------- 7b. 中等宽度（平板 1024）：左侧常驻、右侧浮层 ----------
    await setViewport(1024, 768, false, 1);
    await waitUntil('document.body.classList.contains("left-open") && !document.body.classList.contains("right-open") && document.getElementById("leftPanel").getBoundingClientRect().width > 200', 8000);
    await sleep(300);
    const tab0 = await cdp.eval(`(() => { const lp = document.getElementById('leftPanel').getBoundingClientRect(); const ip = document.getElementById('infoPanel'); const st = document.getElementById('stage').getBoundingClientRect(); return {leftOpen: document.body.classList.contains('left-open'), rightOpen: document.body.classList.contains('right-open'), leftW: Math.round(lp.width), stageX: Math.round(st.x), stageW: Math.round(st.width), infoVis: getComputedStyle(ip).visibility}; })()`);
    report.tablet_layout = tab0;
    check('平板宽度(1024)：左侧常驻、右侧默认收起、主视图不重叠', tab0.leftOpen && !tab0.rightOpen && tab0.leftW > 200 && tab0.stageX === tab0.leftW && tab0.stageW === 1024 - tab0.leftW && tab0.infoVis === 'hidden', JSON.stringify(tab0));
    await cdp.eval(`(() => { const b = window.__hzViewer.findBuilding('图信') || window.__hzViewer.findBuilding('图书馆'); if(b) window.__hzViewer.select(b.id, {focus:false}); })()`);
    await waitUntil('document.body.classList.contains("right-open") && Math.round(document.getElementById("infoPanel").getBoundingClientRect().left) < innerWidth', 8000);
    await sleep(400);
    const tab1 = await cdp.eval(`(() => { const ip = document.getElementById('infoPanel'); const r = ip.getBoundingClientRect(); return {rightOpen: document.body.classList.contains('right-open'), vis: getComputedStyle(ip).visibility, left: Math.round(r.left), right: Math.round(r.right), top: Math.round(r.top), bottom: Math.round(r.bottom), vw: innerWidth, vh: innerHeight}; })()`);
    report.tablet_detail = tab1;
    check('平板端选中建筑后右侧浮层在视口内', tab1.rightOpen && tab1.vis === 'visible' && tab1.right <= tab1.vw && tab1.left >= 600 && tab1.top >= 0 && tab1.bottom <= tab1.vh, JSON.stringify(tab1));
    await shot('_test_tablet.png');
    await cdp.eval('window.__hzViewer.clear()');
    await sleep(200);

    // ---------- 8. 还原桌面并做网络/控制台核查 ----------
    await setViewport(1440, 900, false, 1);
    await sleep(700);
    // 过滤仅页面产生的请求：以 file:// 主文档为准
    const extReqs = report.requests.filter(r => !/^(file|data|blob):/i.test(r.url));
    const httpReqs = report.requests.filter(r => /^https?:/i.test(r.url));
    report.network_summary = { total_requests: report.requests.length, urls: report.requests.map(r => r.url), external_requests: extReqs.length, http_requests: httpReqs.length };
    check('外部网络请求数为 0', extReqs.length === 0, report.requests.map(r => r.url).join(' | '));
    const consoleErrors = report.console.filter(c => c.type === 'error');
    report.console_summary = { errors: consoleErrors.length, warnings: report.console.filter(c => c.type === 'warning').length, total: report.console.length };
    check('控制台无 error', consoleErrors.length === 0, consoleErrors.map(c => c.text).join(' | '));
    check('无未捕获 JS 异常 / 失败请求', report.errors.length === 0, JSON.stringify(report.errors));
    report.finished_at = new Date().toISOString();
    report.assertions = assertions;
    report.failed = failed;
    report.pass = failed === 0;
    report.html_bytes = fs.statSync(HTML_PATH).size;
    report.edition = 'edge-headless-cdp';
    fs.writeFileSync(path.join(OUT_DIR, '_test_report.json'), JSON.stringify(report, null, 2), 'utf8');
    console.log(`\n==== RESULT: ${failed === 0 ? 'PASS' : 'FAIL'} (${assertions - failed}/${assertions}) ====`);
  } catch (err) {
    report.fatal = String(err && err.stack || err);
    report.assertions = assertions; report.failed = failed + 1; report.pass = false;
    try { fs.writeFileSync(path.join(OUT_DIR, '_test_report.json'), JSON.stringify(report, null, 2), 'utf8'); } catch {}
    console.error('FATAL:', err);
    process.exitCode = 1;
  } finally {
    if (cdp) { try { await cdp.send('Browser.close'); } catch {} cdp.close(); }
    await sleep(500);
    try { proc.kill(); } catch {}
    await sleep(300);
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch {}
  }
  if (failed > 0) process.exitCode = 1;
}
main();
