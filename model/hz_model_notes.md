# 杭州拱宸桥校区三维资料复原示意模型 — Agent E 交付说明

> 资料复原 / 教学可视化示意模型，**不是测绘成果，也不是施工图或现状竣工模型**。所有高度、层数、名称与立面细部均带证据分级（见 `model/hz_campus_meta.json` 的 `buildings[]`）；只有建筑平面位置与轮廓严格来自 OSM 基线。

## 1. 交付文件（均在 `model/`）

| 文件 | 说明 |
|---|---|
| `hz_campus.glb` | glTF 2.0 二进制，15,917,972 bytes（15.18 MB），标准 +Y up；只含核心材质/网格/节点，无外部贴图、无扩展、全部材质 `doubleSided:true`。 |
| `hz_campus_meta.json` | 48 栋全部基线字段 + `footprint_local_m`、9 个机位 `views`、7 个分组 `groups`、`anchors`、`campus_world_boundaries`、`tree_instances`、`tree_prototypes`、统计与来源/限制。 |
| `hz_build_stats.json` | 构建/导出日志、逐组三角面、实际材质/节点统计（`gltf_stats` 为权威），无 ERROR。 |
| `hz_campus_massing.step` | LOD200 体量：48 栋各为 1 个独立 OCC 实体棱柱（由 OSM 足迹直接挤出至标称高度），毫米，世界 XY=东/北；共 48 solids，均单一实体；带按风格配色。 |
| `hz_campus_site.dxf` | 2D 总平面，米；图层含边界、城市道路、校内路、运动场、田径场、建筑轮廓及 `id / 名称 / L层数 / H高度` 标注、广场、树冠圆、校门。 |
| `hz_model_notes.md` | 本说明。 |

SHA-256（`hz_campus.glb`，2026-12-24 21:57 修复周边道路托底后的最终版）：`9C8071E37812355A6C8E4311496515738054FBD03A6A896D5301DEAF97739D92`

## 2. 独立重建命令

```powershell
cd D:\创造\hangzhou_campus
$env:PYTHONIOENCODING = "utf-8"
python src\hz_export_glb.py      # 重新读取 data/ 并重建 GLB + meta + stats（约 3–5 秒）
python src\hz_export_cad.py      # 可选：重建 STEP + DXF（约 4 秒，依赖 cadquery / ezdxf）
```

源码：`src/hz_scene.py`（与杨汛桥同构的 Scene/Object3D/Face + 向量/ear_clip/oriented_frame 工具；纯通用数据结构，无任何杨汛桥几何）、`src/hz_build.py`（材质库、屋顶/立面/门窗/阳台/幕墙/门廊求解器、16 类建筑风格生成器、场地/运动场/入口/乔木原型实例化、`build_scene()`）、`src/hz_export_glb.py`、`src/hz_export_cad.py`。
每次导出是确定性的（固定随机种子）；未修改/移动/旋转任何建筑的 OSM 足迹。输入依赖：`data/buildings.json`（B 基线）、`data/name_mapping.json`（Lead 名称/层数/高度/风格，运行时读取最新）、`data/site/site_features.json`（D 场地：边界/道路/运动场/广场/入口/240 个乔木候选点）。

## 3. 场景接口（供 Lead CPU 渲染器 / F）

```python
import sys; sys.path.insert(0, r'D:\创造\hangzhou_campus\src')
from hz_build import build_scene
S = build_scene()             # 约 1 秒
S.objects                     # OrderedDict[name -> Object3D]
S.materials                   # OrderedDict[name -> '#rrggbb']（sRGB hex）
S.material_defs               # name -> {metallic, roughness, alpha, emissive}
S.ground                      # list[{name, mat, pts:[(x,y,z)], z, order, group}] 平面叠层（道路/场地/运动场线）
S.tree_instances              # list[{prototype,x,y,height,canopy_radius,rotation,...,source_point_id}]
S.tree_variants               # {proto: {title, species_note, faces:[Face 局部ENU, 冠幅半径≈1, 树高≈1]}}
S.stats / S.meta / S.build_log
```

