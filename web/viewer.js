/* ============================================================
   杭州拱宸桥校区 · 三维建筑复原图解 — 离线交互脚本
   仅使用内嵌通用库 three.js / GLTFLoader / OrbitControls
   数据全部来自内嵌 metadata 与 GLB；脚本不发起任何网络请求
   ============================================================ */
(function () {
  'use strict';

  /* ---------------- 基础工具 ---------------- */
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var V3 = THREE.Vector3;
  var V2 = THREE.Vector2;
  var clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };
  var DEG = Math.PI / 180;

  function h(tag, attrs) {
    var n = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === 'class') n.className = v;
        else if (k === 'text') n.textContent = v;
        else if (k === 'html') n.innerHTML = v;
        else if (k.indexOf('on') === 0 && typeof v === 'function') n.addEventListener(k.slice(2), v);
        else if (k === 'dataset') { Object.keys(v).forEach(function (dk) { n.dataset[dk] = v[dk]; }); }
        else n.setAttribute(k, v === true ? '' : String(v));
      });
    }
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c === null || c === undefined || c === false) continue;
      if (Array.isArray(c)) { c.forEach(function (x) { if (x !== null && x !== undefined && x !== false) n.append(x.nodeType ? x : document.createTextNode(String(x))); }); }
      else n.append(c.nodeType ? c : document.createTextNode(String(c)));
    }
    return n;
  }

  function fmtInt(n) {
    if (typeof n !== 'number' || !isFinite(n)) return '—';
    return Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }
  function toNumber(v) {
    if (typeof v === 'number' && isFinite(v)) return v;
    if (typeof v === 'string') {
      var m = v.replace(/,/g, '').match(/-?\d+(?:\.\d+)?/);
      if (m) { var n = parseFloat(m[0]); return isFinite(n) ? n : null; }
    }
    return null;
  }
  function fmtHeight(n) {
    var s = (Math.round(n * 10) / 10).toFixed(1);
    return s;
  }
  function normSpaces(s) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }
  function uniqPush(arr, seen, text) {
    text = normSpaces(text);
    if (!text || seen[text]) return; seen[text] = true; arr.push(text);
  }
  function textsOf(v, out, depth) {
    depth = depth || 0;
    if (v === null || v === undefined || depth > 3) return out;
    if (typeof v === 'string') { if (v.trim()) out.push(v.trim()); return out; }
    if (typeof v === 'number' || typeof v === 'boolean') { out.push(String(v)); return out; }
    if (Array.isArray(v)) { v.forEach(function (x) { textsOf(x, out, depth + 1); }); return out; }
    if (typeof v === 'object') {
      var keys = ['text', 'note', 'summary', 'description', 'value', 'message', 'label', 'hint'];
      for (var i = 0; i < keys.length; i++) if (keys[i] in v) { textsOf(v[keys[i]], out, depth + 1); return out; }
    }
    return out;
  }

  /* ---------------- 全局状态 ---------------- */
  var state = {
    ready: false, failed: false,
    rawMeta: null, meta: null, rawViews: [],
    buildings: [], bldById: new Map(),
    bldMeshes: new Map(), bldBox: new Map(), meshToBld: new Map(), pickables: [],
    layers: {}, layerVisibility: {},
    presets: [], activePreset: null, selectedId: null, searchQuery: '', listCursor: 0,
    stats: { triangles: 0, meshObjects: 0, materials: 0, instanced: 0, buildingsFound: 0, facilities: 0 },
    groundY: 0, radius: 500, center: new V3(), viewW: 1, viewH: 1, viewAspect: 1,
    shadowOn: true, lastMode: 'desktop', loadingDone: false
  };

  /* ---------------- DOM 引用 ---------------- */
  var dom = {};
  ['app', 'toggleLeft', 'toggleRight', 'leftPanel', 'presetGrid', 'layerList', 'indexCount', 'searchInput', 'clearSearch',
    'buildingList', 'statBuildings', 'statFacilities', 'statTriangles', 'stage', 'sceneCanvas', 'viewIndex', 'viewName',
    'compassNeedle', 'headingDeg', 'selectionPin', 'pinName', 'pinId', 'btnResetView', 'btnFullscreen', 'infoPanel',
    'infoBody', 'closeInfo', 'drawerBackdrop', 'loadingOverlay', 'loaderFill', 'loaderStage', 'loaderPct', 'loaderError',
    'loaderErrorText', 'loaderErrorCode', 'loaderHint', 'toast', 'webglFallback', 'campusMeta', 'campusGlb', 'leftScroll'
  ].forEach(function (id) {
    dom[id] = document.getElementById(id);
  });
  dom.campusMeta = document.getElementById('campus-meta');
  dom.campusGlb = document.getElementById('campus-glb');

  /* ============================================================
     一、数据规整（兼容多种 meta 形态）
     ============================================================ */
  function normId(v) {
    if (v === null || v === undefined) return '';
    var s = String(v).trim();
    var m = s.match(/HZ[\s_\-]*([SN])[\s_\-]*0*(\d{1,3})/i);
    if (m) return 'HZ-' + m[1].toUpperCase() + '-' + String(parseInt(m[2], 10)).padStart(2, '0');
    return s;
  }
  function getOwnBuildingId(node) {
    var ud = node.userData || {};
    var keys = ['id', 'building_id', 'buildingId', 'bld_id', 'bid', 'asset_id'];
    for (var i = 0; i < keys.length; i++) {
      if (ud[keys[i]] !== undefined && ud[keys[i]] !== null) {
        var id = normId(ud[keys[i]]);
        if (/^HZ-[SN]-\d+$/.test(id)) return id;
      }
    }
    var m = String(node.name || '').match(/HZ[\s_\-]*([SN])[\s_\-]*(\d{1,3})/i);
    if (m) return 'HZ-' + m[1].toUpperCase() + '-' + String(parseInt(m[2], 10)).padStart(2, '0');
    return null;
  }
  function normalizeEvidence(ev, raw) {
    if (!ev || typeof ev !== 'object') {
      ev = {};
      ['name', 'footprint', 'levels', 'height', 'facade'].forEach(function (k) {
        if (raw && raw['evidence_' + k] !== undefined) ev[k] = raw['evidence_' + k];
      });
    }
    return {
      name: ev.name !== undefined ? ev.name : (ev['名称'] !== undefined ? ev['名称'] : null),
      footprint: ev.footprint !== undefined ? ev.footprint : (ev['轮廓'] !== undefined ? ev['轮廓'] : null),
      levels: ev.levels !== undefined ? ev.levels : (ev['层数'] !== undefined ? ev['层数'] : null),
      height: ev.height !== undefined ? ev.height : (ev['高度'] !== undefined ? ev['高度'] : null),
      facade: ev.facade !== undefined ? ev.facade : (ev['立面'] !== undefined ? ev['立面'] : null)
    };
  }
  function sourcesOf(raw) {
    var s = raw.sources;
    if (s === null || s === undefined) s = raw.source_ids !== undefined ? raw.source_ids : raw.source_refs;
    var out = [];
    function add(x) {
      if (x === null || x === undefined) return;
      if (typeof x === 'string' || typeof x === 'number') {
        String(x).split(/[;,，、]/).forEach(function (t) { var v = t.trim(); if (v) out.push({ label: v, title: v }); });
      } else if (typeof x === 'object') {
        var sid = x.sid || x.id || x.code || x.key || '';
        var title = x.title || x.name || x.desc || x.description || x.publisher || '';
        if (sid || title) out.push({ label: String(sid || title), title: String(title || sid) });
      }
    }
    if (Array.isArray(s)) s.forEach(add);
    else if (typeof s === 'object') Object.keys(s).forEach(function (k) { add(k); });
    else add(s);
    return out;
  }
  function noteListOf(raw, skipNotes) {
    var arr = [], seen = {};
    var keys = ['pending_verification', 'pending', 'pending_notes', 'caveats', 'caveat', 'verification', 'verify_notes',
      'to_verify', 'status_note', 'name_note'];
    if (!skipNotes) keys.push('notes', 'note');
    keys.push('clues', 'height_levels_note', 'height_note', 'levels_note', 'model_note');
    keys.forEach(function (k) {
      if (raw[k] === null || raw[k] === undefined) return;
      var tmp = [];
      textsOf(raw[k], tmp, 0);
      tmp.forEach(function (t) {
        // 以 JSON 片段形式出现的长对象跳过
        if (/^[\{\[]/.test(t) && t.length > 120) return;
        uniqPush(arr, seen, t);
      });
    });
    return arr;
  }
  function normalizeBuilding(raw, fallbackId) {
    raw = raw || {};
    var id = fallbackId || normId(raw.id || raw.bid || raw.building_id || raw.code || '');
    var name = raw.name || raw.display_name || raw.short_name || raw.long_name || id || '未命名建筑';
    var rawSummary = normSpaces(typeof raw.summary === 'string' ? raw.summary : (typeof raw.source_summary === 'string' ? raw.source_summary : (typeof raw.description === 'string' ? raw.description : '')));
    var notesAsSummary = !rawSummary && raw.notes !== undefined && raw.notes !== null;
    if (notesAsSummary) rawSummary = normSpaces(textsOf(raw.notes, [], 0).join(' '));
    var b = {
      id: id, rawId: raw.id || raw.bid || id,
      name: String(name),
      short_name: raw.short_name || raw.display_name || '',
      category: raw.category || raw.cat || raw.kind_cn || '未分类',
      campus: raw.campus || raw.campus_name || '',
      zone: raw.zone || raw.area || raw.region || raw.zone_name || raw.district || '',
      levelsNumber: toNumber(raw.levels !== undefined ? raw.levels : raw.floors),
      heightNumber: toNumber(raw.height_m !== undefined ? raw.height_m : (raw.height !== undefined ? raw.height : raw.height_est_m)),
      levelsRaw: raw.levels !== undefined ? raw.levels : raw.floors,
      heightRaw: raw.height_m !== undefined ? raw.height_m : raw.height,
      evidence: normalizeEvidence(raw.evidence, raw),
      status: raw.status || raw.ledger_status || '待核实',
      name_status: raw.name_status || raw.naming_status || '',
      summary: rawSummary,
      notes: noteListOf(raw, notesAsSummary),
      sources: sourcesOf(raw),
      style: raw.style || '',
      area_m2: toNumber(raw.area_m2 !== undefined ? raw.area_m2 : raw.footprint_area_m2),
      centroid: Array.isArray(raw.centroid_local_m) ? raw.centroid_local_m : (Array.isArray(raw.centroid) ? raw.centroid : null)
    };
    return b;
  }
  function mergeBuildingExtras(id, ud) {
    ud = ud || {};
    var b = state.bldById.get(id);
    if (!b) {
      b = normalizeBuilding(ud, id);
      if (!b.name || b.name === id) b.name = ud.name || id;
      b._fromGlb = true;
      state.buildings.push(b); state.bldById.set(id, b);
      return b;
    }
    // metadata 缺项时以 GLB extras 补齐（不覆盖 metadata 已有字段）
    function fill(key, val) { if ((b[key] === undefined || b[key] === null || b[key] === '' || (Array.isArray(b[key]) && b[key].length === 0)) && val !== undefined && val !== null && val !== '') b[key] = val; }
    fill('short_name', ud.short_name);
    fill('category', ud.category);
    fill('campus', ud.campus);
    fill('zone', ud.zone);
    fill('name_status', ud.name_status);
    fill('style', ud.style);
    if ((b.levelsNumber === null || b.levelsNumber === undefined) && ud.levels !== undefined) b.levelsNumber = toNumber(ud.levels);
    if ((b.heightNumber === null || b.heightNumber === undefined) && ud.height_m !== undefined) b.heightNumber = toNumber(ud.height_m);
    if (b.area_m2 === null || b.area_m2 === undefined) b.area_m2 = toNumber(ud.area_m2);
    if (!b.centroid && Array.isArray(ud.centroid_local_m)) b.centroid = ud.centroid_local_m;
    if (!b.summary) { var s = ud.summary || ud.source_summary || ud.description || ''; if (typeof s === 'string') b.summary = normSpaces(s); }
    if (ud.evidence && typeof ud.evidence === 'object') {
      var ev = normalizeEvidence(ud.evidence, ud);
      ['name', 'footprint', 'levels', 'height', 'facade'].forEach(function (k) { if ((b.evidence[k] === null || b.evidence[k] === undefined) && ev[k]) b.evidence[k] = ev[k]; });
    }
    if (!b.sources.length && ud.sources) b.sources = sourcesOf(ud);
    var seen = {}; b.notes.forEach(function (t) { seen[t] = true; });
    noteListOf(ud).forEach(function (t) { if (!seen[t]) { seen[t] = true; b.notes.push(t); } });
    return b;
  }
  function normalizeMeta(raw) {
    var meta = (raw && raw.meta && raw.meta.buildings) ? raw.meta : raw;
    var arr = [];
    var bs = meta.buildings;
    if (Array.isArray(bs)) arr = bs;
    else if (bs && typeof bs === 'object') arr = Object.keys(bs).map(function (k) { var o = Object.assign({}, bs[k]); if (!o.id) o.id = k; return o; });
    var seen = new Set();
    arr.forEach(function (rb) {
      if (!rb) return;
      var b = normalizeBuilding(rb);
      if (!b.id || seen.has(b.id)) return;
      seen.add(b.id); state.buildings.push(b); state.bldById.set(b.id, b);
    });
    state.meta = meta;
    state.rawViews = [];
    var v = raw.views !== undefined ? raw.views : meta.views;
    if (Array.isArray(v)) state.rawViews = v.filter(function (x) { return x && typeof x === 'object'; });
    else if (v && typeof v === 'object') state.rawViews = Object.keys(v).map(function (k) { var o = Object.assign({ key: k }, v[k]); return o; });
  }

  /* ============================================================
     二、图层判定
     ============================================================ */
  var GRP_LAYER = ['terrain', 'roads', 'landscape', 'sports', 'buildings', 'signage', 'landscape'];
  function classifyLayer(str) {
    var s = String(str || '').toLowerCase();
    if (!s) return null;
    if (/\b(signage|signs?|wayfinding|pylon|totem|markers?|entrance|gateway|gates?|gateposts?)\b|标识|标牌|导视|入口|门廊|指示/.test(s)) return 'signage';
    if (/\b(sports?|track|courts?|pitch(?:es)?|stadium|grandstand|bleachers?|running|basketball|tennis|volleyball|football|soccer|athletic)\b|体育|跑道|球场|田径|看台|足球|篮球|排球|网球/.test(s)) return 'sports';
    if (/\b(roads?|streets?|pav(?:e|ed|ing|ement)|sidewalks?|footways?|pathways?|paths?|walkways?|plazas?|asphalt|parking|curbs?|steps?|stairs?|crosswalks?|driveways?|alleys?)\b|道路|铺装|广场|人行|步道|台阶|停车|路缘|车行/.test(s)) return 'roads';
    if (/\b(terrain|ground|groundplane|earth|relief|topography|topo|baseplate|subgrade|basemap|landbase)\b|地形|地面|基底|地表|地基|底图/.test(s)) return 'terrain';
    if (/\b(landscap(?:e|ing)|greens?|greenery|veg|vegetation|trees?|forest|shrubs?|hedges?|gardens?|lawns?|grass(?:land)?|meadow|waters?|ponds?|pools?|lakes?|fountains?|planters?|planting|bushes|flowers?|bamboo)\b|景观|绿化|乔木|灌木|植被|树木|行道树|草坪|草地|水体|水池|喷泉|花坛|绿篱|水景/.test(s)) return 'landscape';
    if (/\b(buildings?|bldgs?|blds?|massing|structures?|architecture)\b|建筑|楼栋|建筑群/.test(s)) return 'buildings';
    return null;
  }
  function materialNames(mesh) {
    var m = mesh.material, out = [];
    if (Array.isArray(m)) m.forEach(function (x) { if (x && x.name) out.push(x.name); });
    else if (m && m.name) out.push(m.name);
    return out.join(' ');
  }
  function directLayer(node) {
    var ud = node.userData || {};
    var fields = ['layer', 'layer_name', 'layerName', 'layer_group', 'display_layer', 'semantic_layer'];
    for (var i = 0; i < fields.length; i++) {
      if (ud[fields[i]] !== undefined && ud[fields[i]] !== null) {
        var raw = String(ud[fields[i]]);
        if (/^misc$|^other$|其他/i.test(raw)) return 'misc';
        var r = classifyLayer(raw);
        if (r) return r;
      }
    }
    var nm = String(node.name || '');
    var mg = nm.match(/^GRP_(\d+)/i);
    if (mg) {
      var idx = parseInt(mg[1], 10);
      if (idx >= 0 && idx < GRP_LAYER.length) return GRP_LAYER[idx];
      var byGrp = classifyLayer(nm);
      if (byGrp) return byGrp;
    }
    if (node.__hzBldId || /^HZ[\s_\-]*[SN][\s_\-]*\d+/i.test(nm)) return 'buildings';
    var byName = classifyLayer(nm);
    if (byName) return byName;
    if (node.isMesh) {
      var mat = materialNames(node);
      if (mat) { var byMat = classifyLayer(mat); if (byMat) return byMat; }
    }
    return null;
  }

  /* ============================================================
     三、场景、加载与构建
     ============================================================ */
  var scene, camera, renderer, controls, sunLight, fillLight, hemiLight, ambLight, sunTarget, shadowCatcher;
  var raycaster = new THREE.Raycaster();
  var flight = null;
  var highlight = { id: null, saved: [], clones: [], helper: null, box: null };
  var lastFrame = 0;
  var toastTimer = 0;
  var keys = { w: false, a: false, s: false, d: false, q: false, e: false, shift: false };

  function setLoader(pct, text) {
    if (dom.loaderFill) dom.loaderFill.style.width = clamp(pct, 0, 100) + '%';
    if (dom.loaderPct) dom.loaderPct.textContent = Math.round(clamp(pct, 0, 100)) + '%';
    if (text && dom.loaderStage) dom.loaderStage.textContent = text;
  }
  function failLoading(message, err, isWebGL) {
    state.failed = true;
    var detail = '';
    if (err) detail = (err && err.message) ? err.message : String(err);
    console.error('[杭州校区浏览页] ' + message + (detail ? ' :: ' + detail : ''));
    if (dom.loadingOverlay) {
      dom.loadingOverlay.classList.add('error');
      dom.loadingOverlay.classList.remove('done');
    }
    if (dom.loaderStage) dom.loaderStage.textContent = message;
    if (dom.loaderPct) dom.loaderPct.textContent = '失败';
    if (dom.loaderErrorText) dom.loaderErrorText.textContent = '页面未能完成模型装载。可尝试刷新页面，或使用最新版 Edge / Chrome 打开。';
    if (dom.loaderErrorCode) dom.loaderErrorCode.textContent = detail || message;
    if (dom.loaderHint) dom.loaderHint.textContent = isWebGL
      ? '请确认浏览器已开启硬件加速（WebGL）。若在远程桌面或虚拟机中，请尝试启用图形加速后重试。'
      : '请确认本文件由构建脚本完整生成且未被截断；重新运行 build_viewer.py 后再打开。';
    if (isWebGL && dom.webglFallback) dom.webglFallback.hidden = false;
    window.__viewerError = message + (detail ? ' :: ' + detail : '');
  }
  window.__viewerError = null;

  function decodeBase64(b64) {
    var clean = b64.trim();
    var bin = atob(clean);
    var len = bin.length;
    var bytes = new Uint8Array(len);
    for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }

  function initRenderer() {
    renderer = new THREE.WebGLRenderer({ canvas: dom.sceneCanvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
    renderer.setClearColor(0x000000, 0);
    var isSmall = window.innerWidth <= 760;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isSmall ? 1.5 : 2));
    if (THREE.sRGBEncoding !== undefined) renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(38, 1, 0.3, 20000);
    camera.position.set(0, 300, 500);
    controls = new THREE.OrbitControls(camera, dom.sceneCanvas);
    controls.enableDamping = true;
    controls.dampingFactor = 0.075;
    controls.rotateSpeed = 0.62;
    controls.zoomSpeed = 0.9;
    controls.panSpeed = 0.85;
    controls.screenSpacePanning = false;
    controls.minPolarAngle = 0.03;
    controls.maxPolarAngle = Math.PI * 0.62;
    controls.minDistance = 5;
    controls.maxDistance = 9000;
    controls.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN };
    controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN };
    controls.enabled = true;
    controls.addEventListener('start', function () { if (flight) flight = null; });
    dom.sceneCanvas.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    dom.sceneCanvas.addEventListener('webglcontextlost', function (e) {
      e.preventDefault();
      showToast('图形上下文已丢失，请刷新页面重新加载');
    });
  }

  function setupLightsAndShadow() {
    var R = state.radius, C = state.center, gy = state.groundY;
    hemiLight = new THREE.HemisphereLight(0xf6f9ff, 0xbcc4bd, 0.6);
    scene.add(hemiLight);
    ambLight = new THREE.AmbientLight(0xffffff, 0.06);
    scene.add(ambLight);
    fillLight = new THREE.DirectionalLight(0xdce8f3, 0.1);
    fillLight.position.set(C.x + R * 1.2, C.y + R * 0.8, C.z - R * 1.0);
    scene.add(fillLight);

    sunLight = new THREE.DirectionalLight(0xfff1dc, 0.82);
    var dir = new V3(0.55, 1.22, 0.62).normalize(); // 东南高空柔和日光：南/东立面受光，落影向西北铺开
    sunLight.position.copy(C).add(dir.clone().multiplyScalar(R * 2.4));
    sunTarget = new THREE.Object3D();
    sunTarget.position.copy(C);
    scene.add(sunTarget);
    sunLight.target = sunTarget;
    // 阴影范围收在校园建筑群附近，保证清晰度
    var sb = new THREE.Box3();
    state.bldBox.forEach(function (b) { sb.union(b); });
    if (sb.isEmpty()) sb = state.overallBox.clone();
    var sc = sb.getCenter(new V3());
    var srad = Math.max(60, sb.getSize(new V3()).length() * 0.5);
    sunTarget.position.copy(sc);
    sunLight.position.copy(sc).add(dir.clone().multiplyScalar(Math.max(R * 1.8, srad * 3.2)));
    sunLight.castShadow = true;
    var mapSize = window.innerWidth <= 760 ? 1024 : 2048;
    sunLight.shadow.mapSize.set(mapSize, mapSize);
    var cam = sunLight.shadow.camera;
    var half = srad * 1.06;
    cam.left = -half; cam.right = half; cam.top = half; cam.bottom = -half;
    cam.near = 1; cam.far = Math.max(R * 7, srad * 8);
    cam.updateProjectionMatrix();
    sunLight.shadow.bias = -0.00045;
    sunLight.shadow.normalBias = 0.8;
    scene.add(sunLight);

    // 透明承接阴影面：仅当地形图层被隐藏或模型没有地面时启用；
    // 其范围贴合地形底盘，避免把塔楼投影投到透明背景上形成“悬空暗影”。
    var tb = new THREE.Box3();
    var troots = (state.layers && state.layers.terrain) ? state.layers.terrain.roots : [];
    troots.forEach(function (r) { tb.union(new THREE.Box3().setFromObject(r)); });
    if (tb.isEmpty()) tb = state.overallBox.clone();
    var ts = tb.getSize(new V3()), tc = tb.getCenter(new V3());
    shadowCatcher = new THREE.Mesh(
      new THREE.PlaneGeometry(Math.max(ts.x, 10), Math.max(ts.z, 10)),
      new THREE.ShadowMaterial({ opacity: 0.2, color: 0x1d2c28, depthWrite: false })
    );
    shadowCatcher.rotation.x = -Math.PI / 2;
    shadowCatcher.position.set(tc.x, gy - 0.12, tc.z);
    shadowCatcher.receiveShadow = true;
    shadowCatcher.renderOrder = -1;
    scene.add(shadowCatcher);
    state.shadowOn = true;
    syncShadowCatcher();
  }

  function syncShadowCatcher() {
    if (!shadowCatcher) return;
    var tv = !!(state.layers && state.layers.terrain && state.layers.terrain.roots.length && state.layerVisibility.terrain);
    shadowCatcher.visible = !!state.shadowOn && !tv;
  }

  function fixAxis(root, raw) {
    // GLB 标准 +Y up；若误导出为 Z-up（竖直轴为 Z），自动绕 X 轴 -90° 改平
    var box = new THREE.Box3().setFromObject(root);
    var size = box.getSize(new V3());
    var hint = '';
    [raw && raw.gltf_axis, raw && raw.up_axis, raw && raw.axis, raw && raw.coordinate_system && raw.coordinate_system.up_axis].forEach(function (x) {
      if (typeof x === 'string') hint += ' ' + x.toLowerCase();
    });
    var explicitZ = /z[\s_\-]*up|z轴向上|z_up/.test(hint) && !/y[\s_\-]*up/.test(hint);
    var explicitY = /y[\s_\-]*up|y轴向上|y_up/.test(hint);
    var looksYUp = size.z > size.y * 1.5 && size.x > size.y * 1.5;
    var looksZUp = size.y > size.z * 1.5 && size.x > size.z * 1.5;
    var fix = 'none';
    if (explicitZ && !explicitY) {
      root.rotation.x = -Math.PI / 2; fix = 'explicit-z-up-to-y-up';
    } else if (!explicitY && looksZUp && !looksYUp) {
      root.rotation.x = -Math.PI / 2; fix = 'auto-z-up-to-y-up';
    }
    root.updateMatrixWorld(true);
    state.axisFix = fix;
    state.rawBBox = { x: size.x, y: size.y, z: size.z };
  }

  function mapBuildingsAndExtras(node, inheritedId) {
    var own = getOwnBuildingId(node);
    var id = own || inheritedId || null;
    if (id) {
      node.userData.__hzBldId = id;
      if (own) mergeBuildingExtras(own, node.userData || {});
      if (node.isMesh) {
        if (!state.bldMeshes.has(id)) state.bldMeshes.set(id, []);
        state.bldMeshes.get(id).push(node);
        state.meshToBld.set(node, id);
      }
    }
    for (var i = 0; i < node.children.length; i++) mapBuildingsAndExtras(node.children[i], id);
  }

  function walkLayers(node, inherited) {
    var layer = inherited;
    if (!layer) {
      var d = directLayer(node);
      if (d) layer = d;
    }
    if (layer) {
      node.userData.__hzLayer = layer;
      if (!inherited) {
        if (!state._layerRoots[layer]) state._layerRoots[layer] = [];
        state._layerRoots[layer].push(node);
      }
      for (var i = 0; i < node.children.length; i++) walkLayers(node.children[i], layer);
      return true;
    }
    var renderable = node.isMesh || node.isLine || node.isPoints || node.isSprite;
    if (renderable) {
      node.userData.__hzLayer = 'misc';
      if (!state._layerRoots.misc) state._layerRoots.misc = [];
      state._layerRoots.misc.push(node);
      return true;
    }
    var any = false;
    for (var j = 0; j < node.children.length; j++) if (walkLayers(node.children[j], null)) any = true;
    return any;
  }

  function analyzeScene(root) {
    state._layerRoots = {};
    walkLayers(root, null);
    state.layers = {};
    var allLayers = ['buildings', 'roads', 'terrain', 'landscape', 'sports', 'signage', 'misc'];
    allLayers.forEach(function (L) {
      var roots = (state._layerRoots[L] || []).filter(function (r) {
        var has = false;
        r.traverse(function (o) { if (o.isMesh || o.isLine || o.isPoints || o.isSprite) has = true; });
        return has;
      });
      state.layers[L] = { roots: roots, meshCount: 0, objectCount: 0, triangles: 0 };
      state.layerVisibility[L] = roots.length > 0;
    });

    var mats = {};
    var st = state.stats;
    root.traverse(function (o) {
      if (!o.isMesh) return;
      var layer = o.userData.__hzLayer || 'misc';
      if (!state.layers[layer]) state.layers[layer] = { roots: [], meshCount: 0, objectCount: 0, triangles: 0 };
      var g = o.geometry;
      if (!g) return;
      var count = g.index ? g.index.count : (g.attributes && g.attributes.position ? g.attributes.position.count : 0);
      var tris = Math.floor(count / 3);
      var inst = (o.isInstancedMesh && typeof o.count === 'number') ? o.count : 1;
      var add = tris * inst;
      state.layers[layer].meshCount += 1;
      state.layers[layer].objectCount += inst;
      state.layers[layer].triangles += add;
      st.triangles += add;
      st.meshObjects += 1;
      if (inst > 1) st.instanced += 1;
      var ms = Array.isArray(o.material) ? o.material : [o.material];
      ms.forEach(function (m) { if (m) mats[m.uuid || m.name || 'mat'] = 1; });

      // 阴影与材质策略：保留 GLB 原色，仅补充渲染标记
      o.castShadow = layer !== 'terrain' && layer !== 'roads';
      o.receiveShadow = true;
      if (layer === 'terrain' || layer === 'roads' || layer === 'landscape') {
        var mList = Array.isArray(o.material) ? o.material : [o.material];
        mList.forEach(function (m) {
          if (m && m.isMeshStandardMaterial) {
            // 不修改原色；仅对过亮/过暗材质不做处理
          }
        });
      }
    });
    st.materials = Object.keys(mats).length;

    // 建筑包围盒
    root.updateMatrixWorld(true);
    state.bldBox = new Map();
    state.pickables = [];
    state.buildings.forEach(function (b) {
      var meshes = state.bldMeshes.get(b.id) || [];
      var box = new THREE.Box3();
      meshes.forEach(function (m) {
        if (!m.geometry) return;
        if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
        if (!m.geometry.boundingBox) return;
        var bb = m.geometry.boundingBox.clone();
        bb.applyMatrix4(m.matrixWorld);
        box.union(bb);
        state.pickables.push(m);
      });
      if (!box.isEmpty()) {
        state.bldBox.set(b.id, box);
        b._box = box;
      }
    });
    st.buildingsFound = state.bldBox.size;
    st.facilities = deriveFacilityCount();
  }

  function deriveFacilityCount() {
    var meta = state.meta || {};
    var s = (meta.stats && typeof meta.stats === 'object') ? meta.stats : {};
    var direct = ['facilities', 'facility_count', 'facilities_count', 'site_facilities', 'site_facilities_count', 'site_features', 'features_count', 'feature_count', 'props_count'];
    for (var i = 0; i < direct.length; i++) {
      var v = s[direct[i]];
      if (typeof v === 'number' && isFinite(v) && v > 0) return Math.round(v);
      if (v && typeof v === 'object' && typeof v.total === 'number' && v.total > 0) return Math.round(v.total);
    }
    // 非建筑语义节点计数：运动场地覆盖、入口构筑物、景观家具/绿篱等（不含每株树）
    var extras = 0;
    ['sports', 'signage', 'landscape', 'misc'].forEach(function (L) {
      var info = state.layers[L];
      if (!info) return;
      info.roots.forEach(function (r) {
        var items = (r.children && r.children.length) ? r.children : [r];
        items.forEach(function (it) {
          var hasGeo = false;
          it.traverse(function (o) { if (o.isMesh || o.isLine || o.isPoints) hasGeo = true; });
          if (!hasGeo) return;
          var nm = String(it.name || '').toLowerCase();
          var isTree = /^tree[_-]/.test(nm) || !!(it.userData && (it.userData.prototype || it.userData.source_point_id));
          if (!isTree) extras++;
        });
      });
    });
    var treeCount = toNumber(s.tree_instances !== undefined ? s.tree_instances : s.tree_instance_nodes);
    if (treeCount !== null && treeCount >= 0) {
      state._facilityDetail = { trees: Math.round(treeCount), extras: extras };
      state._facilitySource = 'tree_instances+semantic_features';
      return Math.round(treeCount) + extras;
    }
    // 多键合计（仅取明确件数类字段，避免重复）
    var leafKeys = ['trees', 'tree_count', 'shrubs', 'hedge_count', 'street_lights', 'light_poles', 'lights', 'lamps', 'signs', 'signage', 'signage_count', 'benches', 'bins', 'trash_bins', 'bollards', 'flagpoles'];
    var sum = 0, used = [];
    leafKeys.forEach(function (k) {
      if (typeof s[k] === 'number' && isFinite(s[k]) && s[k] > 0) { sum += s[k]; used.push(k); }
    });
    if (sum > 0) { state._facilitySource = used.join('+'); return Math.round(sum) + extras; }
    // 最后回退：非建筑图层的网格对象计数
    var n = 0;
    ['roads', 'terrain', 'landscape', 'sports', 'signage', 'misc'].forEach(function (L) {
      if (state.layers[L]) n += state.layers[L].meshCount;
    });
    state._facilitySource = 'mesh_objects';
    return n;
  }

  /* ---------------- 视角预设 ---------------- */
  var PRESET_DEFS = [
    { id: 'overview', idx: '01', label: '全校鸟瞰', wide: true },
    { id: 'gate', idx: '02', label: '南校门入口', wide: false },
    { id: 'courtyard', idx: '03', label: '教学核心院落', wide: false },
    { id: 'library', idx: '04', label: '图信中心近景', wide: false },
    { id: 'sports', idx: '05', label: '北校区体育区', wide: true },
    { id: 'west', idx: '06', label: '西区生活区', wide: false },
    { id: 'axis', idx: '07', label: '中轴人视', wide: false },
    { id: 'north', idx: '08', label: '北校区鸟瞰', wide: true }
  ];

  function viewTextOf(v) {
    return [(v.key || ''), (v.id || v.view_id || ''), (v.title || ''), (v.name || ''), (v.label || ''), (v.subtitle || '')].join(' ').toLowerCase();
  }
  function scoreView(kind, v) {
    var t = viewTextOf(v), k = String(v.key || v.id || '').toLowerCase();
    var s = 0;
    if (kind === 'overview') {
      if (/overview|overall|总览/.test(k)) s = Math.max(s, 100);
      if (/overview/.test(t)) s = Math.max(s, 92);
      if (/(全校|校园整体|整体|总览|全景).*(鸟瞰|俯瞰|图景|概览)|(鸟瞰|俯瞰).*(全校|校园|整体)/.test(t)) s = Math.max(s, 86);
      if (/全景|整体鸟瞰|校园鸟瞰|总览/.test(t)) s = Math.max(s, 70);
    } else if (kind === 'gate') {
      if (/south[_-]?entrance|south[_-]?gate|gate[_-]?entrance/.test(k)) s = Math.max(s, 100);
      if (/南校门|南门|南入口/.test(t)) s = Math.max(s, 86);
      if (/入口|校门|大门/.test(t) && /南/.test(t)) s = Math.max(s, 70);
    } else if (kind === 'courtyard') {
      if (/teaching[_-]?courtyard|teaching[_-]?court/.test(k)) s = Math.max(s, 100);
      if (/teaching[_-]?(axis|cluster|square|quad)/.test(k)) s = Math.max(s, 92);
      if (/教学.*(核心|院落|庭院|组团)|(核心|院落|庭院).*教学/.test(t)) s = Math.max(s, 90);
      if (/教学主楼|教学区|教学组团|教学.*双轴/.test(t)) s = Math.max(s, 78);
      if (/core[_-]?cluster/.test(k)) s = Math.max(s, 62);
      if (/核心.*组团|核心建筑/.test(t)) s = Math.max(s, 56);
    } else if (kind === 'library') {
      if (/library[_-]?(oblique|close|detail|near)/.test(k)) s = Math.max(s, 100);
      if (/图信|图书馆|library/.test(t)) s = Math.max(s, 48);
      if (/图信|图书馆|library/.test(t) && /斜视|近景|close|oblique|detail|特写/.test(t)) s = Math.max(s, 90);
      if (/library[_-]?front/.test(k)) s = Math.max(s, 44);
      if (/图信|图书馆|library/.test(t) && /正立面|主立面|front/.test(t)) s = Math.max(s, 40);
    } else if (kind === 'sports') {
      if (/north[_-]?sports/.test(k)) s = Math.max(s, 100);
      if (/体育区|北区.*体育|north.*sport/.test(t)) s = Math.max(s, 90);
      if (/体育馆|田径场|体育场|arena|gymnasium|stadium/.test(t)) s = Math.max(s, 46);
      if (/体育|sports?/.test(t)) s = Math.max(s, 34);
    } else if (kind === 'west') {
      if (/west[_-]?living|west[_-]?dorm/.test(k)) s = Math.max(s, 100);
      if (/西区.*(生活|宿舍)|生活区|west.*(living|dorm)/.test(t)) s = Math.max(s, 86);
    } else if (kind === 'axis') {
      if (/human[_-]?axis|eye[_-]?level/.test(k)) s = Math.max(s, 100);
      if (/人视|eye[_\s-]?level/.test(t)) s = Math.max(s, 80);
      if (/中轴/.test(t) && /人视|轴线|axis/.test(t)) s = Math.max(s, 66);
    } else if (kind === 'north') {
      if (/north[_-]?campus/.test(k)) s = Math.max(s, 100);
      if (/北校区/.test(t) && /鸟瞰|概览|overview|俯瞰|全景/.test(t)) s = Math.max(s, 86);
    }
    return s;
  }
  function extractPoint(p) {
    if (!p) return null;
    if (Array.isArray(p) && p.length >= 3) {
      var a = [Number(p[0]), Number(p[1]), Number(p[2])];
      return a.every(isFinite) ? a : null;
    }
    if (typeof p === 'object') {
      if (p.x !== undefined && p.y !== undefined && p.z !== undefined) {
        var o = [Number(p.x), Number(p.y), Number(p.z)];
        return o.every(isFinite) ? o : null;
      }
      if (p.east !== undefined && p.north !== undefined) {
        var u = [Number(p.east), Number(p.north), Number(p.up !== undefined ? p.up : (p.height !== undefined ? p.height : 0))];
        return u.every(isFinite) ? u : null;
      }
    }
    return null;
  }
  function extractViewPose(v, meta) {
    var cam = v.cam || v.camera || v.pose || {};
    var eyeArr = extractPoint(v.eye) || extractPoint(v.eye_three) || extractPoint(v.position) || extractPoint(cam.eye) || extractPoint(cam.position);
    var targetArr = extractPoint(v.target) || extractPoint(v.look_at) || extractPoint(v.lookAt) || extractPoint(v.lookat) || extractPoint(cam.target) || extractPoint(cam.look_at) || extractPoint(cam.lookAt);
    var spaceStr = [v.space, v.coord, v.coords, v.frame, v.coordinate_system, v.coordinate].filter(function (x) { return typeof x === 'string'; }).join(' ').toLowerCase();
    var isThree = null;
    if (eyeArr && targetArr) {
      if (/gltf|three|y[\s_-]?up/.test(spaceStr)) isThree = true;
      else if (/enu|world|east|z[\s_-]?up|wgs/.test(spaceStr)) isThree = false;
      else {
        // 启发式：three 坐标竖向为 y（小），world ENU 竖向为 z（小）
        var ay = Math.abs(targetArr[1]), az = Math.abs(targetArr[2]);
        isThree = az > ay * 1.3;
      }
    } else if (v.eye_world_enu && v.target_world_enu) {
      eyeArr = extractPoint(v.eye_world_enu); targetArr = extractPoint(v.target_world_enu); isThree = false;
    }
    if (!eyeArr || !targetArr) return null;
    var eye, target;
    if (isThree) { eye = new V3(eyeArr[0], eyeArr[1], eyeArr[2]); target = new V3(targetArr[0], targetArr[1], targetArr[2]); }
    else { eye = new V3(eyeArr[0], eyeArr[2], -eyeArr[1]); target = new V3(targetArr[0], targetArr[2], -targetArr[1]); }
    if (!isFinite(eye.x + eye.y + eye.z + target.x + target.y + target.z)) return null;
    if (eye.distanceToSquared(target) < 1) return null;
    var fov = toNumber(v.fov !== undefined ? v.fov : (cam.fov !== undefined ? cam.fov : 38));
    if (fov === null || fov < 15 || fov > 80) fov = 38;
    var refAspect = toNumber(v.ref_aspect !== undefined ? v.ref_aspect : (v.aspect !== undefined ? v.aspect : (v.width && v.height ? v.width / v.height : null)));
    if (refAspect === null || refAspect < 0.6 || refAspect > 3.2) refAspect = 1.6;
    return { eye: eye, target: target, fov: fov, spaceThree: isThree, refAspect: refAspect };
  }

  function unionBoxes(boxes) {
    var u = new THREE.Box3();
    boxes.forEach(function (b) { if (b && !b.isEmpty()) u.union(b); });
    return u;
  }
  function boxesFor(pred) {
    var arr = [];
    state.buildings.forEach(function (b) { if (pred(b) && state.bldBox.has(b.id)) arr.push(state.bldBox.get(b.id)); });
    return unionBoxes(arr);
  }
  function fallbackPoses() {
    var all = new THREE.Box3();
    state.bldBox.forEach(function (b) { all.union(b); });
    if (all.isEmpty()) all = state.overallBox.clone();
    var C = all.getCenter(new V3()), S = all.getSize(new V3()), gy = state.groundY;
    var R = Math.max(S.x, S.z, 30);
    var target0 = new V3(C.x, gy + clamp(S.y * 0.16, 2, 14), C.z);
    var poses = {};

    // 01 全校鸟瞰：自西南高空望向东北
    poses.overview = { eye: target0.clone().add(new V3(-R * 0.72, R * 0.84, R * 1.02)), target: target0.clone(), fov: 34, refAspect: 1.5 };

    function poseDir(dir, fill) {
      var r = Math.max(S.length() * 0.5, 12);
      var dist = r / Math.sin((36 * DEG) / 2) * (fill || 0.82);
      var c = all.getCenter(new V3());
      var t = new V3(C.x, gy + (c.y - gy) * 0.72, C.z);
      return { eye: t.clone().add(dir.clone().normalize().multiplyScalar(dist)), target: t, fov: 36, refAspect: 1.5 };
    }

    // 02 南校门入口
    var gateBox = boxesFor(function (b) {
      return /南门|南校门|南入口/.test(b.name + ' ' + b.short_name) || (/门卫|门房/.test(b.category + ' ' + b.name) && /南校区/.test(b.campus));
    });
    if (!gateBox.isEmpty()) {
      var gc = gateBox.getCenter(new V3());
      poses.gate = { eye: new V3(gc.x, gy + 2.1, gc.z + Math.max(26, S.z * 0.07)), target: new V3(gc.x, gy + 5.5, gc.z - 34), fov: 40, refAspect: 1.5, eyeLevel: true };
    } else poses.gate = poses.overview;

    // 03 教学核心院落
    var teachBox = boxesFor(function (b) {
      var s = (b.name + ' ' + b.short_name + ' ' + b.category);
      return /教学主楼|教学楼|教学区|教学核心/.test(s) || (b.campus.indexOf('南') >= 0 && /教学/.test(b.category + b.name) && /学生宿舍/.test(b.category) === false);
    });
    if (!teachBox.isEmpty()) {
      var tc = teachBox.getCenter(new V3()), ts = teachBox.getSize(new V3());
      var tr = Math.max(ts.length() * 0.5, 15);
      var tt = new V3(tc.x, gy + ts.y * 0.32 + 2, tc.z);
      var td = new V3(0.5, 0.64, 0.92).normalize();
      var tdist = tr / Math.sin((38 * DEG) / 2) * 0.86;
      poses.courtyard = { eye: tt.clone().add(td.multiplyScalar(tdist)), target: tt, fov: 38, refAspect: 1.5 };
    } else poses.courtyard = poses.overview;

    // 04 图信中心近景
    var libBox = boxesFor(function (b) {
      return /图信|图书馆/.test(b.name + ' ' + b.short_name + ' ' + b.category);
    });
    if (!libBox.isEmpty()) {
      var lc = libBox.getCenter(new V3()), ls = libBox.getSize(new V3());
      var lr = Math.max(ls.length() * 0.5, 8);
      var lt = new V3(lc.x, gy + clamp(ls.y * 0.46, 4, 26), lc.z);
      var ld = new V3(0.84, 0.42, 1.02).normalize();
      var ldist = lr / Math.sin((36 * DEG) / 2) * 0.94;
      poses.library = { eye: lt.clone().add(ld.multiplyScalar(ldist)), target: lt, fov: 36, refAspect: 1.5 };
    } else poses.library = poses.overview;

    // 05 北校区体育区
    var sportBox = boxesFor(function (b) {
      return /北校区/.test(b.campus) && /体育|田径|看台|球场|运动|体育馆/.test(b.name + ' ' + b.short_name + ' ' + b.category);
    });
    if (!sportBox.isEmpty()) {
      var sc = sportBox.getCenter(new V3()), ss = sportBox.getSize(new V3());
      var ext = Math.max(ss.x, ss.z, 40);
      var stg = new V3(sc.x, gy + Math.min(ss.y * 0.3, 16) + 2, sc.z);
      var sd = new V3(0.56, 0.72, 0.88).normalize();
      var sdist = ext * 1.25;
      poses.sports = { eye: stg.clone().add(sd.multiplyScalar(sdist)), target: stg, fov: 36, refAspect: 1.5 };
    } else poses.sports = poses.overview;

    // 06 西区生活区
    var westBox = boxesFor(function (b) {
      return /西区/.test(b.name + ' ' + b.short_name + ' ' + b.zone) && /南校区|^$/.test(b.campus) && !/东区/.test(b.name);
    });
    if (westBox.isEmpty()) {
      westBox = boxesFor(function (b) { return /南校区/.test(b.campus) && /宿舍|食堂|礼堂|生活服务/.test(b.category + ' ' + b.name + ' ' + b.short_name); });
    }
    if (!westBox.isEmpty()) {
      var wc = westBox.getCenter(new V3()), ws = westBox.getSize(new V3());
      var wext = Math.max(ws.x, ws.z, 40);
      var wt = new V3(wc.x, gy + Math.min(ws.y * 0.36, 18) + 2, wc.z);
      var wd = new V3(0.62, 0.66, 0.92).normalize();
      var wdist = Math.max(ws.length() * 0.5, 24) / Math.sin((38 * DEG) / 2) * 0.88;
      poses.west = { eye: wt.clone().add(wd.multiplyScalar(wdist)), target: wt, fov: 38, refAspect: 1.5 };
    } else poses.west = poses.overview;

    // 07 中轴人视
    if (!gateBox.isEmpty() && !libBox.isEmpty()) {
      var g2 = gateBox.getCenter(new V3()), l2 = libBox.getCenter(new V3());
      var dx = l2.x - g2.x, dz = l2.z - g2.z;
      var len = Math.max(1, Math.sqrt(dx * dx + dz * dz));
      var ux = dx / len, uz = dz / len;
      var eye2 = new V3(g2.x - ux * 5, gy + 1.7, g2.z - uz * 5);
      var tg2 = new V3(l2.x, gy + clamp((l2.y - gy) * 0.45, 8, 22), l2.z);
      poses.axis = { eye: eye2, target: tg2, fov: 42, refAspect: 1.35, eyeLevel: true };
    } else poses.axis = poses.overview;

    // 08 北校区鸟瞰
    var northBox = boxesFor(function (b) { return /北校区/.test(b.campus); });
    if (!northBox.isEmpty()) {
      var nc = northBox.getCenter(new V3()), ns = northBox.getSize(new V3());
      var nr = Math.max(ns.x, ns.z, 40);
      var nt = new V3(nc.x, gy + clamp(ns.y * 0.22, 3, 14), nc.z);
      var nd = new V3(-0.5, 0.72, 0.98).normalize();
      var ndist = nr * 1.35;
      poses.north = { eye: nt.clone().add(nd.multiplyScalar(ndist)), target: nt, fov: 36, refAspect: 1.5 };
    } else poses.north = poses.overview;

    return poses;
  }

  function buildPresets() {
    var fallback = fallbackPoses();
    var used = {};
    state.presets = PRESET_DEFS.map(function (def) {
      var pose = null, sourceView = null;
      var best = 0;
      state.rawViews.forEach(function (v, i) {
        if (used[i]) return;
        var sc = scoreView(def.id, v);
        if (sc > best) {
          var p = extractViewPose(v, state.meta);
          if (p) { best = sc; pose = p; sourceView = { index: i, key: v.key || '', title: v.title || v.name || '', score: sc }; }
        }
      });
      var fromMeta = false;
      if (pose && best >= 30) {
        used[sourceView.index] = true; fromMeta = true;
        pose.id = def.id; pose.label = def.label; pose.idx = def.idx; pose.wide = def.wide;
        pose.source = 'meta:' + sourceView.key;
        // metadata 机位多为宽幅构图（16:10）：在更窄的舞台中按水平视场等比后拉
        pose.refAspect = pose.refAspect || 1.6;
      } else {
        var f = fallback[def.id] || fallback.overview;
        pose = { eye: f.eye.clone(), target: f.target.clone(), fov: f.fov, refAspect: f.refAspect || 1.3, eyeLevel: !!f.eyeLevel, id: def.id, label: def.label, idx: def.idx, wide: def.wide, source: 'fallback' };
      }
      pose.id = def.id; pose.label = def.label; pose.idx = def.idx; pose.wide = def.wide; pose.fromMeta = fromMeta;
      // 南校门入口：metadata 的 south_gate_axis 为超宽远眺构图，在 4:3/竖屏舞台里校门过小。
      // 依据 metadata 的 EN-01 南校门锚点重新取中轴近景机位（仍为模型米制坐标；无锚点时保留原机位）。
      if (def.id === 'gate') {
        var anc = state.meta && state.meta.anchors && state.meta.anchors.south_gate_EN01_enu_m;
        if (Array.isArray(anc) && anc.length >= 2 && isFinite(anc[0]) && isFinite(anc[1])) {
          var gx = +anc[0], gz = -(+anc[1]); // ENU (东,北) → three (x, -z)
          var gy = state.groundY;
          pose.eye = new V3(gx + 3.6, gy + 7.0, gz + 52.9);
          pose.target = new V3(gx + 6.6, gy + 8.0, gz - 9.1);
          pose.fov = 52;
          pose.refAspect = 1.0;
          pose.pullCap = 1.28;
          pose.source = 'anchor:EN-01';
          pose.fromMeta = true;
        }
      }
      return pose;
    });
  }

  function fitScaleFor(p, aspect) {
    // 保持 metadata 宽幅构图的水平视场：aspect 小于参考宽高比时按比例后拉；
    // 竖屏手机设上限，避免模型缩得过小，同时仍保留主体完整。
    var ref = p.refAspect || 1.6;
    if (aspect >= ref - 0.01) return 1;
    var k = ref / Math.max(0.25, aspect);
    var cap = p.wide ? 3.05 : 2.75;
    if (p.pullCap) cap = Math.min(cap, p.pullCap);
    return Math.min(cap, k);
  }
  function resolvedPose(p) {
    var eye = p.eye.clone(), target = p.target.clone();
    var k = fitScaleFor(p, state.viewAspect || 1);
    if (k > 1.012) {
      if (p.eyeLevel || (eye.y < state.groundY + 8 && target.y > eye.y + 1.5)) {
        eye.x = target.x + (eye.x - target.x) * k;
        eye.z = target.z + (eye.z - target.z) * k;
      } else {
        eye = target.clone().add(eye.clone().sub(target).multiplyScalar(k));
      }
    }
    return { eye: eye, target: target, fov: p.fov || 38 };
  }
  function flyToPose(eye, target, fov, duration) {
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!duration || duration <= 0 || reduce) { flight = null; camera.position.copy(eye); controls.target.copy(target); if (fov) { camera.fov = fov; camera.updateProjectionMatrix(); } camera.lookAt(target); controls.update(); clampCamera(); return; }
    flight = {
      fromPos: camera.position.clone(), toPos: eye.clone(),
      fromTarget: controls.target.clone(), toTarget: target.clone(),
      fromFov: camera.fov, toFov: fov || camera.fov,
      t0: performance.now(), dur: duration
    };
  }
  function updateFlight(now) {
    if (!flight) return;
    var t = clamp((now - flight.t0) / flight.dur, 0, 1);
    var e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    camera.position.lerpVectors(flight.fromPos, flight.toPos, e);
    controls.target.lerpVectors(flight.fromTarget, flight.toTarget, e);
    camera.fov = flight.fromFov + (flight.toFov - flight.fromFov) * e;
    camera.updateProjectionMatrix();
    camera.lookAt(controls.target);
    if (t >= 1) {
      var fovDone = flight.toFov;
      flight = null;
      camera.fov = fovDone; camera.updateProjectionMatrix();
      controls.update();
    }
  }
  function clampCamera() {
    var minY = state.groundY + 0.45;
    if (camera.position.y < minY) camera.position.y = minY;
    if (controls.target.y < state.groundY + 0.15) controls.target.y = state.groundY + 0.15;
  }

  function markActivePreset(id) {
    var btns = dom.presetGrid.querySelectorAll('.preset-btn');
    btns.forEach(function (btn) {
      var on = btn.dataset.preset === id;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function setCrumb(idx, name) {
    dom.viewIndex.textContent = idx;
    dom.viewName.textContent = name;
  }
  function applyPreset(id, opts) {
    opts = opts || {};
    var p = null;
    for (var i = 0; i < state.presets.length; i++) if (state.presets[i].id === id) { p = state.presets[i]; break; }
    if (!p) return;
    state.activePreset = id;
    markActivePreset(id);
    setCrumb(p.idx, p.label);
    var pose = resolvedPose(p);
    pose.eye.y = Math.max(pose.eye.y, state.groundY + 0.6);
    flyToPose(pose.eye, pose.target, pose.fov, opts.instant ? 0 : 1050);
  }
  function focusBuilding(id, duration) {
    var box = state.bldBox.get(id);
    if (!box || box.isEmpty()) return false;
    var center = box.getCenter(new V3()), size = box.getSize(new V3());
    var r = Math.max(size.length() * 0.5, 4);
    var focusFov = 36;
    var dist = r / Math.sin((focusFov * DEG) / 2) * 1.28;
    dist = Math.max(dist, 14);
    // 窄屏时适度拉远，保证建筑宽度完整并留出呼吸空间
    var aspect = state.viewAspect || 1;
    if (aspect < 1.0) dist *= Math.min(1.72, Math.pow(1.0 / aspect, 0.62));
    var curOff = camera.position.clone().sub(controls.target);
    if (curOff.lengthSq() < 1e-6) curOff.set(0.6, 0.6, 0.8);
    curOff.normalize();
    var elev = Math.asin(clamp(curOff.y, -1, 1));
    var azim = Math.atan2(curOff.x, curOff.z);
    var e2 = clamp(elev, 0.34, 0.86);
    var dir = new V3(Math.sin(azim) * Math.cos(e2), Math.sin(e2), Math.cos(azim) * Math.cos(e2));
    var target = center.clone();
    var eye = target.clone().add(dir.multiplyScalar(dist));
    eye.y = Math.max(eye.y, state.groundY + 1.2);
    flyToPose(eye, target, focusFov, duration === undefined ? 900 : duration);
    return true;
  }

  /* ============================================================
     四、选中、高亮与拾取
     ============================================================ */
  function clearHighlight() {
    highlight.saved.forEach(function (s) { s.mesh.material = s.orig; });
    highlight.saved = [];
    highlight.clones.forEach(function (m) { if (m && m.dispose) m.dispose(); });
    highlight.clones = [];
    if (highlight.helper) {
      scene.remove(highlight.helper);
      if (highlight.helper.geometry) highlight.helper.geometry.dispose();
      if (highlight.helper.material) highlight.helper.material.dispose();
      highlight.helper = null;
    }
    highlight.id = null;
  }
  function applyHighlight(id) {
    clearHighlight();
    var meshes = state.bldMeshes.get(id) || [];
    if (!meshes.length) return;
    var cloneMap = new Map();
    var emissiveColor = new THREE.Color(0xd9a05a);
    meshes.forEach(function (mesh) {
      var orig = mesh.material;
      if (!orig) return;
      function cloneMat(m) {
        if (!m || !m.clone) return m;
        if (cloneMap.has(m)) return cloneMap.get(m);
        var c = m.clone();
        if (c.emissive && c.emissive.isColor) {
          c.emissive.copy(emissiveColor);
          c.emissiveIntensity = 0.22;
        } else if (c.color && c.color.isColor) {
          c.color.lerp(emissiveColor, 0.22);
        }
        if (c.metalness !== undefined) c.metalness = Math.min(c.metalness, 0.5);
        cloneMap.set(m, c);
        highlight.clones.push(c);
        return c;
      }
      var next = Array.isArray(orig) ? orig.map(cloneMat) : cloneMat(orig);
      highlight.saved.push({ mesh: mesh, orig: orig });
      mesh.material = next;
    });
    var box = state.bldBox.get(id);
    if (box) {
      var hb = box.clone().expandByScalar(0.35);
      var helper = new THREE.Box3Helper(hb, 0xb07a43);
      if (helper.material) {
        helper.material.depthTest = false;
        helper.material.transparent = true;
        helper.material.opacity = 0.95;
        helper.material.toneMapped = false;
      }
      helper.renderOrder = 999;
      helper.frustumCulled = false;
      scene.add(helper);
      highlight.helper = helper;
    }
    highlight.id = id;
  }
  function gradeOf(v) {
    if (v === null || v === undefined) return 'U';
    var s = String(v).trim().toUpperCase();
    if (/^[ABCD]$/.test(s)) return s;
    var m = s.match(/^([ABCD])(?:\b|[^A-Z])/);
    if (m) return m[1];
    return 'U';
  }
  var GRADE_DESC = {
    A: '官方图纸、测绘或现场核实，对象匹配明确',
    B: '官方照片、官方介绍或多个可靠来源交叉印证',
    C: '单一可靠来源，或由可辨识影像推断',
    D: '仅有地图轮廓、比例估算或程序化简化',
    U: '资料未给出该项等级'
  };
  function statusMeta(status) {
    var s = normSpaces(status);
    if (/可靠|已核实|核实通过|已确认|verified|reliable/i.test(s) && !/待核实|未核实/.test(s)) return { cls: 'status-ok', label: s || '可靠' };
    if (/推定|推测|推断|presum|infer/i.test(s)) return { cls: 'status-warn', label: s || '推定' };
    return { cls: 'status-neutral', label: s || '待核实' };
  }
  function renderSourcesChips(container, b) {
    if (!b.sources || !b.sources.length) return;
    var chips = h('div', { class: 'source-chips' });
    b.sources.slice(0, 16).forEach(function (s) {
      chips.append(h('span', { class: 'source-chip', title: s.title || s.label, text: s.label }));
    });
    if (b.sources.length > 16) chips.append(h('span', { class: 'source-chip', text: '+' + (b.sources.length - 16) }));
    container.append(chips);
  }

  function renderOverview() {
    var wrap = h('div', { class: 'overview' });
    wrap.append(
      h('div', { class: 'info-rule' }),
      h('div', { class: 'info-overline', text: 'CAMPUS OVERVIEW · 杭州拱宸桥校区' }),
      h('h2', { class: 'info-title', text: '南北两校区 · 三维示意总览' })
    );
    var lede = h('p', { class: 'info-lede' });
    lede.append(
      '本页以公开地图轮廓与公开资料为线索，对', h('b', { text: '浙江树人学院杭州拱宸桥校区' }),
      '的建筑、道路、体育与景观场地进行低细节、可交互的三维复原示意。全部几何为程序化简化模型，',
      h('b', { text: '不是测绘成果' }), '，也不代表校方正式资产台账或竣工验收资料。'
    );
    wrap.append(lede);

    var sec1 = h('div', { class: 'info-section' });
    sec1.append(h('h3', { class: 'info-section-title' }, '证据等级', h('span', { text: 'EVIDENCE GRADES' })));
    var legend = h('div', { class: 'legend-list' });
    [['A', '官方图纸、测绘或现场核实，对象匹配明确'],
     ['B', '官方照片、官方介绍或多个可靠来源交叉印证'],
     ['C', '单一可靠来源，或由可辨识影像推断'],
     ['D', '地图轮廓、比例估算或程序化简化']].forEach(function (g) {
      var item = h('div', { class: 'legend-item' });
      item.append(h('span', { class: 'grade-badge grade-' + g[0], text: g[0] }), h('div', { class: 'grade-desc' }, h('b', { text: g[0] + ' 级' }), g[1]));
      legend.append(item);
    });
    sec1.append(legend);
    sec1.append(h('p', { class: 'fineprint', text: '名称、轮廓、层数、高度、立面分别独立评定，不用一项的可信度替代另一项。' }));
    wrap.append(sec1);

    var sec2 = h('div', { class: 'info-section' });
    sec2.append(h('h3', { class: 'info-section-title' }, '模型统计', h('span', { text: 'AT A GLANCE' })));
    var dl = h('dl', { class: 'kv-list' });
    function kv(k, v, mono) {
      dl.append(h('dt', { text: k }), h('dd', { class: mono ? 'mono' : '', text: v }));
    }
    kv('建模范围', state.stats.buildingsFound + ' 栋建筑单体 · 南、北两校区及周边场地');
    kv('三角面数', fmtInt(state.stats.triangles) + ' 面（含实例化构件，几何实测）', true);
    var facText = fmtInt(state.stats.facilities) + ' 件';
    if (state._facilityDetail) facText += ' · 乔木 ' + fmtInt(state._facilityDetail.trees) + ' 株 + 场地 / 入口 / 景观构件 ' + fmtInt(state._facilityDetail.extras) + ' 组';
    else facText += ' · 景观与场地构件';
    kv('场地设施', facText);
    kv('场景网格', state.stats.meshObjects + ' 个网格对象 · ' + state.stats.materials + ' 种材质');
    kv('单位与坐标', '米（m）· +X 东 / +Y 北 / +Z 上（模型世界）');
    kv('资料日期', '2026-12-24（公开来源访问日期）');
    kv('成果性质', '资料复原示意 · 非测绘成果');
    sec2.append(dl);
    wrap.append(sec2);

    var sec3 = h('div', { class: 'info-section' });
    sec3.append(h('h3', { class: 'info-section-title' }, '读图与交互', h('span', { text: 'HOW TO READ' })));
    var p3 = h('p', { class: 'info-prose' });
    p3.append('左侧「视角导航」提供全校鸟瞰、南校门入口、教学核心院落、图信中心近景、北校区体育区、西区生活区等预设机位；「图层与显示」可单独开关建筑、道路铺装、地形、景观、体育设施与标识设施。');
    sec3.append(p3);
    wrap.append(sec3);

    var note = h('div', { class: 'overview-note' });
    note.append(h('b', { text: '读图提示 · ' }), '点击场景中的建筑、左侧名录或搜索框选中条目，即可在此查看该建筑的编号、类别、所属校区、层数 / 估高、分项证据等级、来源摘要与待核实提示；按 Esc 或点击空白处取消选择。');
    wrap.append(note);

    var foot = h('div', { class: 'overview-foot' });
    foot.append(h('span', { class: 'seal' }, h('i'), '单文件离线 · 无外部请求'), h('span', { text: '资料复原示意（非测绘）' }));
    wrap.append(foot);

    dom.infoBody.replaceChildren(wrap);
    dom.infoBody.scrollTop = 0;
  }

  function renderDetail(b) {
    var ev = b.evidence || {};
    var st = statusMeta(b.status);
    var wrap = h('div', { class: 'detail' });

    var top = h('div', { class: 'detail-top' });
    top.append(h('span', { class: 'detail-id', text: b.rawId || b.id }), h('span', { class: 'status-chip ' + st.cls, text: st.label }));
    if (b.name_status && b.name_status !== b.status && String(b.status).indexOf(b.name_status) < 0 && String(b.name_status).indexOf(String(b.status)) < 0) {
      top.append(h('span', { class: 'status-chip status-neutral', text: '名称：' + b.name_status }));
    }
    wrap.append(top);

    wrap.append(h('h2', { class: 'detail-name', text: b.name }));

    var tags = h('div', { class: 'tag-row' });
    if (b.category) tags.append(h('span', { class: 'tag tag-cat', text: b.category }));
    if (b.campus) tags.append(h('span', { class: 'tag', text: b.campus }));
    if (b.zone && b.zone !== b.campus) tags.append(h('span', { class: 'tag tag-zone', text: b.zone }));
    if (tags.childNodes.length) wrap.append(tags);

    // 层数 / 高度
    var metrics = h('div', { class: 'metric-grid' });
    function metricCard(label, valueMain, unit, note, tbd) {
      var card = h('div', { class: 'metric' });
      card.append(h('div', { class: 'metric-label', text: label }));
      var val = h('div', { class: 'metric-value' + (tbd ? ' is-tbd' : '') });
      val.append(valueMain);
      if (unit && !tbd) val.append(h('small', { text: unit }));
      card.append(val);
      card.append(h('div', { class: 'metric-note', text: note }));
      return card;
    }
    var lv = b.levelsNumber, ht = b.heightNumber;
    metrics.append(metricCard('层数（示意）', lv === null || lv === undefined ? '待核实' : String(Math.round(lv)), '层', '非实测 · 分项证据 ' + gradeOf(ev.levels) + ' 级', lv === null || lv === undefined));
    metrics.append(metricCard('示意高度', ht === null || ht === undefined ? '待核实' : '≈' + fmtHeight(ht), 'm', '非实测 · 分项证据 ' + gradeOf(ev.height) + ' 级', ht === null || ht === undefined));
    wrap.append(metrics);

    // 分项证据
    var secEv = h('div', { class: 'info-section' });
    secEv.append(h('h3', { class: 'info-section-title' }, '证据等级 · 分项评定', h('span', { text: 'EVIDENCE' })));
    var grid = h('div', { class: 'ev-grid' });
    [['name', '名称'], ['footprint', '轮廓'], ['levels', '层数'], ['height', '高度'], ['facade', '立面']].forEach(function (kvDef) {
      var key = kvDef[0], label = kvDef[1];
      var g = gradeOf(ev[key]);
      var card = h('div', {
        class: 'ev-card', tabindex: '0',
        title: label + '证据等级 ' + (g === 'U' ? '未给出' : g + ' 级') + '：' + GRADE_DESC[g],
        'aria-label': label + '证据等级 ' + (g === 'U' ? '未给出' : g + ' 级') + '：' + GRADE_DESC[g]
      });
      card.append(h('span', { class: 'grade-badge grade-' + g, text: g === 'U' ? '—' : g }), h('span', { class: 'ev-key', text: label }));
      grid.append(card);
    });
    secEv.append(grid);
    secEv.append(h('p', { class: 'fineprint', text: 'A 官方图纸 / 现场核实 · B 官方照片或多源交叉印证 · C 单一可靠来源或影像推断 · D 轮廓 / 比例估算或程序化简化。各项独立评定。' }));
    wrap.append(secEv);

    // 来源摘要
    var secSrc = h('div', { class: 'info-section' });
    secSrc.append(h('h3', { class: 'info-section-title' }, '来源摘要', h('span', { text: 'SOURCE NOTE' })));
    secSrc.append(h('p', { class: 'info-prose', text: b.summary || '该条目暂无来源摘要，请以分项证据等级、关联来源与项目报告为准。' }));
    renderSourcesChips(secSrc, b);
    wrap.append(secSrc);

    // 待核实提示
    var secWarn = h('div', { class: 'info-section' });
    secWarn.append(h('h3', { class: 'info-section-title' }, '待核实提示', h('span', { text: 'TO VERIFY' })));
    var notes = b.notes && b.notes.length ? b.notes.filter(function (t) { return normSpaces(t) !== normSpaces(b.status); }) : [];
    var pendingStatus = st.cls !== 'status-ok';
    var calloutText = notes.join(' ');
    if (pendingStatus && !/待核|未获|未核|推定|示意/.test(calloutText)) calloutText = '本条目尚未获得官方图纸或现场资料核实。' + (calloutText ? ' ' + calloutText : '');
    if (!calloutText) calloutText = pendingStatus
      ? '该条目信息尚待核实，名称、层数、高度与立面细节请以校方正式资料为准。'
      : '模型按公开资料复原，细部构造未逐项核验，仅作示意，不构成竣工或测绘依据。';
    var callout = h('div', { class: 'callout ' + (pendingStatus || notes.length ? 'callout-warn' : 'callout-plain'), text: calloutText });
    secWarn.append(callout);
    wrap.append(secWarn);

    // 定位与说明
    var secLoc = h('div', { class: 'info-section' });
    secLoc.append(h('h3', { class: 'info-section-title' }, '定位与说明', h('span', { text: 'LOCATION & NOTES' })));
    var dl = h('dl', { class: 'kv-list' });
    function kv(k, v, mono) {
      if (v === null || v === undefined || v === '') v = '—';
      dl.append(h('dt', { text: k }), h('dd', { class: mono ? 'mono' : '', text: String(v) }));
    }
    kv('模型编号', b.rawId || b.id, true);
    kv('所属校区', b.campus);
    kv('所在分区', b.zone);
    kv('名称状态', b.name_status || '—');
    kv('台账状态', b.status);
    kv('关联来源', b.sources && b.sources.length ? b.sources.map(function (s) { return s.label; }).join(' · ') : '—', true);
    if (b.area_m2 !== null && b.area_m2 !== undefined && b.area_m2 > 0) kv('基底面积', fmtInt(b.area_m2) + ' ㎡（轮廓投影，示意）');
    if (Array.isArray(b.centroid) && b.centroid.length >= 2 && isFinite(Number(b.centroid[0])) && isFinite(Number(b.centroid[1]))) {
      kv('局部位移', '东 ' + Number(b.centroid[0]).toFixed(1) + ' m / 北 ' + Number(b.centroid[1]).toFixed(1) + ' m', true);
    }
    secLoc.append(dl);
    wrap.append(secLoc);

    if (!b._fromGlb && !state.bldBox.has(b.id)) {
      wrap.append(h('div', { class: 'callout callout-plain', style: 'margin-top:12px', text: '该条目在当前三维模型中暂无对应几何体，仅显示档案信息。' }));
    }

    var actions = h('div', { class: 'detail-actions' });
    var btnFocus = h('button', { type: 'button', class: 'btn btn-ghost', text: '◎ 重新聚焦' });
    btnFocus.addEventListener('click', function () {
      if (state.bldBox.has(b.id)) focusBuilding(b.id, 900);
      else showToast('该条目暂无三维几何体，无法聚焦');
    });
    var btnClear = h('button', { type: 'button', class: 'btn btn-solid', text: '取消选择 · Esc' });
    btnClear.addEventListener('click', function () { clearSelection(); });
    actions.append(btnFocus, btnClear);
    wrap.append(actions);
    wrap.append(h('p', { class: 'detail-caption', text: '以上为三维复原示意档案，不构成测绘、产权或工程依据。选中建筑以暖赭色柔光与细线包围框提示，不改变模型原材质。' }));

    dom.infoBody.replaceChildren(wrap);
    dom.infoBody.scrollTop = 0;
  }

  function updatePin() {
    if (!state.selectedId) { dom.selectionPin.hidden = true; return; }
    if (!state.layerVisibility.buildings) { dom.selectionPin.hidden = true; return; }
    var box = state.bldBox.get(state.selectedId);
    if (!box || box.isEmpty()) { dom.selectionPin.hidden = true; return; }
    var p = box.getCenter(new V3());
    p.y = box.max.y + 0.5;
    p.project(camera);
    if (p.z < -1 || p.z > 1) { dom.selectionPin.hidden = true; return; }
    var x = (p.x * 0.5 + 0.5) * state.viewW;
    var y = (-p.y * 0.5 + 0.5) * state.viewH;
    if (x < -30 || x > state.viewW + 30 || y < 10 || y > state.viewH + 30) { dom.selectionPin.hidden = true; return; }
    dom.selectionPin.hidden = false;
    dom.selectionPin.style.left = x.toFixed(1) + 'px';
    dom.selectionPin.style.top = (y - 8).toFixed(1) + 'px';
  }

  function selectBuilding(id, opts) {
    opts = opts || {};
    var b = state.bldById.get(id);
    if (!b) return false;
    if (state.selectedId === id) {
      // 再次选择：保证面板开启并重新聚焦
      setPanel('right', true);
      setCrumb('◎', '聚焦 · ' + (b.short_name || b.name));
      if (opts.focus !== false && state.bldBox.has(id)) focusBuilding(id, 800);
      return true;
    }
    state.selectedId = id;
    dom.pinName.textContent = b.short_name || b.name;
    dom.pinId.textContent = b.rawId || b.id;
    applyHighlight(id);
    renderDetail(b);
    updateListActive(id, true);
    setPanel('right', true);
    if (modeOf(window.innerWidth) === 'mobile') document.body.classList.remove('left-open');
    syncToggleAria();
    if (modeOf(window.innerWidth) === 'mobile') resizeView();
    setCrumb('◎', '聚焦 · ' + (b.short_name || b.name));
    if (opts.focus !== false && state.bldBox.has(id)) focusBuilding(id, 900);
    return true;
  }
  function clearSelection() {
    if (!state.selectedId) {
      if (modeOf(window.innerWidth) === 'mobile') { setPanel('right', false); }
      return;
    }
    state.selectedId = null;
    clearHighlight();
    dom.selectionPin.hidden = true;
    updateListActive(null, false);
    renderOverview();
    var p = currentPreset();
    if (p) setCrumb(p.idx, p.label);
    if (modeOf(window.innerWidth) === 'mobile') setPanel('right', false);
  }
  function currentPreset() {
    for (var i = 0; i < state.presets.length; i++) if (state.presets[i].id === state.activePreset) return state.presets[i];
    return null;
  }
  function isObjectVisible(obj) {
    var n = obj;
    while (n) { if (!n.visible) return false; n = n.parent; }
    return true;
  }
  function pickBuildingAt(clientX, clientY) {
    if (!state.pickables.length) return null;
    var rect = dom.sceneCanvas.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) return null;
    var ndc = new V2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
    if (ndc.x < -1 || ndc.x > 1 || ndc.y < -1 || ndc.y > 1) return null;
    raycaster.setFromCamera(ndc, camera);
    var hits = raycaster.intersectObjects(state.pickables, false);
    for (var i = 0; i < hits.length; i++) {
      var o = hits[i].object;
      if (!isObjectVisible(o)) continue;
      var id = state.meshToBld.get(o) || o.userData.__hzBldId;
      if (id && state.bldById.has(id)) return id;
    }
    return null;
  }

  /* ============================================================
     五、界面构建与事件
     ============================================================ */
  var LAYER_DEFS = [
    { id: 'buildings', label: '建筑', color: '#a9743f', title: '建筑单体与附属构筑（模型单体）' },
    { id: 'roads', label: '道路铺装', color: '#7e8986', title: '校园道路、城市道路、广场与铺装' },
    { id: 'terrain', label: '地形', color: '#9b8767', title: '地形底盘与基底' },
    { id: 'landscape', label: '景观', color: '#5f7d5d', title: '树木、绿化、景观与水景' },
    { id: 'sports', label: '体育设施', color: '#4f7a6c', title: '田径场、球场与体育场地' },
    { id: 'signage', label: '标识设施', color: '#b9854f', title: '入口构筑物、门廊与标识设施' },
    { id: 'misc', label: '其他构件', color: '#9a958a', title: '未归入上述图层的其余模型构件' }
  ];

  function modeOf(w) { return w <= 760 ? 'mobile' : (w <= 1180 ? 'tablet' : 'desktop'); }
  function syncToggleAria() {
    dom.toggleLeft.setAttribute('aria-expanded', document.body.classList.contains('left-open') ? 'true' : 'false');
    dom.toggleRight.setAttribute('aria-expanded', document.body.classList.contains('right-open') ? 'true' : 'false');
  }
  function setPanel(which, open) {
    if (which === 'left') {
      document.body.classList.toggle('left-open', !!open);
      if (open && modeOf(window.innerWidth) === 'mobile') document.body.classList.remove('right-open');
    } else {
      document.body.classList.toggle('right-open', !!open);
    }
    syncToggleAria();
    if (modeOf(window.innerWidth) === 'mobile') resizeView();
  }
  function initLayout() {
    var m = modeOf(window.innerWidth);
    state.lastMode = m;
    document.body.classList.toggle('left-open', m !== 'mobile');
    document.body.classList.toggle('right-open', m === 'desktop');
    syncToggleAria();
  }
  function handleModeChange() {
    var m = modeOf(window.innerWidth);
    if (m === state.lastMode) return;
    state.lastMode = m;
    if (m === 'mobile') { document.body.classList.remove('left-open'); document.body.classList.remove('right-open'); }
    else if (m === 'tablet') { document.body.classList.add('left-open'); document.body.classList.toggle('right-open', !!state.selectedId); }
    else { document.body.classList.add('left-open'); document.body.classList.add('right-open'); }
    syncToggleAria();
  }

  function buildPresetUI() {
    dom.presetGrid.replaceChildren();
    state.presets.forEach(function (p) {
      var btn = h('button', { type: 'button', class: 'preset-btn', 'data-preset': p.id, 'aria-pressed': 'false', title: p.label + '（预设机位）' });
      btn.append(h('span', { class: 'p-idx', text: p.idx }), h('span', { class: 'p-label', text: p.label }));
      btn.addEventListener('click', function () {
        applyPreset(p.id);
        if (modeOf(window.innerWidth) === 'mobile') setPanel('left', false);
      });
      dom.presetGrid.append(btn);
    });
  }

  function layerMetaText(def) {
    var L = state.layers[def.id];
    if (!L || !L.roots.length) return '模型未含';
    if (def.id === 'buildings') return state.stats.buildingsFound + ' 单体';
    return L.meshCount + ' 网格';
  }
  function setLayerVisibility(id, visible) {
    var L = state.layers[id];
    if (!L) return;
    L.roots.forEach(function (r) { r.visible = !!visible; });
    state.layerVisibility[id] = !!visible;
    if (id === 'buildings' && !visible && state.selectedId) clearSelection();
    syncShadowCatcher();
  }
  function buildLayersUI() {
    dom.layerList.replaceChildren();
    LAYER_DEFS.forEach(function (def) {
      var L = state.layers[def.id];
      var available = !!(L && L.roots.length);
      if (def.id === 'misc' && !available) return;
      var row = h('label', { class: 'layer-row' + (available ? '' : ' disabled'), title: def.title + (available ? ' · ' + layerMetaText(def) : ' · 当前模型未包含此图层') });
      var input = h('input', { type: 'checkbox', 'data-layer': def.id, 'aria-label': '显示或隐藏' + def.label });
      input.checked = available;
      if (!available) input.disabled = true;
      input.addEventListener('change', function () {
        if (input.disabled) return;
        setLayerVisibility(def.id, input.checked);
      });
      row.append(input, h('span', { class: 'layer-check' }), h('span', { class: 'layer-dot', style: 'background:' + def.color }), h('span', { class: 'layer-name', text: def.label }), h('span', { class: 'layer-meta', text: layerMetaText(def) }));
      dom.layerList.append(row);
    });
    var sep = h('div', { class: 'layer-sep' });
    var srow = h('label', { class: 'layer-row shadow-row', title: '柔和日光与地面投影；关闭可提升低配设备流畅度' });
    var sinput = h('input', { type: 'checkbox', id: 'shadowToggle', 'aria-label': '显示或隐藏日光阴影' });
    sinput.checked = true;
    sinput.addEventListener('change', function () {
      state.shadowOn = sinput.checked;
      if (sunLight) sunLight.castShadow = state.shadowOn;
      syncShadowCatcher();
    });
    srow.append(sinput, h('span', { class: 'layer-check' }), h('span', { class: 'layer-dot' }), h('span', { class: 'layer-name', text: '日光阴影' }), h('span', { class: 'layer-meta', text: '柔和投影' }));
    dom.layerList.append(sep, srow);
  }

  function normalizeSearch(s) { return String(s || '').toLowerCase().replace(/\s+/g, ' ').trim(); }
  function filteredBuildings() {
    var q = normalizeSearch(state.searchQuery);
    if (!q) return state.buildings.slice();
    var tokens = q.split(' ').filter(Boolean);
    return state.buildings.filter(function (b) {
      var hay = normalizeSearch([b.id, b.rawId, b.name, b.short_name, b.category, b.campus, b.zone, b.status, b.name_status].join(' '));
      for (var i = 0; i < tokens.length; i++) if (hay.indexOf(tokens[i]) < 0) return false;
      return true;
    });
  }
  function renderBuildingList() {
    var list = filteredBuildings();
    var total = state.buildings.length;
    dom.indexCount.textContent = list.length + ' / ' + total;
    dom.buildingList.replaceChildren();
    var q = state.searchQuery;
    dom.clearSearch.classList.toggle('visible', !!q);
    if (!list.length) {
      dom.buildingList.append(h('div', { class: 'bld-empty' }, h('b', { text: '未找到匹配建筑' }), '可尝试建筑名称、类别或编号片段，例如“图信中心”。'));
      return;
    }
    if (state.listCursor >= list.length) state.listCursor = 0;
    list.forEach(function (b, idx) {
      var active = b.id === state.selectedId;
      var btn = h('button', { type: 'button', class: 'building-item' + (active ? ' active' : '') + (idx === state.listCursor ? ' cursor' : ''), role: 'option', 'aria-selected': active ? 'true' : 'false', 'data-id': b.id, title: b.name + ' · ' + (b.rawId || b.id) });
      var main = h('span', { class: 'bld-main' }, h('span', { class: 'bld-name', text: b.name }), h('span', { class: 'bld-id', text: b.rawId || b.id }));
      btn.append(main, h('span', { class: 'bld-cat', text: b.category || '未分类' }));
      btn.addEventListener('click', function () { state.listCursor = idx; selectBuilding(b.id, { focus: true }); });
      btn.addEventListener('mouseenter', function () { state.listCursor = idx; });
      dom.buildingList.append(btn);
    });
    var cur = dom.buildingList.querySelector('.building-item.active') || dom.buildingList.querySelector('.building-item.cursor');
    if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: 'nearest' });
  }
  function updateListActive(id, scroll) {
    var items = dom.buildingList.querySelectorAll('.building-item');
    items.forEach(function (it) {
      var on = it.dataset.id === id;
      it.classList.toggle('active', on);
      it.setAttribute('aria-selected', on ? 'true' : 'false');
      if (on && scroll && it.scrollIntoView) it.scrollIntoView({ block: 'nearest' });
    });
  }
  function buildStatsUI() {
    dom.statBuildings.textContent = String(state.stats.buildingsFound);
    dom.statFacilities.textContent = fmtInt(state.stats.facilities);
    dom.statTriangles.textContent = fmtInt(state.stats.triangles);
  }
  function refreshUIAfterLoad() {
    buildPresetUI();
    buildLayersUI();
    renderBuildingList();
    buildStatsUI();
    renderOverview();
    dom.searchInput.value = '';
    dom.searchInput.disabled = false;
  }

  function bindEvents() {
    dom.toggleLeft.addEventListener('click', function () {
      setPanel('left', !document.body.classList.contains('left-open'));
    });
    dom.toggleRight.addEventListener('click', function () {
      setPanel('right', !document.body.classList.contains('right-open'));
    });
    dom.closeInfo.addEventListener('click', function () { setPanel('right', false); });
    dom.drawerBackdrop.addEventListener('click', function () { setPanel('left', false); });

    dom.searchInput.addEventListener('input', function () {
      state.searchQuery = dom.searchInput.value;
      state.listCursor = 0;
      renderBuildingList();
    });
    dom.clearSearch.addEventListener('click', function () {
      dom.searchInput.value = ''; state.searchQuery = ''; state.listCursor = 0; renderBuildingList(); dom.searchInput.focus();
    });
    dom.searchInput.addEventListener('keydown', function (e) {
      var list = filteredBuildings();
      if (!list.length) return;
      if (e.key === 'ArrowDown') { e.preventDefault(); state.listCursor = (state.listCursor + 1) % list.length; renderBuildingList(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); state.listCursor = (state.listCursor - 1 + list.length) % list.length; renderBuildingList(); }
      else if (e.key === 'Enter') { e.preventDefault(); var b = list[clamp(state.listCursor, 0, list.length - 1)]; selectBuilding(b.id, { focus: true }); }
    });

    dom.btnResetView.addEventListener('click', function () {
      if (state.activePreset) applyPreset(state.activePreset);
      else { state.activePreset = 'overview'; applyPreset('overview'); }
    });
    dom.btnFullscreen.addEventListener('click', function () {
      var doc = document, root = doc.documentElement;
      if (!doc.fullscreenElement) {
        var req = root.requestFullscreen || root.webkitRequestFullscreen;
        if (req) { try { var p = req.call(root); if (p && p.catch) p.catch(function () {}); } catch (err) {} }
      } else {
        var exit = doc.exitFullscreen || doc.webkitExitFullscreen;
        if (exit) { try { exit.call(doc); } catch (err2) {} }
      }
    });

    // 指针：区分点选与轨道拖拽
    var ptr = { x: 0, y: 0, btn: -1, id: -1, t: 0 };
    dom.sceneCanvas.addEventListener('pointerdown', function (e) {
      ptr.x = e.clientX; ptr.y = e.clientY; ptr.btn = e.button; ptr.id = e.pointerId; ptr.t = performance.now();
      dom.sceneCanvas.classList.add('dragging');
      if (flight) flight = null;
    });
    window.addEventListener('pointerup', function (e) {
      dom.sceneCanvas.classList.remove('dragging');
      if (e.pointerId !== ptr.id) return;
      var wasBtn = ptr.btn; ptr.id = -1;
      if (wasBtn !== 0) return;
      if (e.target !== dom.sceneCanvas) return;
      var dx = e.clientX - ptr.x, dy = e.clientY - ptr.y;
      if (dx * dx + dy * dy > 49 || performance.now() - ptr.t > 900) return;
      var id = pickBuildingAt(e.clientX, e.clientY);
      if (id) selectBuilding(id, { focus: true });
      else clearSelection();
    });
    window.addEventListener('pointercancel', function () { ptr.id = -1; dom.sceneCanvas.classList.remove('dragging'); });
    var lastHover = 0;
    dom.sceneCanvas.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch' || e.buttons) { dom.sceneCanvas.classList.remove('hovering'); return; }
      var now = performance.now();
      if (now - lastHover < 100) return;
      lastHover = now;
      var id = pickBuildingAt(e.clientX, e.clientY);
      dom.sceneCanvas.classList.toggle('hovering', !!id);
    });
    dom.sceneCanvas.addEventListener('pointerleave', function () { dom.sceneCanvas.classList.remove('hovering'); });

    // 键盘：Esc 取消选择 / WASD QE 漫游
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (state.selectedId) {
          clearSelection();
          if (document.activeElement === dom.searchInput) dom.searchInput.blur();
        } else if (modeOf(window.innerWidth) === 'mobile' && document.body.classList.contains('left-open')) {
          setPanel('left', false);
        }
        return;
      }
      var tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (e.target && e.target.isContentEditable)) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') { keys.shift = true; return; }
      var map = { KeyW: 'w', KeyA: 'a', KeyS: 's', KeyD: 'd', KeyQ: 'q', KeyE: 'e' };
      var k = map[e.code] || (['w', 'a', 's', 'd', 'q', 'e'].indexOf(String(e.key).toLowerCase()) >= 0 ? String(e.key).toLowerCase() : null);
      if (k) {
        keys[k] = true;
        if (flight) flight = null;
        e.preventDefault();
      }
    });
    window.addEventListener('keyup', function (e) {
      if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') { keys.shift = false; return; }
      var map = { KeyW: 'w', KeyA: 'a', KeyS: 's', KeyD: 'd', KeyQ: 'q', KeyE: 'e' };
      var k = map[e.code] || (['w', 'a', 's', 'd', 'q', 'e'].indexOf(String(e.key).toLowerCase()) >= 0 ? String(e.key).toLowerCase() : null);
      if (k) keys[k] = false;
    });
    window.addEventListener('blur', function () { keys.w = keys.a = keys.s = keys.d = keys.q = keys.e = keys.shift = false; });
    window.addEventListener('resize', function () { handleModeChange(); });
  }

  function applyKeyboardRoam(dt) {
    if (!keys.w && !keys.a && !keys.s && !keys.d && !keys.q && !keys.e) return;
    var fwd = new V3();
    camera.getWorldDirection(fwd);
    fwd.y = 0;
    if (fwd.lengthSq() < 1e-6) fwd.set(0, 0, -1);
    fwd.normalize();
    var right = new V3().crossVectors(fwd, camera.up).normalize();
    var move = new V3();
    if (keys.w) move.add(fwd);
    if (keys.s) move.sub(fwd);
    if (keys.d) move.add(right);
    if (keys.a) move.sub(right);
    if (keys.e) move.y += 1;
    if (keys.q) move.y -= 1;
    if (move.lengthSq() < 1e-8) return;
    var dist = camera.position.distanceTo(controls.target);
    var speed = clamp(dist * 0.32, 10, 180) * (keys.shift ? 2.4 : 1);
    if (move.y !== 0 && Math.abs(move.x) + Math.abs(move.z) < 1e-6) move.multiplyScalar(speed * dt * 0.72);
    else move.normalize().multiplyScalar(speed * dt);
    camera.position.add(move);
    controls.target.add(move);
    if (camera.position.y < state.groundY + 0.6) camera.position.y = state.groundY + 0.6;
    if (controls.target.y < state.groundY + 0.2) controls.target.y = state.groundY + 0.2;
  }

  function resizeView() {
    var rect = dom.stage.getBoundingClientRect();
    var w = Math.max(1, Math.round(rect.width)), hgt = Math.max(1, Math.round(rect.height));
    state.viewW = w; state.viewH = hgt; state.viewAspect = w / hgt;
    if (renderer) {
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, modeOf(window.innerWidth) === 'mobile' ? 1.5 : 2));
      renderer.setSize(w, hgt, false);
    }
    if (camera) { camera.aspect = state.viewAspect; camera.updateProjectionMatrix(); }
  }

  function updateCompass() {
    if (!dom.compassNeedle || !camera) return;
    camera.updateMatrixWorld();
    var right = new V3().setFromMatrixColumn(camera.matrixWorld, 0);
    var up = new V3().setFromMatrixColumn(camera.matrixWorld, 1);
    var nx = -right.z; // north (0,0,-1) · right
    var ny = -up.z;    // north · up
    var ang = Math.atan2(nx, ny) / DEG; // 屏幕上方为 0，顺时针为正
    dom.compassNeedle.setAttribute('transform', 'rotate(' + ang.toFixed(2) + ' 36 36)');
    var f = new V3(); camera.getWorldDirection(f);
    var hd = Math.atan2(f.x, -f.z) / DEG; if (hd < 0) hd += 360;
    var deg = Math.round(hd) % 360;
    dom.headingDeg.textContent = String(deg).padStart(3, '0') + '°';
  }

  function updateClipping() {
    if (!camera) return;
    var d = camera.position.distanceTo(controls.target);
    var n = clamp(d / 180, 0.2, 24);
    if (Math.abs(n - camera.near) / Math.max(0.001, camera.near) > 0.04) {
      camera.near = n;
      camera.updateProjectionMatrix();
    }
  }

  function animate(now) {
    requestAnimationFrame(animate);
    if (!renderer || !scene || !camera) return;
    if (!lastFrame) lastFrame = now;
    var dt = Math.min(0.05, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;
    if (flight) {
      updateFlight(now);
    } else {
      applyKeyboardRoam(dt);
      if (controls) controls.update();
      clampCamera();
    }
    updateClipping();
    renderer.render(scene, camera);
    updateCompass();
    updatePin();
  }

  function showToast(msg) {
    if (!dom.toast) return;
    dom.toast.textContent = msg;
    dom.toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { dom.toast.classList.remove('show'); }, 2400);
  }

  /* ============================================================
     六、主流程
     ============================================================ */
  async function boot() {
    // 1) 环境检查
    if (!window.THREE || !THREE.GLTFLoader || !THREE.OrbitControls) {
      failLoading('内嵌渲染库未能初始化', new Error('THREE / GLTFLoader / OrbitControls 缺失'));
      return;
    }
    dom.searchInput.disabled = true;
    initLayout();
    setLoader(6, '读取内嵌元数据…');

    // 2) metadata
    var rawMeta;
    try {
      rawMeta = JSON.parse(dom.campusMeta.textContent);
      state.rawMeta = rawMeta;
      normalizeMeta(rawMeta);
    } catch (err) {
      failLoading('元数据解析失败', err);
      return;
    }
    setLoader(14, '初始化三维渲染环境…');

    // 3) WebGL 渲染器
    try {
      initRenderer();
    } catch (err) {
      failLoading('当前环境无法创建 WebGL 渲染上下文', err, true);
      return;
    }
    resizeView();
    window.addEventListener('resize', resizeView);
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { resizeView(); });
      ro.observe(dom.stage);
    }
    bindEvents();

    // 4) 解码并解析 GLB
    var buffer;
    try {
      setLoader(24, '解码内嵌 GLB 模型数据…');
      var b64 = dom.campusGlb.textContent || '';
      if (b64.trim().length < 100) throw new Error('GLB 数据为空：请用 build_viewer.py 完整构建');
      buffer = decodeBase64(b64);
      var magic = new Uint8Array(buffer, 0, 4);
      if (!(magic[0] === 0x67 && magic[1] === 0x6c && magic[2] === 0x54 && magic[3] === 0x46)) throw new Error('GLB 文件头不是 glTF 二进制格式');
    } catch (err) {
      failLoading('模型数据解码失败', err);
      return;
    }
    setLoader(42, '解析三维网格、材质与分组…');

    var gltf;
    try {
      dom.sceneCanvas.classList.add('loading');
      gltf = await new Promise(function (resolve, reject) {
        var loader = new THREE.GLTFLoader();
        try {
          loader.parse(buffer, '', function (res) { resolve(res); }, function (e) { reject(e instanceof Error ? e : new Error(String(e && e.message ? e.message : e))); });
        } catch (syncErr) { reject(syncErr); }
      });
      dom.sceneCanvas.classList.remove('loading');
    } catch (err) {
      failLoading('GLB 模型解析失败（请确认导出为未压缩的标准 glTF 2.0 二进制）', err);
      return;
    }
    setLoader(72, '装配校园场景与图层…');

    try {
      var gltfScene = gltf.scene || (gltf.scenes && gltf.scenes[0]);
      if (!gltfScene) throw new Error('GLB 中没有 scene');
      var campusRoot = new THREE.Group();
      campusRoot.name = 'HZ_Campus_ViewerRoot';
      campusRoot.add(gltfScene);
      scene.add(campusRoot);
      state.root = campusRoot;
      gltfScene.updateMatrixWorld(true);
      fixAxis(gltfScene, rawMeta);

      mapBuildingsAndExtras(gltfScene, null);
      campusRoot.updateMatrixWorld(true);

      var box = new THREE.Box3().setFromObject(campusRoot);
      state.overallBox = box;
      var size = box.getSize(new V3());
      state.center.copy(box.getCenter(new V3()));
      state.groundY = box.min.y;
      state.radius = Math.max(box.getBoundingSphere(new THREE.Sphere()).radius, 20);

      camera.near = 0.5;
      camera.far = Math.max(14000, state.radius * 24);
      camera.updateProjectionMatrix();
      controls.minDistance = Math.max(4, state.radius * 0.015);
      controls.maxDistance = Math.max(1800, state.radius * 5.5);

      analyzeScene(gltfScene);
      setupLightsAndShadow();
      buildPresets();

      setLoader(88, '整理预设视角与建筑名录…');
      refreshUIAfterLoad();
      initLayout();
      resizeView(); // 先按最终面板布局定下画布宽高比，再计算初始机位
      document.body.classList.add('layout-ready');

      // 初始视角
      state.activePreset = null;
      applyPreset('overview', { instant: true });

      // 清理大字符串，释放内存
      dom.campusGlb.textContent = '';

      requestAnimationFrame(animate);
      state.ready = true;

      // 等首帧渲染完成后淡出加载层
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          setLoader(100, '模型就绪');
          dom.loadingOverlay.classList.add('done');
          window.__viewerReady = true;
          state.loadingDone = true;
        });
      });

      // 调试 / 自动化测试接口（只读状态 + 少量操作入口）
      window.__hzViewer = {
        getState: function () {
          return {
            ready: state.ready, selectedId: state.selectedId, activePreset: state.activePreset,
            viewName: dom.viewName.textContent, viewIndex: dom.viewIndex.textContent,
            buildings: state.buildings.length, buildingsFound: state.stats.buildingsFound,
            triangles: state.stats.triangles, facilities: state.stats.facilities,
            meshObjects: state.stats.meshObjects, materials: state.stats.materials, instanced: state.stats.instanced,
            layers: Object.keys(state.layers).reduce(function (o, k) { o[k] = { roots: state.layers[k].roots.length, meshes: state.layers[k].meshObjects, triangles: state.layers[k].triangles, visible: !!state.layerVisibility[k] }; return o; }, {}),
            axisFix: state.axisFix, rawBBox: state.rawBBox, radius: state.radius, groundY: state.groundY,
            shadowInfo: {
              enabled: renderer.shadowMap.enabled, type: renderer.shadowMap.type,
              sunCast: !!(sunLight && sunLight.castShadow), mapAllocated: !!(sunLight && sunLight.shadow && sunLight.shadow.map),
              mapSize: sunLight ? sunLight.shadow.mapSize.toArray() : null,
              camHalf: sunLight ? sunLight.shadow.camera.right : null,
              near: sunLight ? sunLight.shadow.camera.near : null, far: sunLight ? sunLight.shadow.camera.far : null,
              lightPos: sunLight ? sunLight.position.toArray().map(function (v) { return Math.round(v); }) : null,
              targetPos: sunTarget ? sunTarget.position.toArray().map(function (v) { return Math.round(v); }) : null
            },
            camera: { pos: camera.position.toArray(), target: controls.target.toArray(), fov: camera.fov, aspect: state.viewAspect },
            shadowOn: state.shadowOn, presets: state.presets.map(function (p) { return { id: p.id, label: p.label, idx: p.idx, source: p.fromMeta ? 'meta' : 'fallback', key: p.source || '', fov: p.fov }; }),
            headings: dom.headingDeg.textContent, canvas: { w: state.viewW, h: state.viewH }
          };
        },
        select: function (id, opts) { return selectBuilding(id, opts || { focus: true }); },
        clear: clearSelection,
        applyPreset: applyPreset,
        setLayer: function (id, on) {
          var input = dom.layerList.querySelector('input[data-layer="' + id + '"]');
          if (input && !input.disabled) { input.checked = !!on; setLayerVisibility(id, !!on); return true; }
          return false;
        },
        projectBuilding: function (id) {
          var bb = state.bldBox.get(id); if (!bb) return null;
          var c = bb.getCenter(new V3()); c.y = bb.max.y; c.project(camera);
          var r = dom.sceneCanvas.getBoundingClientRect();
          return { x: r.left + (c.x * 0.5 + 0.5) * r.width, y: r.top + (-c.y * 0.5 + 0.5) * r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2 };
        },
        pickAt: function (clientX, clientY) { return pickBuildingAt(clientX, clientY); },
        setPose: function (eye, target, fov) {
          state.activePreset = null;
          markActivePreset('');
          flyToPose(new V3(eye[0], eye[1], eye[2]), new V3(target[0], target[1], target[2]), fov || camera.fov, 0);
          return true;
        },
        findBuilding: function (text) {
          return state.buildings.find(function (b) { return (b.name + ' ' + b.rawId + ' ' + b.category).indexOf(text) >= 0; }) || null;
        },
        dom: dom
      };
    } catch (err) {
      failLoading('场景装配失败', err);
    }
  }

  // 捕获初始化阶段的未处理错误
  window.addEventListener('error', function (e) {
    if (!state.ready && !state.failed) failLoading('页面脚本运行异常', e.error || new Error(e.message || 'unknown error'));
  });
  window.addEventListener('unhandledrejection', function (e) {
    if (!state.ready && !state.failed) failLoading('页面异步任务异常', e.reason || new Error('unhandled rejection'));
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { boot(); });
  else boot();
})();
