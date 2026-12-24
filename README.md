# 浙江树人学院 · 杭州拱宸桥校区｜校园三维数字模型（资料复原示意）

> **先读这一句**：本项目唯一对象是 **浙江树人学院杭州拱宸桥校区**（杭州市拱墅区树人街8号，310015），由舟山东路分为南、北两个校区。**不含绍兴杨汛桥校区的任何几何、名称、水体或统计**。成果为资料复原示意/规划汇报级，**不是测绘、竣工或审批模型**；层数/高度/立面细节有明确证据边界，详见报告。

## 1. 一分钟上手

| 想做什么 | 打开哪个文件 | 说明 |
|---|---|---|
| 直接看/交互浏览 | `docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html` | 单文件、无外部依赖；双击用现代浏览器打开。支持预设机位、图层开关、48栋建筑检索、点选高亮、信息卡、复位；桌面/手机适配。 |
| 汇报展示 | `docs/05_杭州校区_校园三维模型展示册.pdf`（或.pptx） | 封面+范围总览+11张视图+证据边界+交付入口，16:9逐页校对。 |
| 看单张高清图 | `views/01_overview.png` … `11_arena_closeup.png` | 2000×1250 PNG；`12_总平面建筑索引.png`为编号索引图。 |
| 实时/渲染二次加工 | `model/hz_campus.glb` | 自包含GLB 2.0；+Y向上、m；48栋独立建筑节点；219株实例树共享4原型；无贴图/无外部URI。 |
| CAD编辑 | `model/hz_campus_massing.step`、`model/hz_campus_site.dxf` | STEP为体量/重点构件LOD200（mm）；DXF为米制二维总平面（R2010）。 |
| 资料与楼名证据 | `docs/01_…核验报告.pdf`、`docs/02_…对照表.xlsx`、`research/official/findings.md` | 32条官方/公开来源+OSM；名称等级B/C/D、单栋推定标注、缺失信息M01–M16。 |
| 复核/改动重建 | `src/` + `data/` + `qa/` | 修改楼层/名称/材质/机位后重跑构建；独立QA可复验。 |

## 2. 关键数字与证据边界（极简版）

- **范围**：OSM杭州南校区way331503475（33栋，140,211.43㎡）+北校区way331503477（15栋，100,296.72㎡）=**48栋、240,508.15㎡≈360.8亩**；建筑基底49,507.61㎡（覆盖率20.6%）。较2016年校方转载历史报道“432亩”少约71亩（−16.5%），本模型不人为放大，已在报告解释为开放数据边界不确定度。
- **地形/水体**：无公开DEM，统一局部基准z=0（非黄海高程）；校内OSM水体=0，官方生活地图也无湖/河/泉，**不造湖、不造河、不造喷泉**。
- **官方硬线索**：图信中心为“十一层建筑”（校方公众号S05；图书馆官网沿革S04）；致勤北楼2019启用，占地5800㎡、总建面39560㎡（地上34734）、地上21层/地下1层、新增餐位800/床位近2700（校方旧站S06）；这两项是仅有的强层数线索。其余层数与高度均为示意，不作实测。
- **名称证据**：B级13栋、C级4栋、D级31栋。B级=官方/公开资料可印证但单栋可能仍是推定；C=地图线索/形态推定；D=中性编号。高校官方卡通图/透视3D位置图**不是比例尺地图**，仅作名称与相对分区线索。
- **命名纪律**：任务书明确不得把“贺田图书馆”等绍兴校区名称误用作杭州校区建筑名。尽管杭州官方沿革另有同名依据（S02/S04），本模型遵守任务约束，节点/meta/界面统一使用功能名 **“图信中心（图书馆）”**，不将该专名写入模型显示名；详见《01》第五节。
- **规划/在建**：医学院实训综合楼（2025规划许可、2026-04环评拟批：地下1层+地上14层主楼+4层裙房）属于北校区拟建/在建项目；改造一期涉及16号楼、致和园1/2号楼；均**不纳入本次现状基线**，待竣工资料核实。
- **不能这样用**：不得用于施工放样、竣工核验、消防/日照/结构/能耗计算、资产确权、应急导航等需要法定测绘或校方核准资料的用途。

## 3. 坐标、单位与组织

- 局部切平面：**+X东、+Y北、+Z上**，单位m，1:1；原点 lon 120.15196745°, lat 30.3209689°；x=(lon−lon0)×111320×cos(lat0)，y=(lat−lat0)×110540（等距圆柱近似，非控制测量）；STEP单位mm，DXF/GLB m。
- ID规则 `HZ-南/北-序号`（南S-01…S-33，北N-01…N-15）；与B几何按way_id一一对齐。`category`为项目扩展功能子类；`category_schema`仅schema枚举兼容粗分类；GLB/HTML筛选使用category或ID前缀。
- GLB：284节点 / 61网格 / 132材质 / 三角面（按实例计）287912；48建筑节点；219树实例共享4原型（T1–T4）；存储去重顶点约507,104。
- STEP：48个独立有效实体（每栋1个single_solid） / 无子装配 / 纯ASCII HZ-ID；DXF：480实体 / 12图层 / 48条闭合建筑多段线。
- 视觉：低饱和真实克制；米/灰白石墙、红砖、深灰/红褐坡顶、蓝灰玻璃、体育场地克制功能色；无校徽、校名题字、店招、贴图；全为表现性设定。