- `Object3D`: `.name .group .kind .meta .faces`；`Face`: `.verts [(x,y,z) ENU metres] .mat .outline`。渲染器可按 `(object, material)` 分桶平涂；法线可用面顶点叉积/Newell。与 `D:\创造\zjsru_yangxunqiao_campus\src\scene.py` 的 CPU 渲染假设兼容。
- **`S.objects` 中有一个 `kind == "tree_cache"` 的 “乔木实例合并缓存（供CPU渲染器）”**：已经按实例位置/旋转/冠幅/树高把 4 种原型的叶/干材质面合并进一个普通 Object3D（共 26,196 tri），通用 CPU 渲染器不需另写实例逻辑即可画出树木。GLB 导出时**跳过**该缓存，改用 4 个共享 prototype mesh + 219 个实例节点，因此不要在 GLB 端再导入 cache（不会重复）。
- `S.ground` 的 `z` 已按 `GZ(order)=0.014*order` 抬升以获得稳定的画家序/深度序；GLB 中作为各 GRP 下的 `GroundOverlays_*` mesh 的材质 primitive 保存。建筑本体从 z=0 起，未作任何抬升。

## 4. GLB 结构、坐标与统计（权威：`hz_build_stats.json` / `gltf_stats`）

- 根：`HZ_Campus_Root`；7 个一级 GRP 节点：`GRP_00_Terrain`, `GRP_01_Roads_and_Paving`, `GRP_02_Water`（**空组**：校区红线内 OSM 无真实水体，未造湖；运河仅在校外环境，未建）, `GRP_03_Sports`, `GRP_04_Buildings`, `GRP_05_Entrance`, `GRP_06_Landscape`。
- `GRP_04_Buildings` 下 **48 个独立节点**：`HZ-S-01 … HZ-S-33`（33）+ `HZ-N-01 … HZ-N-15`（15）；每节点对应一个独立 mesh（同栋细部按材质合成多 primitive，不跨栋合并）。`node.name = "<id> <中文名>"`，`mesh.name` 同；`node.extras` 含 `id,name,short_name,category,category_schema,campus,levels,height_m,style,name_status,status,status_note,evidence,sources,notes,summary,way_id,evidence_level,footprint_area_m2,note,builder_style`。
- 坐标：建模世界为 ENU 右手米制 `+X东 +Y北 +Z上`，地面 `z=0`。GLB 为标准 glTF 2.0 `+Y up`，右手：`(X,Y,Z)_gltf = (x_east, z_up, -y_north)`，即 **glTF +X=东，+Y=上，+Z=南，-Z=北**。未烘焙任何旋转，建筑节点无额外 transform（单位阵）；相机/查看器可直接按 glTF 默认 Y-up。
- 材质：132 个实际使用材质，全为 glTF core `pbrMetallicRoughness`：sRGB hex→线性 `baseColorFactor`，带 `metallicFactor/roughnessFactor`，`doubleSided:true`；无贴图/无图片/无扩展。
- 三角面（**实例化后实际渲染口径**）：**287,912** = Buildings 244,288 + Roads_and_Paving 8,070 + Sports 2,518 + Landscape 31,738（乔木实例 26,196 + 绿篱/花池/家具 5,542）+ Entrance 1,232 + Terrain 66。等于 `triangles_by_group` 之和；4 个共享 prototype mesh 定义不重复计入。
- 网格/节点/显存顶点：61 meshes、284 nodes、507,104 个去重索引顶点（4 个树原型只存一份）。
- 乔木：实际实例 **219** 株（D 的 240 个候选点经建筑/道路/运动场/广场/中轴/自建硬景避让后放置；任务要求 200–400，已满足）。4 个共享低模原型：`T1_round_evergreen` 130 tri、`T2_spreading_deciduous` 128 tri、`T3_conical_evergreen` 90 tri、`T4_ornamental_small` 116 tri（实际 glTF 数与面数口径一致）。GLB 中每个实例是 `GRP_06_Landscape` 下独立轻量节点 `Tree_T1_001 …`，引用共享 mesh，带 translation / Y-轴四元数 rotation / scale(冠幅半径, 树高, 冠幅半径)。**任何文档/HTML 写实例数请统一为 219，不要写 240。**
- 视图：`meta.views` 9 个机位（Lead 要求≥6）：`overview_hero`, `south_gate_axis`, `library_front`, `teaching_axis`, `north_arena`, `track_grandstand`, `north_towers`, `north_campus_overview`, `west_living`。每项含 `eye,target,fov`（已是 glTF Y-up 米制）、`eye_world_enu,target_world_enu`（ENU 米制）、`cam{eye,target,fov}`、`title`、`key`。

## 5. 逐栋生成策略与实际高度自检

