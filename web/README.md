# 杭州拱宸桥校区 · 三维复原示意浏览页（展示端 / Agent F）

单文件离线交付：**`hz_campus_viewer.html`**（约 21.24 MiB / 22,270,690 bytes）。
双击即可用现代桌面浏览器以 `file://` 打开；无需服务器、联网、字体、CDN 或任何外部资源。
页面所有文本、样式、three.js 通用库、GLB（base64）与 metadata 均已内联。

> 展示定位：**资料复原示意 · 非测绘成果**。模型与统计均由 Agent E 的模型文件提供；本展示层不改写任何建筑数据、证据等级或来源摘要。

## 1. 最终冻结版本与输入

| 项目 | 值 |
|---|---|
| 单文件 | `web/hz_campus_viewer.html`，22,270,690 bytes，mtime 2026-12-24 22:02:22 |
| HTML SHA-256 | `9A82F8C727DD8A2C64481AB7B3ABA1E7557201AB5231EB66B3BD29A18DF5BE0C` |
| 模型输入 | `model/hz_campus.glb`，15,917,972 bytes，mtime 2026-12-24 21:57:14（E 修复周边地形底板后的版本） |
| GLB SHA-256 | `9C8071E37812355A6C8E4311496515738054FBD03A6A896D5301DEAF97739D92` |
| 元数据输入 | `model/hz_campus_meta.json`，254,009 bytes，同一时刻 |
| 内联 Metadata | 156,048 chars（JSON，转义 `< > &` 后嵌入 `<script id="campus-meta">`） |
| 内联 GLB base64 | 21,223,964 chars（嵌入 `<script id="campus-glb">`，启动时解码并校验 `glTF` magic） |
| 通用库 | three.js r132 `three.min.js`、同版本 `GLTFLoader.js`、`OrbitControls.js`（`web/vendor/`，MIT，见 `vendor/THREE_LICENSE.txt`） |

重建命令（在项目根 `hangzhou_campus` 下执行）：

```powershell
python -X utf8 web/build_viewer.py
# 可选参数：--glb model/hz_campus.glb --meta model/hz_campus_meta.json --out web/hz_campus_viewer.html
# 构建报告：web/build_report.json
```

## 2. 功能清单

- **三维视图**：three.js WebGL，OrbitControls：左键旋转、右键平移、滚轮缩放（手机：单指旋转、双指缩放/平移）。柔和日光 + 半球光 + 三角形阴影（PCFSoftShadowMap，桌面 2048 / 手机 1024），可一键开关；背景为淡灰蓝渐变，模型材质颜色按 GLB 原样保留。
- **坐标与朝向**：GLB 按 glTF 2.0 `+Y up` 直接加载，无额外旋转（实测 `axisFix = none`）；three 内部 `+X 东 / +Y 上 / -Z 北`。同时兼容误导出为 Z-up 的模型（自动/显式绕 X 轴纠正）。运行时按相机方位实时旋转北向标，显示三位航向角（如 `033°`）。底部坐标牌声明“单位 m · 模型世界 +X 东 / +Y 北 / +Z 上 · 示意基准”。
- **加载体验**：全屏加载层 + 进度条/阶段文字/百分比；单文件免网络，实测软件渲染下约 1.5 s 就绪；解析失败时给出中文错误、错误码、堆栈摘要与重试按钮。
- **8 个预设视角**（左侧 2×4 按钮）：
  1. 全校鸟瞰（metadata `overview_hero`，wide）
  2. 南校门入口（由 viewer 基于 `meta.anchors.south_gate_EN01_enu_m` 重新构图的中轴近景：校门居中、主轴/旗杆/图信中心入画；`fov 52`，窄画幅最多后拉 1.28×）
  3. 教学核心院落（metadata `teaching_axis`）
  4. 图信中心近景（metadata `library_front`）
  5. 北校区体育区（metadata `north_arena`）
  6. 西区生活区（metadata `west_living`）
  7. 中轴人视（metadata 未提供独立人视轴线的 `views`，由建筑包围盒+南门/图书馆连线的 fallback 人视机位；`refAspect 1.35`）
  8. 北校区鸟瞰（metadata `north_campus_overview`）
  - metadata 的 `views` 同时提供 9 项；viewer 的 `extractViewPose` 兼容 `eye/target`、`cam.eye/cam.target`、`look_at`；`space` 含 `gltf / y-up / three` 时按 three 坐标读取，否则按世界 ENU 转 `(x_east, z_up, -y_north)`；可选 `ref_aspect/aspect/width/height`。
  - 宽幅构图适配：metadata 机位按 16:10 构图，在更窄的舞台（含竖屏手机）中按水平视场比例后拉并设上限（wide ≤ 3.05、普通 ≤ 2.75、南校门 ≤ 1.28），避免裁切建筑主体。
