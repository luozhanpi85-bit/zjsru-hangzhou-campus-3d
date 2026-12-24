# 杭州拱宸桥校区数据 Schema（Lead 冻结接口 v1）

## 1. 目标与隔离
- 目标：浙江树人学院杭州拱宸桥校区（杭州市拱墅区上街街道树人街8号；旧资料偶见“树人路/树人街66号”，报告中记录沿革）。
- 严禁使用任何绍兴杨汛桥校区的边界、建筑轮廓、道路、湖体、坐标、照片或楼名几何。复用杨汛桥项目的仅限通用代码思想、导出/交互技术路线与文档版式。
- 独立项目根：`D:\创造\hangzhou_campus`。

## 2. 坐标、单位与日期
- 原始地理坐标保留 WGS84 (lon, lat, deg)，来源 OSM/公开资料。
- 模型坐标：以杭州校区南、北校区总体包围盒中心为原点的局部切平面直角坐标系，单位米：`+X 东`、`+Y 北`、`+Z 上`，`ground z=0` 为局部基准（不是实测黄海高程）。
- 经纬度→米：以 origin (lat0, lon0) 为基准的等距圆柱近似：
  - `x = (lon - lon0) * 111320 * cos(radians(lat0))`
  - `y = (lat - lat0) * 110540`
  - 保留 `origin_lon, origin_lat` 与转换说明；定位误差预计 < 1–2 m（相对精度足够校园级展示，非测绘）。
- 采集/访问日期统一 2026-12-24（报告注明）。面积单位㎡，高度/坐标 m（STEP 导出 mm）。

## 3. 目录与写入边界
| 角色 | 写入范围 |
|---|---|
| Lead | `data/schema.md`, `src/`, `model/`, `views/`, `docs/`, `web/` 最终整合；不改动他人正在写的子目录 |
| Agent A | `research/official/` |
| Agent B | `data/raw/`, `data/buildings.csv`, `data/buildings.json`, `data/campus_geography.json`, `research/maps/` |
| Agent C | `research/imagery/` |
| Agent D | `data/site/` |
| Agent E | `src/hz_scene.py`, `src/hz_build.py`, `src/hz_export_glb.py`, `src/hz_export_cad.py`, `model/hz_*` |
| Agent F | `web/` |
| Agent G | `qa/`（只读其他目录） |

## 4. 建筑台账字段（`data/buildings.json`）
每栋一条（或一簇一栋；所有独立可辨建筑尽可能一条）：
`id` (稳定 `HZ-南/北-序号`，如 `HZ-S-01`), `name` (正式/习惯名称或中性名), `name_status` (`已核实`/`公开介绍`/`地图线索`/`待核实`), `category` (`教学楼`/`图书馆`/`行政楼`/`实验楼`/`宿舍`/`食堂`/`体育`/`公共`/`附属`/`其他`), `campus` (`南校区`/`北校区`), `zone` (分区), `footprint` (WGS84 [[lon,lat],...]; 若需要可附本地米制), `centroid` [lon,lat], `area_m2`, `levels` (int or null), `height_m` (示意值; null if unknown), `evidence`: {`name`,`footprint`,`levels`,`height`,`facade`} 各为 A/B/C/D, `sources` [source IDs], `clues` 说明, `notes`, `status` (`可靠`/`推定`/`待核实`), `floor_height_logic`。

## 5. 来源表字段（Agent A；每行）
`sid`, `title`, `url`, `publisher`, `pub_date`, `access_date` (2026-12-24), `type` (official/designer/contractor/media/photo/map), `supports`, `cannot_prove`, `notes`。

## 6. 场地数据（Agent D；`data/site/site_features.json`）
- `roads`: [{`id`,`source_id`,`highway`,`name`,`width_m` (名义),`centerline` WGS84 或本地,`kind`: `vehicular`/`footway`/`service`/`cycleway`/`boundary`}]
- `water`: 如有真实水体/喷泉/水池，须附来源；无依据不得造湖。
- `sports`: 跑道、球场、看台（OSM leisure/pitch + 图片佐证）。
- `entrance`/`plaza`/`green`/`steps`/`walls`/`parking`: 有资料才列。
- `vegetation_points`: 程序化候选点（需给出避让规则；不是实测）。

## 7. 模型接口（Agent E 输出，Agent F 读取）
- `model/hz_campus.glb`：glTF 2.0 二进制，单位 m，+Z up；根节点按 `GRP_*` 分组；建筑节点 `name` 以稳定 ID 开头；`extras` 至少含 `id`,`name`,`category`,`campus`,`evidence`,`status`。
- `model/hz_campus_meta.json`：{`campus`,`crs`,`origin`,`units`,`buildings`:[每栋 id/name/category/campus/levels/height_m/evidence/status/source_summary], `stats`:{nodes,triangles,meshes,materials,trees,...}, `views`:[相机预设], `groups`:[...]}。
- 可选 CAD：`model/hz_campus_massing.step`（LOD200 每栋独立实体/重点建筑拆分）、`model/hz_campus_site.dxf`（2D 总平面）。

## 8. 证据等级（按属性独立）
- A：官方图纸/测绘/官方地图/现场核实且对象匹配明确；
- B：官方照片/官方介绍或多个独立可靠来源交叉印证；
- C：单一可靠公开来源或可辨识影像推断；
- D：仅有地图轮廓、比例估算或程序化简化。

## 9. 命名/展示纪律
- 所有建筑名称须注明状态；无依据楼名用中性编号；不得把 GitHub/第三方数字孪生 demo 的楼名当作官方；
- “贺田图书馆”等名称仅在杭州校区有官方资料支持时才可使用；不得从杨汛桥项目迁移；
- 不确定立面用克制通用窗带/幕墙节奏并注明“示意”，不得用贴图伪造细节；所有视图/页面/报告显著标注“资料复原示意（非测绘）”。