| 风格 style | 栋（主要） | 处理要点 |
|---|---|---|
| `library_landmark` | S-20 | 低长裙房 + 27 根通长石柱廊 + 中央宽台阶/玻璃门斗 + 蓝绿三连多坡玻璃中庭；暖浅灰石塔楼：两端厚重书挡石墩、顶部通长蓝玻璃带、书挡蓝玻璃竖槽、中部 7 开间横向蓝玻璃带 + 浅灰壁柱、深色金属竖梃；屋顶设备/水箱；标称 11 层 48 m。 |
| `arena` | N-05 | 大跨度桶形拱金属屋面（42 站×14 段）、22 道横向结构肋 + 纵向立缝、5×13 抬升条形采光顶、南侧蓝玻璃山墙+银色竖梃；浅灰巨石门式框 + 多道横梁、前挑钢雨棚、两翼玻璃盒、红褐宽台阶台基；红褐/银灰立面。标称 4 层 28 m。 |
| `grandstand` | N-04 | 7 级混凝土看台+灰蓝座席带、后墙/侧墙、两条坡道扶手、东侧栏杆；白色悬挑弧形罩棚 11 根弧形肋+7 根后柱，朝东面向田径场。标称 2 层 9.5 m（实际几何最高 9.27 m，-2.4%，在 ±5% 内）。 |
| `auditorium` | S-10 | 保留 OSM 半圆后殿；红褐粗石基座+象牙白上部墙、三层环状四坡石板瓦屋顶、6 柱神庙式门廊+山花+6 级宽台阶、高窗/上部小窗。标称 3 层 22.5 m。 |
| `canteen` | S-13 | 暖陶土/红砖墙、三层横向带窗+米白壁柱、深挑雨棚+红檐口+支柱、南入口玻璃门厅、屋顶条形采光帽/设备。标称 3 层 14 m。 |
| `office_stone` / `office_modern` | S-09 / S-14 | S-09 暖石基座+退台石塔（竖向石肋、蓝灰幕墙、顶部冠带）；S-14 三层暖石裙房+西翼修长幕墙板楼（石竖肋/银梃、屋顶机房、裙房绿化带）。S-14 塔楼平面已检查完全落在 OSM 裙房足迹内。 |
| `lab` / `academic_modern` | S-19 / N-10 | S-19 红砖基座+砂色上部、带窗、砖扶壁、排气筒；N-10 冷灰浅色预制墙、蓝灰幕墙、铝遮阳竖板、屋面太阳能集热排+机房/排气管。 |
| `dorm_tower` | N-01, N-02 | 21 层 75.6 m 双塔（致勤北楼 A/B 座推定）：暖石两层基座、米白主体、砖玫瑰色竖向装饰墩、南向大量玻璃栏板阳台/空调位+搁板、屋顶机房/水箱/花架。 |
| `teaching_traditional` / `academic_traditional` | S-25…32, S-03/05/07/08/11/12/15/21/24, N-07/12 等 | 传统灰瓦四坡/组合坡屋顶环求解（真实 OSM 轮廓，含指状/凹角）、深红棕基座、白/米墙、规则窗列、线脚、S-25…32 六栋专属古典门廊/柱式。 |
| `dorm_service` | S-01/02/04/16/17/18/22/23, N-06/09/14 | 4 套浅灰白/砖红/暖米方案；阳台/外廊、规则窗带或带窗、空调位与屋顶设备。 |
| `connector` / `ancillary` / `gatehouse` | S-29/30, N-03；S-06,N-13,N-08,N-11；S-33,N-15 | 连廊门厅沿用灰瓦小坡顶或现代石框玻璃裙房；一层设备/门卫为低矮平屋面；小体量二层附属用克制传统小坡顶。 |

**高度审计（独立解码 GLB 顶点包围盒）**：48 栋全部通过 `0.975 ≤ maxY/meta.height_m ≤ 1.025`。仅三栋非严格等标高：S-20 49.06/48.0（+2.21%，书挡石墩顶部压顶装饰）；N-05 28.03/28.0（+0.11%，屋脊肋条）；N-04 9.27/9.5（-2.42%，罩棚实际顶高）。其余 45 栋 maxY 精确等于标称高度。首版曾出现的 N-01/02(+60 m)、N-05 玻璃山墙飞刺、S-20 石墩超高、N-03/10、S-13/19 及各小体量超标均已修复（根因：层带返回值误读、一处顶点分量、box 绝对顶/高度的混用、屋顶通风格栅超高）。

**材质修复**：`frame_silver_dark → #8d9496 (metallic .55 / rough .42)`、`brick_rose → #a8695a (rough .88)` 已加入调色板，`unknown_materials: []`。

## 6. 场地、运动、入口、景观