- **图层开关**（7 个一级组全部覆盖，6 个主图层 + 可选阴影）：
  - 建筑（`GRP_04_Buildings`，48 单体）｜道路铺装（`GRP_01_Roads_and_Paving`）｜地形（`GRP_00_Terrain`）｜景观（`GRP_06_Landscape` + 空/非空 `GRP_02_Water`）｜体育设施（`GRP_03_Sports`）｜标识设施（`GRP_05_Entrance`：主/北校门、旗杆、入口景石）｜日光阴影。
  - 若模型出现未归类的网格，会动态显示“其他构件”图层；空组（如 `GRP_02_Water`）不占位。
- **搜索与名录**：48 栋建筑完整列表（名称 + 稳定编号 + 类别 chip）；搜索框按名称、类别、校区/区域、状态、编号（支持 `HZ-S-20`、`s20`、`图信`、`图书馆` 等片段，空格分词 AND）过滤；↑/↓ 移动光标、Enter 选中；列表与三维选中状态双向同步。
- **点击选中与高亮**：Raycaster 点选模型真实网格（悬停手型光标）；选中后建筑材质叠加低强度暖赭色 emissive（或向赭石色 lerp）并绘制细线包围盒，附建筑名/编号浮动标牌（逐帧投影，遮挡自动隐藏）。点击空白处或 `Esc` 取消；`重新聚焦`、`取消选择` 按钮位于详情底部。
- **建筑详情面板**（桌面右侧 342px；平板右侧浮层；手机底部抽屉）：
  - 编号 + 状态 chip、名称、类别/所属校区/区域；
  - 层数（示意）与示意高度（`≈xx.x m` 或“待核实”），标注“非实测 · 分项证据 X 级”；
  - **五项分项证据等级**：名称 / 轮廓 / 层数 / 高度 / 立面（A–D 徽章 + 完整 title/aria-label；未评定显示 `—`）；
  - 来源摘要（`summary` 缺失时回退 `notes` 首段）与来源编号 chips（最多 16 个，其余 `+N`）；
  - 待核实提示：汇总 `notes/status_note/name_note/clues/pending_verification` 等字段并去重，缺省时按台账状态给出提示；
  - 定位与说明：模型编号、校区、分区、名称状态、台账状态、关联来源、基底面积（如有）、局部位移（如有）；底部比例/定位提示。
- **模型统计**：48 个建模单体、场地设施 226 件（乔木 219 株 + 场地/入口/景观语义构件 7 组）、三角面 **287,912**（运行时对实际 Mesh 几何逐一计数，含 219 株树的实例，不含非三角形线）；右侧总览另列场景网格对象数、材质数、单位、资料日期（2026-12-24）、成果性质。`meta.stats` 直读优先，缺失时回退几何/语义计数。
- **键盘漫游**：`W/S` 前后移、`A/D` 左右平推、`Q/E` 降低/升高、`Shift` 加速（2.4×）；速度随相机距离自适应（10–180 m/s），自动避开地面以下；输入框聚焦或带 Ctrl/Meta/Alt 时不触发；窗口失焦自动清空按键。另有 `重置视角`、`全屏`、`导航`、`详情` 按钮。
- **响应式**：
  - 桌面（>1180px）：三栏（左 308px / 中舞台 / 右 342px），两侧面板常开，`导航`/`详情` 可收起/展开；
  - 平板（761–1180px）：左侧 280px 常驻，右侧 336px 浮层，默认收起，选中时滑入；
  - 手机（≤760px）：顶栏 56px；主视图满宽满高；左栏为 330px 离屏抽屉 + 蒙层；右侧详情为**底部抽屉（高 min(50vh, 540px)）**，选中时画布同步让出上半屏（`body.right-open .stage` 收缩并 `resizeView()`），聚焦建筑位于可见画布中心，不被抽屉遮挡；提示自动切换为触控手势；手机端当详情打开时隐藏快捷键提示条。