## 4. 重建命令（Windows，Python 3.10）

依赖：`numpy Pillow cadquery==2.7.0 ezdxf reportlab python-docx openpyxl python-pptx pymupdf`（建议用含这些包的Python环境）。项目根目录：

```powershell
python src/hz_export_glb.py           # 数据+GLB+meta/stats
python src/hz_export_cad.py           # STEP+DXF
python src/hz_render.py               # 11张主视图（默认2000×1250）
python src/hz_index_map.py            # 总平面索引图
python web/build_viewer.py --glb model/hz_campus.glb --meta model/hz_campus_meta.json  # 输出 web/hz_campus_viewer.html；再Copy-Item到docs
python src/hz_make_docs.py            # DOCX/XLSX/PPTX/README
python src/hz_make_pdf.py             # PDF报告（ReportLab）
python qa/check_glb.py                # 独立QA复验（各检查脚本见qa/）
```

> 修改重点：`data/name_mapping.json` 的levels/height_m/style/evidence/sources/notes；`src/hz_build.py` 的材质、立面、场地细节；`src/hz_render.py` 的机位/文字叠加。改名/改层数后重跑全部导出与QA。

## 5. 交付清单（核心文件）

| 文件（相对项目根） | 字节 | 说明 |
|---|---:|---|
| `docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html` | 22,270,690 | 离线三维交互页（单文件、双击打开） |
| `docs/05_杭州校区_校园三维模型展示册.pdf` | 2,560,185 | 汇报展示册 PDF（16:9） |
| `docs/05_杭州校区_校园三维模型展示册.pptx` | 3,153,906 | 汇报展示册可编辑 PPTX |
| `docs/01_杭州校区_官方资料与范围核验报告.pdf` | 10,965,955 | 官方资料与范围核验报告 PDF |
| `docs/02_杭州校区_建筑名称编号对照表.xlsx` | 41,269 | 48栋建筑名称/编号/证据台账（6工作表） |
| `docs/03_杭州校区_建模假设与技术说明.pdf` | 19,942 | 建模假设、技术说明与导出设置 |
| `docs/04_杭州校区_验收报告与交付清单.pdf` | 20,175 | 12条验收自检、QA记录与交付清单 |
| `model/hz_campus.glb` | 15,917,972 | 实时交换 GLB（48栋独立建筑、219实例树、无外部贴图） |
| `model/hz_campus_massing.step` | 1,508,885 | CAD 体量装配 STEP（AP214、mm） |
| `model/hz_campus_site.dxf` | 167,619 | 二维总平面 DXF（m、R2010） |
| `views/01_overview.png` | 536,735 | 整体鸟瞰轴测｜南北校区总览 |
| `views/02_south_entrance.png` | 119,896 | 南校区南门入口 |
| `views/03_core_cluster.png` | 305,183 | 核心建筑组团（图信中心/广场/教学院落） |
| `views/04_teaching_courtyard.png` | 285,182 | 教学主楼 A1–A4/B1–B2 院落 |
| `views/05_west_living.png` | 188,962 | 西区生活与服务（食堂/礼堂/宿舍） |
| `views/06_north_sports.png` | 317,175 | 北校区体育运动区（体育馆/田径场/看台） |
| `views/07_library_front.png` | 131,483 | 重点建筑正立面｜图信中心（图书馆） |
| `views/08_library_oblique.png` | 222,531 | 重点建筑斜视近景｜图信中心入口/幕墙/屋顶 |
| `views/09_north_campus.png` | 350,073 | 北校区鸟瞰 |
| `views/10_human_axis.png` | 132,953 | 南门中轴人视高度 |
| `views/11_arena_closeup.png` | 207,559 | 体育馆近景 |
| `views/12_总平面建筑索引.png` | 424,434 | 总平面建筑索引图（48栋编号/证据/统计） |
| `data/buildings.json` | 170,130 | B权威几何主数据（48栋轮廓/局部坐标/way_id） |
| `data/name_mapping.json` | 42,674 | 名称/层数/高度/风格/证据/来源映射（way_id对齐） |
| `data/site/site_features.json` | 608,091 | 场地主数据（道路/体育/入口/植被/地形假设） |
| `src/hz_build.py` | 194,983 | 参数化建模与GLB导出脚本 |
| `src/hz_render.py` | 30,013 | 11视图渲染器 |
| `src/hz_export_cad.py` | 11,087 | CAD STEP/DXF导出脚本 |
| `qa/QA_REPORT.md` | 28,000 | 独立QA复验报告 |
| `research/official/findings.md` | 30,633 | 官方资料核验与名称冲突台账（32来源+OSM） |
| `research/imagery/observations.md` | 42,959 | 官方/公开影像立面观察与证据边界 |
| `research/maps/02_satellite_overlay.jpg` | 4,098,403 | OSM轮廓-卫星影像套合核对图（不嵌入贴图） |

完整文件列表见 `交付目录清单.csv`；研究证据/原始官方原图/卫星核对图/独立QA测试截图在 `research/`、`qa/`、`evidence/`。

---
资料访问日：2026-12-24。底图 © OpenStreetMap contributors（ODbL 1.0）；Esri World Imagery仅作轮廓核对不嵌入。数字校园/汇报级资料复原，非校方成果。