- **地形**：校外 `terrain_urban` 灰米基底（单一矩形，ENU `x∈[-950,930] m, y∈[-588,995] m`；glTF `x∈[-950,930], z∈[-995,588]`，由 `build_site()` 按实际绘制的全部建筑/边界/运动场/树木/道路条带几何自动求包围盒 + 18 m 余量，保证所有城市道路/人行道/路缘/中心线均落在基底之上，不出现悬空薄片；范围写入 `meta.terrain_urban_enu_bbox` 与 `meta.terrain_urban_gltf_xz_bbox`）；南/北校区红线（D 数据）内 `ground_campus` 绿地 + 内圈浅色场地示意。
- **道路**：城市环境仅保留具名主要道路（舟山东路、湖州街、沈半路、树人街、东教路、衢州东街、台州路等）：人行道/路缘/沥青行车道/黄色中心线分层叠放，与校内路明显区分；校内按 D/OSM 全部绘制（车行沥青/服务路/步道 0.014m 层序），名义宽度见 D。O(M) 聚合为每 GRP 一个多材质 mesh，不增加节点数。
- **运动**：北校区标准田径场 SP-524383311 以椭圆/直段参数（中心 ENU(306.55,216.95)，外弧半径49.05 m、内弧39.75 m、直段半长40.3 m）程序化建 6 道红跑道+7 条白分道线+内场草坪/割草条纹+105×68 m 足球场全套白线（边线、中线、中圈、罚球区、小禁区、点球点、角球弧）；南、北校区其余室外球场（南西侧 5 片篮球、东侧 2 片、北校区 5+2 篮球/排球/足球等）按 D 的 OSM 轮廓着色并加边界线/中圈（类别色：蓝、绿、砖红低饱和）。**尺寸/标线为示意；D 指出北田径场本身是 OSM leisure=pitch 推定。**
- **广场/入口**：南门（EN-01，-33.6,-377.1）门柱、折返开启的金属栅栏门、门卫旁名称景墙；口部广场 + 南中轴仪式步道 + 椭圆广场 + 树人之家前庭 + 树人广场示意椭圆 + 图书馆前庭；北门（EN-04，179.6,-11.5）门柱/标识/栅栏；北校区体育馆前广场、田径场南广场。北校区 N-15 与南校区 S-33 门卫仍作为独立建筑保留在 Buildings 组。
- **旗杆/景石**：南门内广场旗杆（-24.0,-344.0，金属杆+旗形示意）；景石已从原中轴位置移至前庭西缘 (-58.5,-349.2) 并缩小（主石1.45×0.88×0.66 m 半径），避免遮挡 10_human_axis 人视机位。二者均标 `illustrative:true`。
- **界墙/围栏**：OSM 无 barrier，未伪造连续围墙；入口区以示意门区表达，绿地以绿篱/树阵柔化边界。
- **景观**：树人广场低矮几何绿篱双环、中心圆形花池/球形灌木、四组斜向绿篱+草坪图案（抽象几何，不复制校徽）、教学组团间绿篱带、入口绿篱、体育馆台阶两侧花池；路灯约50+、长椅/垃圾箱/导向标识适量；全部合并入少数 Landscape 对象。
- 真实水体：校区红线内 OSM 未给出水体，未造湖；`GRP_02_Water` 保留空组并注明。

## 7. 已知限制（请在 README/汇报中保留）

1. 仅建筑平面位置/轮廓为 OSM 真实数据；高度、层数、名称、功能风格与立面细部是公开资料/官方航拍线索的**推定或示意**，尤其 S-20 塔楼组合、N-05 屋面/立面细部、S-13/S-14/S-19/N-10 的造型不是实测复刻。
2. 传统楼、宿舍楼、科研/行政楼的阳台空调位、屋顶设备、竖向分格、颜色方案为程序化克制示意；不代表现状逐窗/逐设备真实。
3. 广场边界、中轴铺装、绿篱图案、入口门柱/旗杆/景石、路灯座椅标识、城市道路简化环境、田径场线位尺寸均为**示意设计**，不是测绘或现状设施清单。
4. 乔木位置为 D 的 240 候选点过滤后 219 株程序布点；4 个原型为通用低模形状（阔叶圆冠/落叶开展/塔形针叶/小乔花灌木），并非逐株树种鉴定。
5. STEP 为 LOD200 体量棱柱（每栋 1 个实体，按标称高度挤出、mm、无立面细节）；DXF 为 2D 示意总平面，均不可用于施工/报建/面积核算。
6. 非照片级逼真材质（纯色 PBR + 平面法线）；树冠、灌木为低模多面体意向；主塔/体育馆等复杂曲面由分面近似。