- **可访问性**：语义按钮、`aria-pressed/aria-expanded/aria-label`、焦点可见样式、`prefers-reduced-motion` 降级、`Esc` 关闭；metadata 文本一律 `textContent` 注入防注入。

## 3. 运行时与实现要点

- 源文件：`template.html`（结构 + 占位符）、`viewer.css`、`viewer.js`、`vendor/*`；`build_viewer.py` 做严格单次占位替换、GLB 头与扩展校验、JSON 安全转义、外链校验，产出单 HTML + `build_report.json`。
- 模型映射：`GRP_00…06` 组名或 `extras.layer` 归类；建筑由 `extras.id` 或节点名前缀 `HZ-[SN]-N` 识别，`mapBuildingsAndExtras` 同时兼容 extras 在父节点而 Mesh 在子节点的情况；多 primitive/共享 mesh 实例（树）均可正常拾取、计数与开关。
- 阴影承接：仅当地形图层被隐藏或模型缺地面时，启用**贴合地形范围**的透明 ShadowMaterial 平面；地形可见时直接由地形网格接收投影，避免把阴影投到透明背景上形成“悬空暗影”。
- 深度精度：随相机-目标距离自适应近裁剪面 `near = clamp(dist/180, 0.2, 24)`、`far = max(14000, radius*24)`，远景不闪烁、近景不裁切。
- 启动布局：`body:not(.layout-ready)` 期间禁用面板过渡，先计算最终舞台宽高比再取初始机位，保证首屏鸟瞰与点击“全校鸟瞰”完全一致。
- 选中聚焦：目标为建筑包围盒中心，`fov 36`，距离按包围球半径/垂直视场计算并留 1.28 边距；窄屏按纵横比再后拉（≤1.72×）；保留当前相机方位角与俯仰（限制在 0.34–0.86 rad），900 ms 缓动飞行。
- 无外部依赖：应用脚本内无 `fetch / XMLHttpRequest / WebSocket / import()`；不创建任何外链 `<script>/<link>/<img>`，无 `@font-face`；系统字体栈 `Microsoft YaHei / PingFang SC / system-ui`。

## 4. 测试与证据

测试脚本：`node web/test_viewer.mjs --html web/hz_campus_viewer.html --outdir web`（零 npm 依赖；本机 Node 24 + Edge headless CDP，SwiftShader 软件渲染，`file://` 实测）。
最终结果：**62 / 62 PASS**（`web/_test_report.json`），加载 **1529 ms**，控制台 error 0、未捕获异常/失败请求 0。

| 证据 | 路径 |
|---|---|
| 测试报告（每项 pass/detail、相机、图层、网络、截图大小） | `web/_test_report.json` |
| 静态外链扫描 | `web/_static_scan.json`（PASS） |
| 构建报告 | `web/build_report.json` |
| 桌面首屏（1440×900） | `web/_test_desktop.png` |
| 桌面 · 选中图信中心 + 高亮 + 详情 | `web/_test_desktop_selected.png` |
| 桌面 · 8 预设逐一截图 | `web/_test_view_{overview,gate,courtyard,library,sports,west,axis,north}.png` |
| 手机首屏（390×844 @2x） | `web/_test_mobile.png` |
| 手机 · 侧栏抽屉 | `web/_test_mobile_menu.png` |
| 手机 · 南校门入口预设 | `web/_test_mobile_gate.png` |
| 手机 · 底部详情抽屉 + 画布让位 | `web/_test_mobile_detail.png` |
| 平板（1024×768）· 右侧浮层 | `web/_test_tablet.png` |

覆盖的断言组：
1. 加载：`file://` 就绪、无外部请求、无 console error / 异常；48/48 建筑找到且三角面 > 0。
2. 初始视角 = 全校鸟瞰且 active，8 个预设按钮文案齐全、点击均切换视角/标题/相机；页面含非测绘声明且不含其他校区文字。
3. 6 个主图层开关均可关闭/恢复，建筑关闭会取消选中；阴影开关可关/开；空图层不存在时不报错。
4. 搜索“图信” → 图信中心；点击名录 → 选中、详情显示名称/编号、5 项分项证据徽章 `B B B D B`、来源摘要/待核实/定位说明、层数/高度 `11层 / ≈48.0m`、高亮 pin 可见；`Esc` 取消恢复总览。
5. 鼠标点击三维模型真实屋面像素（由 API 取样 `pickAt` 定位）选中 `HZ-S-20`；点击空白取消。
6. `W` 键漫游（实测约 36 m）、`Shift+E` 上升（约 31 m）。
7. 手机 390px：侧栏默认收起不遮主视图、主视图满宽、标题/按钮可见、触控提示切换；打开抽屉宽 330px；搜索、选中后抽屉收起并显示底部详情（高 422px = 50vh）；画布自动让出底部（stage 底部 422 = 抽屉顶 422、canvasAspect 1.07）；手机南校门预设可切换；`Esc` 收起。
8. 平板 1024px：左栏常驻 280px、舞台 744px 不重叠、右栏默认隐藏；选中后浮层位于视口 676…1012 × 70…756。
9. 图片证据：每次运行自动覆盖上述截图。

### 外部请求静态扫描（`_static_scan.json`）
- `<script src=...>` 0、外链 `<link>` 0、`@import` 0、`@font-face` 0、CSS 外链 `url()` 0、外链图片/媒体 0；应用脚本无 `fetch/XHR/WebSocket/import()`，应用脚本内 `http(s)://` 字符串 0。
- 内联的 three.js / GLTFLoader 源码中有 41 处规范/命名空间注释或常量形式的网址字符串（`www.w3.org`、`github.com`、`en.wikipedia.org`），不会发起请求。
- 内嵌 metadata 的 `buildings[].sources[].url` 文本中有 48 个 OpenStreetMap 来源链接（同一 way 的唯一链接）。这些仅是**资料出处文本**，页面以 `textContent` 显示，不生成 `<a href>`、不加载。
- 运行时 CDP Network 捕获：仅主文档 `file:///…/hz_campus_viewer.html` 一条请求，外部请求 0。

## 5. 边界与已知说明

- 本页面为**展示端**：不修改模型与 E 的 metadata；三角面 287,912 为实际渲染几何统计（E 的 `stats.total_triangles_estimate` 同为 287,912；早前版本 288,376 为导出前估算，已由 E 修复版对齐）。场地设施 226 = 乔木 219 + 场地/入口/景观构件 7 组（1 体育 + 4 入口 + 2 景观），不含 48 栋建筑。
- 南校门入口预设：E 的 `south_gate_axis` 是超宽远眺构图，在桌面窄舞台与竖屏里校门过小，因此由 viewer 按 EN-01 锚点重取近景（仍取模型真实坐标；若 meta 无该锚点则自动回退原 metadata 机位）；中轴人视为 viewer fallback。其余 6 个预设直接取 E 的 views。
- 周边城市道路/地块为 OSM 公开资料复原的示意背景，超出的城市路网已由 E 扩大 `terrain_urban` 底板完整承托；它们不是校园测绘成果。
- 没有在任何真机 GPU、Safari/Firefox 或低端手机上做帧率基准；最终回归在 Edge headless + SwiftShader 软件渲染环境完成，以功能与离线正确性为主。桌面窗口建议 ≥1280px 宽；手机竖屏与平板宽度均已实测。
- 直接双击打开即可，无需任何启动参数；若浏览器禁用 WebGL，页面会显示中文错误提示而非空白。
- 本轮展示层只写入 `web/`；`docs/` 交付版由 Lead 复制本文件。

## 6. 文件索引

```
web/
  hz_campus_viewer.html   ← 最终单文件离线页面（交付物）
  build_viewer.py         ← 合并脚本（template + css + js + vendor + GLB/base64 + meta）
  template.html / viewer.css / viewer.js
  vendor/three.min.js, GLTFLoader.js, OrbitControls.js, THREE_LICENSE.txt
  test_viewer.mjs         ← Edge headless CDP 回归（62 项）
  build_report.json / _test_report.json / _static_scan.json
  _test_*.png             ← 桌面/手机/平板/8 预设/选中详情截图
  README.md
```
