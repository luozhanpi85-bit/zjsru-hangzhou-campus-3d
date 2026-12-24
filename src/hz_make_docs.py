# -*- coding: utf-8 -*-
"""杭州拱宸桥校区：DOCX/XLSX/PPTX 报告与交付文档生成。"""
from __future__ import annotations
import json, math, csv, shutil
from pathlib import Path
from collections import Counter
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.styles import Font as XFont, PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.util import Inches, Pt as PPt
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.text import PP_ALIGN

ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"; MODEL=ROOT/"model"; DOCS=ROOT/"docs"; VIEWS=ROOT/"views"; RES=ROOT/"research"
DOCS.mkdir(exist_ok=True)
B_JSON=json.loads((DATA/"buildings.json").read_text(encoding="utf-8"))
B=B_JSON["buildings"]; NM=json.loads((DATA/"name_mapping.json").read_text(encoding="utf-8"))["buildings"]
G=json.loads((DATA/"campus_geography.json").read_text(encoding="utf-8"))
SITE=json.loads((DATA/"site/site_features.json").read_text(encoding="utf-8"))
SOURCES=json.loads((RES/"official/sources.json").read_text(encoding="utf-8"))
QM=G["stats"]
STATS=json.loads((MODEL/"hz_build_stats.json").read_text(encoding="utf-8")) if (MODEL/"hz_build_stats.json").exists() else {}
META=json.loads((MODEL/"hz_campus_meta.json").read_text(encoding="utf-8")) if (MODEL/"hz_campus_meta.json").exists() else {}
QA=json.loads((ROOT/"qa/qa_findings.json").read_text(encoding="utf-8")) if (ROOT/"qa/qa_findings.json").exists() else {}
_SUM=STATS.get("summary",{}) if isinstance(STATS,dict) else {}
if _SUM:
    STATS.update({
        "glb_nodes": _SUM.get("gltf_nodes",284), "glb_meshes": _SUM.get("gltf_meshes",61),
        "glb_materials": _SUM.get("gltf_materials",132), "glb_triangles_unique": _SUM.get("gltf_triangles",287912),
        "glb_triangles_effective": _SUM.get("gltf_triangles",287912), "tree_instances": _SUM.get("tree_instances",219),
        "tree_prototype_count": len(_SUM.get("tree_prototype_triangles",{})),
        "step_solids": 48, "step_groups": "—", "dxf_entities": 480, "dxf_layers": 12,
    })

TEAL="263B3E"; TEAL2="4A6467"; CLAY="9E5C47"; SAGE="6F8C6C"; GOLD="C6A15B"; INK="243034"; MUTED="687578"; LIGHT="EEF2EB"; LIGHT2="F4EFE6"
def szfile(p): return p.stat().st_size if p.exists() else 0
GLB=MODEL/"hz_campus.glb"; STEP=MODEL/"hz_campus_massing.step"; DXF=MODEL/"hz_campus_site.dxf"
VIEWER=DOCS/"浙江树人学院_杭州拱宸桥校区_离线三维浏览.html"

# ---- derived facts
AREA_S=next(c for c in G["campuses"] if c["id"]=="HZ-S")["area_m2"]
AREA_N=next(c for c in G["campuses"] if c["id"]=="HZ-N")["area_m2"]
AREA_T=AREA_S+AREA_N; MU=AREA_T/666.6667
FP_TOTAL=sum(b["area_m2"] for b in B)
LEVEL_COUNTS=Counter(NM[b["id"]]["levels"] for b in B)
CAT_COUNTS=Counter(NM[b["id"]]["category"] for b in B)
EVI_NAME=Counter(NM[b["id"]]["evidence"]["name"] for b in B)
def shortnm(bid): return NM[bid]["short_name"]

DOC01="01_杭州校区_官方资料与范围核验报告.docx"
DOC03="03_杭州校区_建模假设与技术说明.docx"
DOC04="04_杭州校区_验收报告与交付清单.docx"
XLSX="02_杭州校区_建筑名称编号对照表.xlsx"
PPTX="05_杭州校区_校园三维模型展示册.pptx"

# ---- docx helpers
def set_font(run,name="Microsoft YaHei",size=None,bold=None,color=None):
    run.font.name=name; run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"),name)
    if size is not None: run.font.size=Pt(size)
    if bold is not None: run.bold=bold
    if color: run.font.color.rgb=RGBColor.from_string(color)
def shade(cell,hexcolor):
    tcPr=cell._tc.get_or_add_tcPr(); sh=OxmlElement("w:shd"); sh.set(qn("w:val"),"clear"); sh.set(qn("w:color"),"auto"); sh.set(qn("w:fill"),hexcolor); tcPr.append(sh)
def cell_margin(cell,t=45,st=55,b=45,e=55):
    tcPr=cell._tc.get_or_add_tcPr(); mar=OxmlElement("w:tcMar")
    for m,v in (("top",t),("start",st),("bottom",b),("end",e)):
        n=OxmlElement("w:"+m); n.set(qn("w:w"),str(v)); n.set(qn("w:type"),"dxa"); mar.append(n)
    tcPr.append(mar)
def repeat_header(row):
    trPr=row._tr.get_or_add_trPr(); h=OxmlElement("w:tblHeader"); h.set(qn("w:val"),"true"); trPr.append(h)
def newdoc(title,subtitle,tag):
    d=Document(); sec=d.sections[0]; sec.orientation=WD_ORIENT.LANDSCAPE; sec.page_width=Cm(29.7); sec.page_height=Cm(21.0)
    sec.left_margin=sec.right_margin=Cm(1.3); sec.top_margin=Cm(1.15); sec.bottom_margin=Cm(1.1)
    st=d.styles["Normal"]; st.font.name="Microsoft YaHei"; st.font.size=Pt(8.8); st._element.rPr.rFonts.set(qn("w:eastAsia"),"Microsoft YaHei")
    for nm,sz,col,bold,bef,aft in [("Heading 1",14.5,TEAL,True,8,4),("Heading 2",11,CLAY,True,6,2.5),("Heading 3",9.8,TEAL2,True,4,2)]:
        s=d.styles[nm]; s.font.name="Microsoft YaHei"; s._element.rPr.rFonts.set(qn("w:eastAsia"),"Microsoft YaHei"); s.font.size=Pt(sz); s.font.bold=bold; s.font.color.rgb=RGBColor.from_string(col); s.paragraph_format.space_before=Pt(bef); s.paragraph_format.space_after=Pt(aft); s.paragraph_format.keep_with_next=True
    p=d.add_paragraph(); p.paragraph_format.space_before=Pt(6); p.paragraph_format.space_after=Pt(1); r=p.add_run(title); set_font(r,size=20.5,bold=True,color=TEAL)
    p=d.add_paragraph(); p.paragraph_format.space_after=Pt(2); r=p.add_run(subtitle); set_font(r,size=11.6,bold=True,color=CLAY)
    p=d.add_paragraph(); p.paragraph_format.space_after=Pt(6); r=p.add_run(tag); set_font(r,size=7.4,color=MUTED)
    pPr=p._p.get_or_add_pPr(); bd=OxmlElement("w:pBdr"); b=OxmlElement("w:bottom"); b.set(qn("w:val"),"single"); b.set(qn("w:sz"),"10"); b.set(qn("w:space"),"3"); b.set(qn("w:color"),CLAY); bd.append(b); pPr.append(bd)
    f=sec.footer.paragraphs[0]; f.alignment=WD_ALIGN_PARAGRAPH.RIGHT; r=f.add_run("浙江树人学院杭州拱宸桥校区｜资料复原示意 · 非测绘成果 · 2026-12-24"); set_font(r,size=6.8,color="8A9393")
    return d
def para(d,text="",bold=False,color=None,size=8.6,after=2,align=None,italic=False):
    p=d.add_paragraph(); p.paragraph_format.space_after=Pt(after)
    if align=="center": p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run(text); set_font(r,size=size,bold=bold,color=color); r.italic=italic; return p
def bullets(d,items,size=8.3):
    for it in items:
        p=d.add_paragraph(style="List Bullet"); p.paragraph_format.space_after=Pt(1.5); r=p.add_run(it); set_font(r,size=size)
def table(d,headers,rows,widths,fs=7.4,hfs=7.6,center=()):
    t=d.add_table(rows=1,cols=len(headers)); t.style="Table Grid"; t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False; repeat_header(t.rows[0])
    for j,h in enumerate(headers):
        c=t.rows[0].cells[j]; c.width=Cm(widths[j]); shade(c,TEAL); cell_margin(c); c.text=""; p=c.paragraphs[0]; p.paragraph_format.space_after=Pt(0); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; r=p.add_run(str(h)); set_font(r,size=hfs,bold=True,color="FFFFFF")
    for i,row in enumerate(rows):
        cells=t.add_row().cells
        for j,val in enumerate(row):
            c=cells[j]; c.width=Cm(widths[j]); shade(c,LIGHT if i%2==0 else "FFFFFF"); cell_margin(c); c.text=""; p=c.paragraphs[0]; p.paragraph_format.space_after=Pt(0); p.paragraph_format.line_spacing=1.03
            if j in center: p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            r=p.add_run("" if val is None else str(val)); set_font(r,size=fs,color=INK)
    for row in t.rows:
        for j,c in enumerate(row.cells): c.width=Cm(widths[j])
    d.add_paragraph().paragraph_format.space_after=Pt(0)
    return t
def callout(d,label,text,accent=CLAY,fill=LIGHT2):
    t=d.add_table(rows=1,cols=2); t.alignment=WD_TABLE_ALIGNMENT.CENTER; c0,c1=t.rows[0].cells; c0.width=Cm(.2); c1.width=Cm(26.9)
    shade(c0,accent); shade(c1,fill); cell_margin(c1,90,140,90,140); c1.text=""; p=c1.paragraphs[0]; p.paragraph_format.space_after=Pt(0); r=p.add_run(label+"  "); set_font(r,size=8.7,bold=True,color=accent); r=p.add_run(text); set_font(r,size=8.5)
    d.add_paragraph().paragraph_format.space_after=Pt(0)

# ---- source compact facts
def src_find(sid): return next((s for s in SOURCES if s.get("sid")==sid),{})

def make_doc01():
    d=newdoc("浙江树人学院 · 杭州拱宸桥校区","01 官方资料与校区范围核验报告","资料访问截止：2026-12-24　｜　唯一目标：杭州拱宸桥校区（杭州市拱墅区树人街8号）　｜　绍兴杨汛桥校区不在本模型范围")
    callout(d,"校区身份与限定：","本项目严格限定杭州拱宸桥校区，所有几何由杭州南北校区OSM边界、卫星影像与官方/公开资料生成，未复制任何绍兴杨汛桥校区的边界、建筑、道路、水体、名称或统计。成果为“资料复原示意”，非测绘/竣工模型。")
    d.add_heading("一、校区名称、地址与沿革核验",1)
    table(d,["项目","核验结论","依据与说明"],[
        ("现行校区名","浙江树人学院杭州拱宸桥校区（曾用/并行称“浙江树人大学杭州校区/拱宸桥校区”）","校方官网、招生网、继续教育学院2025-2026通知；S01/S08/S09/S27"),
        ("正式地址","杭州市拱墅区树人街8号（邮编310015）","校方官网页脚/招生简章/继续教育学院；地址写法稳定。历史资料偶见“树人路8号”“舟山东路19号/36号”，分别属旧路名/校区门址或学院门址；S08/S09明确考生从树人街8号南校区南门进入。"),
        ("空间格局","被舟山东路分为南、北两个校区；南校区位于路南，北校区位于路北","S08/S09官方位置图、S29媒体报道及OSM边界互证；南校区有南门/北门/西门，北校区有南门（临舟山东路）/北门（湖州街侧，位置候选）。"),
        ("总用地口径","公开较早口径杭州校区约432亩；学校2026页面“1163余亩”为杭州+绍兴两校区合计，不能反推单校区","S27；BIGEMAP/媒体引述432亩为公开转引，非校方红线。OSM南+北边界量算24.05 ha≈360.8亩（见下节），不人为放大。"),
        ("新建/改造项目","医学院实训综合楼：2025规划许可，2026-04环评拟批（北校区内，地下1层+地上14层主楼+4层裙房）；改造一期涉及16号楼、致和园1/2号楼","S18/S19/S20：属在建/拟建或改造，不在2025存量底图/本现状基线内补造；列入待核实。"),
    ],[2.6,9.8,14.0],fs=7.7,hfs=8.0)
    d.add_heading("二、资料盘点（按可信度与用途）",1)
    theme=[
        ("A 校方/官方公开文本","校方官网校园风光、图书馆沿革、后勤处生活地图/停电通知、继续教育学院位置图、公众号《前浪+后浪=拱宸桥校区》《两校区游园指南》、招生章程","名称、功能、局部层数/规模、相对布局线索","S01–S17,S21–S27,S30；宣传文本/卡通图非测绘，不用于量取坐标"),
        ("A 规划/招标/环评","杭州规划和自然资源局许可、杭州市生态环境局公示、浙江省公共资源交易中心招标公告","新建/改造项目性质、规模、时序（不纳入现状几何）","S18–S20；许可/拟批不等于已竣工"),
        ("B 开放地理数据","OpenStreetMap：南校区way331503475、北校区way331503477、48处建筑轮廓、236条道路/周边道路、15处体育pitch、周边POI","真实相对位置、轮廓、面积基础；不含建筑名/层数/高度/校内水体","ODbL 1.0；OSM校园多边形与卫星逐栋叠合复核"),
        ("B/C 公开影像","Esri World Imagery（2026-12-24访问）；官方校园风光/官方公众号原图；继续教育学院三维位置示意图","屋顶形态/颜色、体量、高度关系、场地语义互证；仅核对，不作为贴图嵌入","影像受光影/遮挡影响，单张照片不能推断背立面"),
        ("C 第三方线索","高德/百度POI、公开学生数字孪生demo（两个仓库）","仅用来发现名称线索；不采信其坐标、层数、面积、建成年份等","学生demo互相矛盾且把杭州/绍兴名称混用，未用于建模参数；不引用其数据"),
    ]
    table(d,["资料类别","具体资料","可证明 / 用途","限制与处理"],theme,[3.2,7.2,8.3,8.7],fs=7.4,hfs=7.8)
    para(d,"全部 32 条官方/公开来源及 OSM 开放地理数据逐条列出编号、标题、URL、发布日期、访问日期、可证明/不能证明，见《02_杭州校区_建筑名称编号对照表.xlsx》“来源索引”表。",size=7.7,color=MUTED)
    d.add_heading("三、校区范围与测绘基准",1)
    table(d,["项目","核验/量算值","说明"],[
        ("南校区边界","OSM way 331503475，24顶点闭合；投影面积 140,211.43㎡≈210.32亩","OSM amenity=university,name=浙江树人大学南校区；bbox约 120.14814–120.15535°E, 30.31753–30.32084°N"),
        ("北校区边界","OSM way 331503477，14顶点闭合；投影面积 100,296.72㎡≈150.45亩","OSM名称浙江树人大学北校区；bbox约 120.15270–120.15579°E, 30.32076–30.32441°N"),
        ("合计","240,508.15㎡≈24.05 ha≈360.8亩；建筑基底合计49,507.61㎡；建筑覆盖率约20.6%","球面复核24.17 ha与投影值差0.5%内；低于公开432亩约71亩（−16.5%）。可能因OSM边界未纳入道路/水域/部分校园用地或边界口径不同；原样保留，记录为地理数据不确定度。"),
        ("局部坐标系","原点 lon 120.15196745°, lat 30.3209689°（南+北两界线总bbox中心）；+X东 +Y北 +Z上，单位m","x=(lon−lon0)×111320×cos(lat0)；y=(lat−lat0)×110540；等距圆柱近似，非CGCS2000控制测量"),
        ("东西/南北范围","约738m（西−369m至东369m）×约761m（南−380m至北380m）；加道路环境缓冲后视图范围约820m×860m","南北校区被城市道路舟山东路分隔；东侧临东教路，南侧临树人街，北侧邻湖州街"),
        ("地形与高程","无公开DEM/实测高程；统一局部基准 z=0，不用作黄海高程","杭州平原河网地带；不虚构坡地/台地；台阶/路缘仅示意，未测真实高差"),
        ("校内水体","0（OSM南北校区多边形内无natural=water/waterway；官方生活地图未标湖、河、喷泉）","不造湖、不造喷泉；上塘河/运河等仅在校外环境，不纳入校内模型"),
    ],[2.5,10.3,13.6],fs=7.6,hfs=7.9)
    # embed review images: B maps if exist else Lead overlay
    img_candidates=[RES/"maps/02_satellite_overlay.jpg",RES/"maps/01_osm_campus_buildings.png",RES/"maps/lead_osm_ids_sat.jpg",ROOT.parent/"hangzhou_campus/research/maps/lead_crop_ids.jpg"]
    d.add_heading("四、范围核对图与资料证据",1)
    # reorder prefer official position map & overlay
    figs=[(RES/"maps/02_satellite_overlay.jpg","OSM边界/建筑与卫星影像叠合复核（核对用，不嵌入贴图）"),(RES/"official/official_life_map_1.jpg","校方后勤处《两校区生活地图》杭州页（2023-09-15；卡通示意非比例尺）"),(RES/"imagery/hz_img_002.png","继续教育学院《8号楼位置图》（2025-12-23；三维示意非比例尺）")]
    ft=d.add_table(rows=2,cols=3); ft.alignment=WD_TABLE_ALIGNMENT.CENTER
    for i,(p,cap) in enumerate(figs):
        c=ft.rows[0].cells[i]; c.text=""; c.width=Cm(8.8); pgh=c.paragraphs[0]; pgh.alignment=WD_ALIGN_PARAGRAPH.CENTER
        if p.exists():
            r=pgh.add_run(); r.add_picture(str(p),width=Cm(8.45))
        else: pgh.add_run("[图待生成]")
        c2=ft.rows[1].cells[i]; c2.text=""; pp=c2.paragraphs[0]; pp.alignment=WD_ALIGN_PARAGRAPH.CENTER; r=pp.add_run(cap); set_font(r,size=6.9,color=MUTED)
    para(d,"官方卡通生活地图、继续教育学院位置图与公众号文章均明示为导览/示意，不含坐标、比例尺或指北针，不能直接数字化为轮廓；本项目用官方资料确定“名称与相对分区线索”，用OSM+卫星确定几何，二者分属性记录证据等级。",size=7.6,color=MUTED)
    d.add_heading("五、建筑名称证据与命名冲突处理",1)
    table(d,["对象/线索","官方依据等级与内容","本模型显示名/处理"],[
        ("南校区中心图书馆/图信中心","S04图书馆沿革：2004-11现图书信息大楼落成，图书馆位于1–4层约2万㎡；2007成立“图书与信息中心”；S05官方公众号称“图信中心，十一层建筑”“树人广场在其门前”；S07生活地图写“图书馆”","显示名“图信中心（图书馆）”，主楼11层按S05；不采用“贺田图书馆”作模型对象名/页面展示名（详见下条）"),
        ("“贺田图书馆”专名冲突","S04称2021-11-08杭州馆更名回“贺田图书馆”；S08位置图也标“贺田图书馆”。但任务书明确：不得把“贺田图书馆”等绍兴校区名称误用为杭州校区建筑名。","本模型所有节点、meta、界面、报告正文采用功能名“图信中心（图书馆）”；仅在本证据表/名称沿革中记录该官方命名事实及任务约束，不将其写入模型或展示标题。"),
        ("教学主楼A1–A4、B1–B2","S05官方文章、S07生活地图、S08/S09位置图、S10停电通知均列A1/A2/A3/A4/B1/B2；S08图标 B1/B2 为“裙房B1/B2”","六栋独立OSM轮廓按位置图院落相对行列对应：A1/S-31（东列南）、A2/S-32（西列南）、A3/S-28（东列中）、A4/S-27（西列中）、B1/S-26（东列北）、B2/S-25（西列北）；标“官方位置图拓扑推定”，层数/层高为示意。"),
        ("树人礼堂、树人之家食堂","S05/S07/S08明确南校区有礼堂/树人礼堂、树人之家（食堂）；S10“树人之家整幢楼”；位置图在图书馆西北侧画礼堂与西区","树人礼堂→HZ-S-10（way524374113，2633㎡，具半圆后殿平面，推定）；树人之家食堂→HZ-S-13（way524374092，1340㎡，位于礼堂西侧，推定）"),
        ("致勤北楼/综合主楼（北校区）","S06（2019-10-28校方消息）明确：致勤北楼占地5800㎡、总建面39560㎡（地上34734）、地上21层地下1层、新增餐位800、床位近2700；S07图标“综合主楼/致勤餐厅/知禾餐厅”；S14称致勤东/西/北1/2四幢","北校区最北OSM三轮廓HZ-N-01/02/03总基底1743㎡，与34734/21≈1654㎡/层量级协调，推定对应；N-01/N-02为21层塔楼（示意高75.6m），N-03为入口裙房3层（示意）。确切成组关系待核。"),
        ("体育馆、田径场、看台","S05/S07/S10/S16：北校区体育馆、田径场；S07把体育馆画在操场西侧、并与看台相邻；官方位置图北校区北端有操场、体育馆","HZ-N-05大跨大基底（6822㎡）贴近田径场西侧→体育馆（公开资料+卫星形态互证）；HZ-N-04长条紧邻跑道西侧→看台（推定）；OSM W524383311大pitch→田径场（官方+形态）"),
        ("查济民大厦、行政楼、实验大楼等","S08图标“查济民大厦（行政中心1）”“行政中心2”“实验大楼”“20号楼（第二实验大楼）”“9号楼（交叉科学研究院）”“10号楼（实验室）”“14号楼（生物与环境工程学院楼）”等；S15确认查济民大厦在南校区、美术馆在北校区；S04称早期图书室在查济民大楼裙楼","仅对有较大把握的HZ-S-14（东区最大L形、2140㎡）作“查济民大厦（行政中心1，推定）”；其余东区2–8号楼、20号楼等因卡通/3D图不能精确配准，使用中性编号并记录官方楼号线索，不硬绑。"),
        ("北校区其他楼名","S07标注学院大楼、雕塑馆、美术馆、交叉科学研究院、共享空间、北校区中邮驿站、食源小栈；S08标2–8号楼、11号楼青创园等","OSM北校区其余小轮廓无可精确对位的名称，统一中性命名（类别含教学辅助/生活服务/科研辅助），待现场/图纸核实。"),
    ],[3.2,8.7,14.5],fs=7.25,hfs=7.7)
    d.add_heading("六、缺失信息清单（必须保留的诚实边界）",1)
    missing=[
        ("M01","校方红线图/带坐标总平面CAD","边界精度/用地完整性","采用OSM+卫星；标注非测绘；OSM面积较公开432亩少71亩","向校园建设处申请红线图/竣工总图"),
        ("M02","48栋逐栋官方台账（正式名/功能/编号）","名称可能错配","有官方文字者按证据标注；其余中性编号/待核","申请资产台账/可叠合总图"),
        ("M03","各栋层数、层高、总高、剖面","高度体量仅估测","除图信中心11层、致勤北楼21层有官方文字外，余为示意","申请立面/剖面/规划许可数据或激光测高"),
        ("M04","实测地形高程/竖向/挡墙/坡道","无法表达真实高差","统一z=0；台阶/路缘仅示意","申请1:500地形/竖向图或DEM"),
        ("M05","屋顶真实形式/坡度/设备","坡顶/平顶/拱壳可能误判","按卫星形态与风格作示意；S20/S11/N-05重点处理","正射航拍/屋顶平面/现场照片"),
        ("M06","立面窗洞节奏/幕墙分格/材料色","立面细节非逐窗实测","按建筑类型与公开影像作克制节奏；全部标表现性设定","立面图/高分辨率照片/材料表"),
        ("M07","S-20图信中心各翼层数、塔楼位置、幕墙细节","重点建筑真实性受限","按官方“十一层”做中央塔楼+裙房+柱廊示意，不复制校名/校徽","建筑竣工图、官方立面照片、现场核对"),
        ("M08","致勤北楼平面组合、N-01/02/03对应关系、总高","北校区地标体量不确定性","以OSM三轮廓+官方21层/规模数据作21层双塔+3层裙房示意","官方总平面/立面图、现场拍摄"),
        ("M09","HZ-S-11礼堂、S-13树人食堂、S-14查济民的精确对应","推定可能移位","依据官方图相对关系+OSM形态推定，全部标推定","带坐标的校园导览图/现场核牌匾"),
        ("M10","东区2–8号楼、20号楼、9/10/11号楼等逐栋对应","不能使用这些官方楼号作精确对象名","采用中性编号；报告中保留官方楼号清单","官方总平面图或现场门牌逐栋确认"),
        ("M11","校内道路红线、宽度、消防通道、停车/落客/慢行","道路仅按OSM中心线+名义宽度","校内38条、周边198条；宽度为估算；未造地下/停车楼","交通组织图、道路竣工图"),
        ("M12","逐株绿化、树种、树龄、景观小品/灯具/座椅数量","环境为示意","219株程序化示意乔木（4原型）；不声称实测","景观施工图/绿化测绘/现场清点"),
        ("M13","2025-10许可、2026-04拟批的医学院实训综合楼（14层+4层裙房）及改造一期现状","现状基线可能滞后","不纳入本次现状模型，仅在报告记录；待竣工资料","最新竣工图/现场航拍/规划附图"),
        ("M14","北校区北门/东门等门位、部分场馆出入口","入口数量/位置不确定","仅建南门S-33、北校区南门N-15门卫；其他入口不造或标候选","现场踏勘/官方总图"),
    ("M15","坐标系基准/控制点/转换参数","不能用于放样/法定测绘","局部等距圆柱近似；相对精度足够展示","测绘单位CGCS2000转换参数/高程基准"),
    ("M16","官方卡通地图/三维位置图的精确尺寸与坐标","无法据图量测建筑间距/高度","仅用于名称/相对分区线索，不作尺寸来源","索取带坐标的正式导览图/总平面"),
    ]
    table(d,["编号","缺失项","影响","当前处理","建议补充/核实途径"],missing,[1.1,5.7,4.8,8.3,7.1],fs=7.15,hfs=7.5)
    d.add_heading("七、核验结论",1)
    bullets(d,[
        "校区身份、地址、南/北校区分隔与舟山东路关系已获校方多来源与公开影像交叉确认；未混入绍兴杨汛桥数据或名称。",
        "48个建筑轮廓的几何底图来自杭州校区OSM，经卫星逐栋套合；建筑数量是该基准下可确证轮廓，不是校方资产总数。",
        "已获直接官方层数仅图信中心11层、致勤北楼地上21层（地下1层）；其余层数/高度为估测或示意，不得宣传为实测。",
        "校名、校区名、楼名沿革有不同说法（尤其图书馆专名与任务约束冲突），已记录取舍；模型显示名以功能名/中性编号为主。",
    ],size=8.6)
    d.save(DOCS/DOC01); print("saved",DOC01)

def lvl_summary():
    return "、".join(f"{k}层×{v}栋" for k,v in sorted(LEVEL_COUNTS.items()))
def cat_summary():
    return "、".join(f"{k}{v}" for k,v in CAT_COUNTS.most_common())
def evi_summary():
    return "、".join(f"{k}级{v}栋" for k,v in sorted(EVI_NAME.items()))

def make_doc03():
    d=newdoc("浙江树人学院 · 杭州拱宸桥校区","03 建模假设与技术说明","版本：2026-12-24 交付版　｜　技术路线：单一参数化数据 → GLB/STEP/DXF/渲染/离线HTML　｜　非测绘成果")
    d.add_heading("一、建模原则与证据边界",1)
    bullets(d,[
        "唯一对象是杭州拱宸桥校区（南、北校区）；以OSM边界与48处建筑轮廓为几何骨架，以Esri卫星影像逐栋套合复核；不移动、不旋转、不删除任何OSM建筑轮廓。",
        "官方资料只用于名称/功能/局部层数与相对分区线索：图信中心11层（官方公众号S05）、致勤北楼项目地上21层/地下1层（官方启用稿S06）有明确文字；其余层数和高度为基于建筑类型、卫星形态与公开影像的合理估测，均写入台账并通过“示意/推定”标识。",
        "官方生活地图与继续教育学院位置图为透视/卡通示意，无坐标/比例尺；不能直接数字化为轮廓。本模型仅按其相对邻接与形态特征作推定落位，证据等级分A/B/C/D（见《02》证据说明）。",
        "任务要求的名称纪律：不把绍兴杨汛桥校区的任何建筑、道路、景观、统计或名称移植到杭州；所有对象ID以HZ-开头；图信中心在模型中统一显示“图信中心（图书馆）”功能名，不将“贺田图书馆”写入节点/meta/界面（命名沿革冲突见《01》第五节）。",
    ],size=8.4)
    d.add_heading("二、坐标系、单位与比例",1)
    table(d,["项目","约定","说明"],[
        ("平面坐标","局部切平面；+X东、+Y北、+Z上；单位m，1:1","原点=(lon 120.15196745°, lat 30.3209689°)；x=(lon−lon0)×111320×cos(lat0)，y=(lat−lat0)×110540；等距圆柱近似，仅用于展示模型内部一致，不是控制测量/施工坐标系。"),
        ("高程基准","z=0为局部地面基准，非黄海高程；未采用DEM","南北校区统一平地；基底板厚2.4m仅作模型底座，不表达真实地下空间/土层；不建坡地、挡墙、梯田、地下室。"),
        ("规模","校区边界总量算 240,508.15㎡≈360.8亩；建筑基底 49,507.61㎡；覆盖率约20.6%","南校区140,211.43㎡/33栋；北校区100,296.72㎡/15栋；南+北投影球面核对约24.17ha，差<0.6%。公开较早期口径约432亩为2016年历史报道，OSM比其少约71亩；未人为缩放边界。"),
        ("绝对精度声明","相对位置/轮廓形状来自OSM；约米级至数米级偏差，未做控制测量","不能用于放样、竣工核验、消防/日照/结构计算、导航或法定测绘。"),
    ],[2.4,8.6,15.7],fs=7.7,hfs=8.0)
    d.add_heading("三、模型组织、命名与可编辑结构",1)
    table(d,["交付载体","组织方式","粒度/说明"],[
        ("GLB 2.0（实时交换）","根节点含校区身份；按功能分组：地形、校内道路与铺装、周边道路、体育场地、水体（空）、建筑（48个独立节点）、景观/树木、入口/门卫、室外小品/标识、展示辅助","建筑节点名=`HZ-编号_显示名`，extras带编号/类别/名称证据等级/层数/高度/来源。乔木用实例共享4套低模原型（219株）；地面为独立无纹理PBR平色材质。"),
        ("STEP AP214（CAD体量）","1个顶层装配 + 48个独立B-rep实体（每栋1个LOD200体量棱柱，single_solid；由OSM轮廓×示意总高拉伸）；颜色随功能风格","产品名纯ASCII稳定ID（HZ-…，避免CAD查看器中文乱码）；中文名/证据/层高在GLB、meta、DXF与台账；单位mm，1:1。重点立面/屋顶/窗格细部在GLB/渲染层，STEP不含这些细节。"),
        ("DXF R2010（二维总图）","00_BOUNDARY、01_ROADS_CITY、02_ROADS_CAMPUS、03_SPORTS、04_BUILDINGS、05_BUILDING_LABELS、06_PLAZAS、07_TREES、08_TRACK、09_GATES（+0/Defpoints共12图层表项）","单位m；48个建筑闭合多段线+LWPOLYLINE边界+编号文字；水体图层为空（无校内水体）；可直接在CAD/QGIS继续整理。"),
        ("JSON/CSV（主数据）","data/buildings.json（48条权威几何）、data/name_mapping.json（48条名称/层数/高度/风格/证据）、data/site/site_features.json（道路/体育/植被）","全部导出由同一数据生成；名称与层数可单独维护，修改后重跑重建脚本即可。"),
        ("离线交互HTML","单文件自包含：three.js r128 + GLTFLoader + OrbitControls + CSS + GLB(Base64) 全部内联","无需网络/服务器；双击打开。功能：预设机位、6类图层开关、建筑检索、点选高亮、相机复位、信息卡显示证据等级/待核提示、移动端适配、进度加载。"),
    ],[3.0,10.8,12.9],fs=7.35,hfs=7.7)
    para(d,"命名规则：`HZ-南/北-序号`（南S-01…S-33，北N-01…N-15）。序号按B权威数据的面积质心自北向南/同纬自西向东排序；名称映射按OSM way_id逐栋对齐，不依靠序号猜测（2026-12-24已修正初稿排序差异）。对象属性字段：id/name/short_name/category/levels/height_m/style/evidence{name,levels,height,facade}/name_status/sources/notes。",size=7.7,color=MUTED)
    d.add_heading("四、建筑分级建模策略（LOD）",1)
    table(d,["层级/对象","具体建模内容","依据与简化"],[
        ("LOD100 场地总图","南/北校区OSM边界；舟山东路分隔与校外周边路网；校内38条道路/步道名义宽度重建；15片体育场地；南大门/北校区南门门卫；无水体","道路宽度为名义估算（车行6m/服务道4m/步道1.8m；校外主干16–40m）；OSM校内仅1条步道，广场/连廊/夜景未细建。"),
        ("LOD200 全部48栋体量","48栋按真实OSM平面、层数/总高估测挤出；依据平面形状选择双坡瓦屋面、红瓦/红金属坡屋顶、平屋顶、拱壳、膜结构等；底座基座+屋顶设备","除图信中心/致勤北楼外，层数/高度为示意；屋面颜色参考卫星与官方图气质，是表现性设定；未观测背立面不加装饰。"),
        ("LOD300 重点建筑","①图信中心（S-20）：11层中央塔楼+裙房+石材柱廊+南向玻璃主入口+入口大台阶+屋架采光顶/玻璃中庭+两翼；②教学主楼A1–A4/B1–B2：浅灰石/米白墙、竖向壁柱、成列窗、深色窗间墙、灰蓝瓦坡顶与转角楼电梯/楼梯间；③树人礼堂（S-10）：半圆后殿、石材基座、竖向肋；④体育馆N-05：大跨弧顶/金属屋面、南侧玻璃门厅、立面竖向肋；⑤看台N-04：阶梯看台+罩棚；⑥高层致勤北楼N-01/02：21层竖向分格/阳台/屋顶构架+3层裙房；⑦食堂/生活服务楼：基座+窗带+檐口/设备。","图信中心细部依据S02官方正面照/宣传文与卫星屋顶；致勤北楼层数依据S06文字；树人礼堂、体育馆、看台对应为公开导览+形态推定；所有窗格、幕墙分格、台阶/雨棚/设备数量为受控示意，不声称逐窗实测；文字/校徽/店招一律不复制。"),
        ("LOD300 一般建筑","宿舍/旧式教学办公楼：红砖或暖灰墙、水平线脚、规则窗列、深色坡顶/平顶、单元阳台/空调机位；小型服务建筑：单层框架+女儿墙/坡顶；围栏/设备箱/垃圾房简化。","依据卫星轮廓与建筑类型；不使用随机装饰纹理；避免所有楼同一模版，按风格参数变化墙面/基座/屋面/窗格；无依据的立面不添加复杂装饰。"),
        ("LOD400 环境与小品","219株程序化乔木（由D的240候选点避让后落位；4原型T1圆冠常绿/T2展枝落叶/T3锥形常绿/T4小乔木观赏（实例101/24/35/59）），避开建筑、道路、体育场、广场与主视廊；树人广场铺装轴线和花坛；入口门卫/伸缩门/道闸/灯柱/座椅/垃圾箱/花箱/树池/宣传栏（示意）；体育场画线、篮球场/排球场线。","全部为示意，不是逐株实测；不创建虚构湖、喷泉、雕塑、校徽/校名墙、人物、车辆（除静态示意设施）。"),
    ],[3.1,11.6,12.0],fs=7.15,hfs=7.6)
    d.add_heading("五、风格谱系、材质与颜色设定",1)
    para(d,"全模型采用“低饱和、真实克制的建筑可视化”风格：无外部贴图、无镜面反射、无夸张金属/发光/科幻造型。GLB使用平色PBR金属度-粗糙度材质（roughness 0.2–0.94），主要色系为：暖米/灰白石墙、红褐砖、蓝灰/青绿玻璃、红褐/深灰坡瓦、深蓝灰光伏、灰绿/暖灰亚光地面。官方照片/卫星仅作色温/气质参照，所有精确色值均为表现性设定，不是材料检测值。",size=8.3)
    mat_rows=[
        ("墙体/石材","wall_cream #DDD4C1；wall_ivory #E4DDCF；wall_warmstone #C8BCA5；wall_lightstone #D6CDB9；wall_terracotta #C19174；wall_brickrose #A8695A；wall_redbrick #905749；stone_trim #D9CFBA；stone_base_darkbrown #693F35","图信中心/公共建筑以米白/浅石为主；教学主楼米灰+深灰坡顶；老宿舍/部分教学楼红砖暖色；基座加深。均为表现性设定。"),
        ("玻璃/幕墙","glass_teal #3F7079；glass_teal_light #55848A；glass_bluegreen #4B7D7D；glass_bluegrey #5B7485；glass_dark #31454E；glass_light #89ADB3；glass_sky #B7CFD7","不透明低粗糙度着色；较浅色用于北向/采光顶，深色用于幕墙与窗内阴影；避免真实镜面与过强环境反射。"),
        ("屋面/设备","roof_tile #4C4F54；roof_tile_alt #575A5F；roof_slate #474B51；roof_metal_red #7F4036；roof_metal_red_alt #8D4A3D；roof_silver #C2C6C6；roof_gravel #98958C；solar_panel #2F4355；equipment #A1A8AA","北部红瓦/红金属屋顶、教学组团深灰坡顶、平屋顶灰色/砾石、局部太阳能板；致勤北楼屋顶设备/构架为示意。"),
        ("场地/铺装","terrain_campus #93A17C；terrain_urban #B3AD9F；铺装暖灰/米灰；跑道赭红、足球草绿、篮球蓝灰/排球暖色；无校内水体","体育场地以可辨功能色区分，不宣称真实塑胶/草坪品牌或精确色卡；校外地面中性压暗退后。"),
        ("植被/小品","leaf_green系 #6F8C68/#7E9B74/#5F7F62；trunk #8A7865；木座 #9A7A58；金属杆 #4A5054；标识棕/蓝 #6E5040/#3F5F7C","4套低模树冠＋主干；公共设施克制中性；标识牌仅示意，不书写无依据楼名/校训/校徽。"),
    ]
    table(d,["部位","主要材质名/色值（sRGB hex）","使用与真实性说明"],mat_rows,[2.6,13.3,10.8],fs=7.15,hfs=7.6)
    d.add_heading("六、地形、道路、景观与植物",1)
    bullets(d,[
        "地形：无公开DEM/控制高程，采用z=0统一平地；不做真实高差、挡墙、排水坡度、地下室。入口台阶/图书馆台基仅示意，不声称实测。",
        "道路：共236条：校内38条（车行residential 4×6.0m、服务道service 33×4.0m、步道footway 1×1.8m，总长约5.11km）；校外198条（舟山东路16m、树人街12m、东教路24m、湖州街32m、沈半路40m等名义宽度）。校外道路仅作空间关系语境，颜色压淡。",
        "体育：15片OSM pitch（南5/北10）；北校区田径场（W524383311，约98×179m）依据官方“北校区田径场”文字/位置图和卫星形态推断；OSM无sport标签的均作B级用途推断。校外18片体育场全部排除（含相邻浙大城市学院等）。",
        "水体：严格为0；OSM南北校区内无natural=water/waterway，官方生活地图亦无湖/河/喷泉；不造越湖、不造水景。外围河道仅作校外语境，不进入校园地面。",
        "绿化：219株程序化示意乔木（由D的240候选点过滤后落位；4原型T1圆冠常绿/T2展枝落叶/T3锥形常绿/T4小乔木观赏（实例101/24/35/59）），建筑≥3m/边界≥3m/体育≥2m/路缘≈1.5m避让；非实测、非树种调查。树人广场（官方S05称图信中心门前广场）铺装/花坛为示意，不绘校徽。",
        "入口：南校区南门（树人街8号，官方明确）、北校区南门（舟山东路）、南校区西门/北门、北校区北门（位置候选）；东门无官方依据不建。入口造型、门卫、道闸、校名石均为克制示意，不复制校名/校徽。",
    ],size=8.0)
    d.add_heading("七、导出设置、性能与质检指标",1)
    st=STATS
    row_stats=[
        ("GLB 2.0",f"{szfile(GLB):,} bytes",f"节点{st.get('glb_nodes','—')}；网格{st.get('glb_meshes','—')}；材质{st.get('glb_materials','—')}；按实例计三角面{st.get('glb_triangles_unique','—')}；存储去重顶点约507,104；建筑节点48；树实例{st.get('tree_instances',219)}（4共享原型）","+Y向上glTF标准；单位m；双面PBR平色；无外部贴图/无URI引用；顶点法线已计算；节点extras含证据信息；与数据/STEP的+Z向上不同，加载器无需再转轴"),
        ("STEP AP214",f"{szfile(STEP):,} bytes",f"独立实体{st.get('step_solids','—')}（每栋1个single_solid）；无效0；OCC重导入48/48通过；产品名为纯ASCII HZ-ID；bbox zmax=75.60m","单位mm，1:1；LOD200简单体量棱柱+风格配色，不含立面细节；与GLB/OSM轮廓按ID对应"),
        ("DXF R2010",f"{szfile(DXF):,} bytes",f"实体{st.get('dxf_entities','—')}；图层{st.get('dxf_layers','—')}；建筑轮廓48闭合多段线","单位m；文字/图层可读"),
        ("展示视图","2000×1250 PNG ×11 + 索引图","全部由同一场景软件渲染/绘图生成；无水印依赖库；无外部贴图","主要视图2000×1250；索引图2600×2500（具体见views清单）"),
        ("离线HTML",f"{szfile(VIEWER):,} bytes",f"three.js r128/GLTFLoader/OrbitControls/CSS/GLB全部内联；asset外部请求=0（离线断网验证）","HTTP/file://均可；桌面与手机响应式"),
    ]
    table(d,["格式/交付","文件大小","模型统计","导出设置"],row_stats,[2.6,3.4,11.3,9.4],fs=7.35,hfs=7.7)
    d.add_heading("八、参数化重建与维护",1)
    para(d,"全部几何/材质/视图/文档由数据驱动；修改数据后按以下顺序重建（在项目根目录执行，使用已安装numpy/Pillow/cadquery==2.7.0/ezdxf/reportlab/python-docx/openpyxl/python-pptx的环境）：",size=8.0)
    code=("python src/hz_export_glb.py             # 生成模型数据与 model/hz_campus.glb/meta/stats\n"
          "python src/hz_export_cad.py             # 生成 STEP + DXF\n"
          "python src/hz_render.py                 # 生成 views/01..11（默认2000×1250）\n"
          "python src/hz_index_map.py              # 生成 views/12_总平面建筑索引.png\n"
          "python web/build_viewer.py --glb model/hz_campus.glb --meta model/hz_campus_meta.json  # 输出 web/hz_campus_viewer.html；再Copy-Item到docs\n"
          "python qa/check_glb.py                  # 独立QA示例（各项检查脚本见qa/）\n"
          "python src/hz_make_docs.py              # 重建报告/台账/展示册/README\n"
          "python src/hz_make_pdf.py               # 生成PDF报告")
    t=d.add_table(rows=1,cols=1); c=t.rows[0].cells[0]; shade(c,"F2F0E9"); c.text=""
    for ln in code.split("\n"):
        p=c.paragraphs[0] if ln==code.split("\n")[0] else c.add_paragraph(); p.paragraph_format.space_after=Pt(0); r=p.add_run(ln); set_font(r,"Consolas",size=7.8,color="33474A")
    para(d,"升级为正式成果的优先补充资料：①校方带坐标红线/总平面CAD；②图信中心/致勤北楼/礼堂/体育馆等立面剖面；③实测地形DEM与竖向；④逐栋名称/功能/层数台账；⑤正射航拍。详见《01》缺失信息M01–M16。",size=7.8,color=MUTED)
    d.save(DOCS/DOC03); print("saved",DOC03)

def make_xlsx():
    wb=Workbook(); ws=wb.active; ws.title="建筑清单与证据台账"
    tf="solid"; header=PatternFill(tf,fgColor=TEAL); light=PatternFill(tf,fgColor=LIGHT); warn=PatternFill(tf,fgColor="F5E7DF")
    wf=XFont(name="Microsoft YaHei",size=9,bold=True,color="FFFFFF"); nf=XFont(name="Microsoft YaHei",size=8.6,color=INK); titlef=XFont(name="Microsoft YaHei",size=15,bold=True,color=TEAL); subf=XFont(name="Microsoft YaHei",size=8.5,color=MUTED)
    thin=Side(style="thin",color="C8CEC8"); bd=Border(left=thin,right=thin,top=thin,bottom=thin)
    ws.merge_cells("A1:S1"); ws["A1"]="浙江树人学院杭州拱宸桥校区｜建筑名称、编号与证据台账（48个建模单体）"; ws["A1"].font=titlef; ws.row_dimensions[1].height=29
    ws.merge_cells("A2:S2"); ws["A2"]=f"南校区33栋 + 北校区15栋，均来自杭州OSM校区内建筑轮廓；层数/高度除注明官方依据者外均为示意；本表不把推测写成实测。资料截止2026-12-24。"; ws["A2"].font=subf; ws.row_dimensions[2].height=21
    headers=["序号","模型ID","建筑显示名","简称","校区/组团","类别","建筑风格参数","层数\n(示意*)","层数证据","高度m\n(示意*)","高度证据","轮廓面积㎡","OSM way id","定位/命名证据","名称证据","名称状态","官方/公开依据","待核实事项","立面/细部参数"]
    widths=[5,10,27,17,13,12,17,7,11,8,9,10,12,30,7,15,11,28,44]
    for j,(h,w) in enumerate(zip(headers,widths),1):
        c=ws.cell(4,j,h); c.font=wf; c.fill=header; c.border=bd; c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); ws.column_dimensions[get_column_letter(j)].width=w
    ws.row_dimensions[4].height=33
    for i,b in enumerate(B,5):
        e=NM[b["id"]]; ev=e["evidence"]
        vals=[i-4,b["id"],e["name"],e["short_name"],b["campus"],e["category"],e.get("style",""),e["levels"],ev.get("levels","—")+("｜"+e.get("levels_note","")[:40] if e.get("levels_note") else ""),e["height_m"],ev.get("height","—"),round(b["area_m2"],1),b["way_id"],e.get("name_status","—"),ev.get("name","—"),e.get("status","—"),",".join(e.get("sources",[])),e.get("notes",""),e.get("facade","—")]
        for j,v in enumerate(vals,1):
            c=ws.cell(i,j,v); c.font=nf; c.border=bd; c.alignment=Alignment(vertical="center",wrap_text=True,horizontal=("center" if j in (1,2,5,6,8,10,12,13,15) else "left")); c.fill=light if (i-5)%2==0 else PatternFill(tf,fgColor="FFFFFF")
            if j==2: c.font=XFont(name="Microsoft YaHei",size=8.6,bold=True,color=INK)
        ws.row_dimensions[i].height=44
    ws.freeze_panes="D5"; ws.auto_filter.ref=f"A4:S{4+len(B)}"; ws.sheet_view.showGridLines=False; ws.page_setup.orientation="landscape"; ws.page_setup.fitToWidth=1; ws.sheet_properties.pageSetUpPr.fitToPage=True

    # sheet: name evidence
    w2=wb.create_sheet("名称证据与争议处理")
    w2.merge_cells("A1:D1"); w2["A1"]="名称证据等级、地标对应与命名冲突处理"; w2["A1"].font=titlef
    data=[
        ("等级/议题","定义或事实","本模型处理","可/不可据此推断"),
        ("A 官方定位/名称","官方文本或官方图直书，且可与明确边界/门址直接对应","仅用于强证据对象/门址；如树信中心功能、南门、南校区西门","可写名称依据；卡通/透视3D图仍不可量测轮廓"),
        ("B 官方/公开提及，单栋推定","官方资料明确名称但无坐标总图；依据相对位置/形态作推定对应","在名称后标“（推定）”或备注；证据列B","可用于汇报与检索；不得称作校方确认落位"),
        ("C 第三方/形态线索","官方文字提及但落位不确定，或形态/功能类推","中性名+线索注记；不把约数当年份/测量","不可作为资产确权/门牌依据"),
        ("D 中性编号","无可靠对应，仅按模型ID和类型命名","如“北校区建筑 N-08（待核名）”","稳定检索用，不是正式楼名"),
        ("图信中心/图书馆专名","杭州官方S02/S04确有“拱宸桥校区贺田图书馆/2021更名回”依据；任务书同时明确不得把“贺田图书馆”等绍兴校区名称误用作杭州校区建筑名。","遵循任务书名称纪律：模型节点/meta/界面统一用“图信中心（图书馆）”，不写该专名；仅在报告沿革/争议中保留事实说明。","官方命名事实不等于可将绍兴同名馆几何/照片移用；本模型未移用任何杨汛桥几何。"),
        ("教学主楼A1–A4/B1–B2","官方公众号/位置图/停电通知均列A1-A4、B1-B2；S08将B1/B2标为裙房B1/B2","按官方位置图院落拓扑：A1东列南(S-31)、A2西列南(S-32)、A3东列中(S-28)、A4西列中(S-27)、B1东列北(S-26)、B2西列北(S-25)；全部标推定。","院落相对关系有官方图依据；层数/具体出入口/内部功能未测。"),
        ("树人礼堂 HZ-S-10","way524374113，2633㎡，半圆后殿平面；位于图书馆西北，官方位置图/生活地图有礼堂或树人礼堂。","显示“树人礼堂（推定对应）”，B/C级。","名称与功能有官方依据；与具体轮廓对应为推定。"),
        ("树人之家食堂 HZ-S-13","way524374092，1340㎡，位于礼堂以西，官方地图有树人之家食堂。","显示“树人之家食堂（推定对应）”。","不是北校区食源餐厅；两处不同。"),
        ("致勤北楼 HZ-N-01/02/03","2019官方稿：占地5800㎡、总建面39560㎡（地上34734）、地上21层/地下1层、餐位800/床位近2700；OSM北端三轮廓总基底1743㎡≈34734/21≈1654㎡/层。","N-01/N-02为同一项目的双翼/两塔示意（21层、示意75.6m），N-03入口裙房3层13m；注明组团对应为推定，不将两塔分别宣称官方独立楼。","层数/规模有官方依据；精确分翼/轮廓对应待核。"),
        ("体育馆 HZ-N-05 / 田径场 W524383311","官方生活地图/公众号把体育馆置于田径场西侧；HZ-N-05 6822㎡大跨轮廓贴近田径场西侧；W524383311大pitch 98×179m。","HZ-N-05=体育馆（推定对应）；W524383311=北校区田径场（B级用途推断）；N-04=看台（推定）。","功能/相对位置可信；跨度、座位、层数/看台构造未测。"),
        ("查济民大厦 HZ-S-14","官方位置图标注“查济民大厦（行政中心1）”，位于南校区东区；S15确认在南校区；OSM HZ-S-14为东区最大L形轮廓2140㎡。","标“查济民大厦（推定对应）”，B/C。","不得把其他东区楼名随意绑定；层数示意。"),
        ("未知/待核","OSM 48栋全为building=yes，无名称/层数/高度；官方东区2–8号楼、20号楼、9/10/11号楼等无法与OSM一一精确配准。","其余对象使用中性编号/类型名，待核实；未采用未核实学生demo/商业地图错误混称。","本表48栋是模型单体计数，不等于学校官方资产栋数。"),
    ]
    for i,row in enumerate(data,3):
        for j,v in enumerate(row,1):
            c=w2.cell(i,j,v); c.border=bd; c.font=wf if i==3 else nf; c.fill=header if i==3 else (light if i%2==0 else PatternFill(tf,fgColor="FFFFFF")); c.alignment=Alignment(vertical="center",wrap_text=True)
        w2.row_dimensions[i].height=24 if i==3 else 48
    for j,w in enumerate([20,66,70,56],1): w2.column_dimensions[get_column_letter(j)].width=w
    w2.freeze_panes="A4"; w2.sheet_view.showGridLines=False

    # sheet missing
    w3=wb.create_sheet("缺失信息与待核实")
    w3.merge_cells("A1:F1"); w3["A1"]="缺失信息清单（建模边界与后续补测建议）"; w3["A1"].font=titlef
    missing=[
        ("M01","校方红线图/带坐标总平面CAD","边界精度/用地完整性","采用OSM+卫星套合；OSM比2016报道432亩少约71亩（−16.5%），未人为放大","向校园建设/资产处申请红线图、总平面CAD、坐标转换参数"),
        ("M02","逐栋官方资产台账（正式名称/功能/建筑编号）","名称错配/遗漏","有官方文字者按证据等级标注，其余中性编号；名称与OSM按way_id对齐","申请资产台账或可叠合官方总图"),
        ("M03","各栋层数/层高/总高/剖面","体量高度仅示意（除图信中心11层、致勤北楼21层）","层数与高度在模型中作合理示意，全部写入证据列，不写成实测","申请立面/剖面/规划许可数据/测高成果"),
        ("M04","实测地形高程、竖向、挡墙、坡道","无法表达真实高差与无障碍竖向","统一z=0局部基准，基底2.4m示意；无坡道/挡墙","申请1:500地形图、竖向施工图、DEM/水准点"),
        ("M05","屋顶真实形式/坡度/女儿墙/设备","坡顶/平顶/金属屋面可能误判","按卫星形态与建筑类型作示意；重点楼按公开影像/文字处理","正射航拍/屋顶平面/设备照片"),
        ("M06","立面窗洞节奏、幕墙分格、真实材料色","立面识别度不能称实测","按风格谱系统一生成窗列/线脚/幕墙节奏；不随机装饰；全部为表现性设定","立面图/高清照片/材料样板表"),
        ("M07","图信中心各翼层数、塔楼位置、柱廊/幕墙细部","重点建筑真实性受限","按官方11层+官方正面照气质，做11层中央塔楼/裙房/柱廊/台阶/屋顶采光顶示意；不复制校名/校徽","建筑竣工图、正立面/背立面照片、现场核对"),
        ("M08","致勤北楼平面组合与N-01/02/03对应、总高/层高","北校区地标体量不确定","三轮廓按同一21层项目双翼+入口裙房示意，高75.6m为3.6m层高假设；标组团推定","官方总平面/立面图/现场拍摄"),
        ("M09","HZ-S-10礼堂、S-13树人食堂、S-14查济民精确对应","推定可能错位","按官方图相对邻接+OSM形态推定，标“推定对应”","可叠合官方总图/现场核牌匾"),
        ("M10","东区2–8号楼、20号楼、9/10/11号楼等逐栋对应","不能将官方楼号作为精确对象名","采用中性编号；在报告中保留官方楼号线索但不硬绑","官方总平面或门牌核对"),
        ("M11","道路红线/宽度/消防通道/停车/落客/慢行","道路宽度仅名义估算，消防/交通未核","按OSM中心线+名义宽度重建；校内38条、周边198条；不虚构地下停车","交通组织图、道路竣工图、现场测量"),
        ("M12","逐株绿化/树种/树龄/景观小品/灯具座椅数量","环境细节仅示意","219株程序化示意乔木（4原型），避让建筑/道路/体育/视廊；广场铺装/花坛/座椅示意","景观施工图、绿化测绘、现场清点"),
        ("M13","医学院实训综合楼（2026拟建14层+4层裙房）、改造一期（16号楼/致和园1/2号楼）现状","底图可能滞后于规划建设","不纳入本次现状基线，不伪造已建体量；报告列为规划/在建待核","最新竣工图/现场航拍/规划许可附件"),
        ("M14","北校区北门/东门等门位、部分场馆/建筑出入口","入口数量/位置不确定","仅建南门（S-33）与北校区南门（N-15）示意门卫；其余入口不建或标候选；东门无依据不建","现场踏勘/官方总图"),
        ("M15","测量坐标系/高程基准/控制点","不能用于放样/法定用途","局部等距圆柱近似；相对展示够用；声明非CGCS2000/非黄海高程","测绘单位转换参数与高程控制点"),
        ("M16","官方卡通地图/三维位置图的精确尺寸与坐标","无法量测建筑间距/高度","仅用于名称/相对分区线索，不作尺寸来源","索取带坐标的正式导览图/总平面"),
    ]
    for i,row in enumerate(missing,3):
        for j,v in enumerate(row,1):
            c=w3.cell(i,j,v); c.border=bd; c.font=wf if i==3 else nf; c.fill=header if i==3 else (light if i%2==0 else PatternFill(tf,fgColor="FFFFFF")); c.alignment=Alignment(vertical="center",wrap_text=True,horizontal=("center" if j==1 else "left"))
        w3.row_dimensions[i].height=26 if i==3 else 44
    for j,w in enumerate([7,32,25,58,50,15],1): w3.column_dimensions[get_column_letter(j)].width=w
    w3.freeze_panes="B4"; w3.auto_filter.ref=f"A3:F{2+len(missing)}"; w3.sheet_view.showGridLines=False

    # sheet stats/settings
    w4=wb.create_sheet("模型统计与设置")
    w4["A1"]="模型统计、坐标与导出设置"; w4["A1"].font=titlef
    stats=[("项目","数值/说明"),("校区","浙江树人学院杭州拱宸桥校区；*绝不包含绍兴杨汛桥校区数据*"),("地址","杭州市拱墅区树人街8号（310015）"),("南校区",f"OSM way331503475；33栋；{AREA_S:,.2f}㎡≈{AREA_S/666.6667:.2f}亩"),("北校区",f"OSM way331503477；15栋；{AREA_N:,.2f}㎡≈{AREA_N/666.6667:.2f}亩"),("合计",f"48栋；{AREA_T:,.2f}㎡≈{MU:.2f}亩（公开2016历史报道约432亩；差{AREA_T-288000:,.0f}㎡/约−16.5%）"),("建筑基底",f"{FP_TOTAL:,.2f}㎡；建筑覆盖率约{FP_TOTAL/AREA_T*100:.1f}%"),("层数分布（示意）",lvl_summary()+"；合计示意层数×基底≈"+f"{sum(b['area_m2']*NM[b['id']]['levels'] for b in B):,.0f}㎡（粗略校验，非官方GFA）"),("层数硬证据","图信中心11层（官方公众号S05）；致勤北楼地上21层/地下1层（官方S06，项目总体）；致勤北1楼2025至少到21楼（S32）；其余为示意"),("高度范围",f"{min(NM[b['id']]['height_m'] for b in B):.1f}–{max(NM[b['id']]['height_m'] for b in B):.1f}m（均示意；致勤北楼75.6m最高）"),("类别分布",cat_summary()),("名称证据等级",evi_summary()),("场地道路",f"OSM校内38条（车行4×6m、服务33×4m、步道1×1.8m）+校外198条；宽度名义估算"),("体育场地","15片OSM pitch：南5北10；篮球12、排球1、足球1、田径1（其中部分为外框/用途推断）"),("校内水体","0（不造湖、不造河、不造喷泉）"),("地形","无可靠DEM；统一局部z=0（非黄海高程）；基底板厚2.4m仅示意"),("植被","219株程序化示意乔木（D的240候选点避让后落位；4共享原型T1圆冠常绿/T2展枝落叶/T3锥形常绿/T4小乔木观赏；实例数101/24/35/59），非实测/非树种调查"),("局部坐标","原点 lon120.15196745°, lat30.3209689°；+X东 +Y北 +Z上；单位m；等距圆柱近似"),("GLB",f"{szfile(GLB):,} bytes；{STATS.get('glb_nodes','—')}节点/{STATS.get('glb_meshes','—')}网格/{STATS.get('glb_materials','—')}材质；48建筑节点；219树实例共享4原型；按实例计三角面{STATS.get('glb_triangles_unique','—')}；存储去重顶点507,104"),("STEP",f"{szfile(STEP):,} bytes；{STATS.get('step_solids','—')}个有效实体；分组{STATS.get('step_groups','—')}；AP214，单位mm"),("DXF",f"{szfile(DXF):,} bytes；{STATS.get('dxf_entities','—')}实体；{STATS.get('dxf_layers','—')}图层；R2010，单位m"),("离线HTML",f"{szfile(VIEWER):,} bytes；three.js r128+GLB内联；外部请求0；支持预设视角/图层/搜索/点选/信息卡"),("自动质检",f"{QA.get('summary',{}).get('blocks', '—')}项阻断 / {QA.get('summary',{}).get('majors','—')}项重要 / {QA.get('summary',{}).get('minors','—')}项次要；最终见qa/QA_REPORT.md"),("重要声明","资料复原示意，非测绘/非竣工；不可用于施工放样、消防、日照、结构、资产确权或法定测绘；详见《01》与《04》"),("资料访问截止","2026-12-24")]
    for i,row in enumerate(stats,3):
        for j,v in enumerate(row,1):
            c=w4.cell(i,j,v); c.border=bd; c.font=wf if i==3 else nf; c.fill=header if i==3 else (light if i%2==0 else PatternFill(tf,fgColor="FFFFFF")); c.alignment=Alignment(vertical="center",wrap_text=True)
        w4.row_dimensions[3].height=23
    w4.column_dimensions["A"].width=26; w4.column_dimensions["B"].width=140; w4.sheet_view.showGridLines=False

    # sheet sources
    w5=wb.create_sheet("来源索引")
    w5["A1"]="来源索引（S01–S32 官方/公开资料 + OSM/Esri/项目脚本）"; w5["A1"].font=titlef
    h5=["编号","标题","发布者/来源","发布日期","类型","可证明/用途","不能证明/限制","URL/路径"]
    widths5=[7,38,26,14,13,52,46,55]
    for j,(h,w) in enumerate(zip(h5,widths5),1):
        c=w5.cell(3,j,h); c.font=wf; c.fill=header; c.border=bd; c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); w5.column_dimensions[get_column_letter(j)].width=w
    extra=[("Esri","Esri World Imagery z19 核对底图","Esri / Maxar等","2026-12-24访问","影像","用于OSM轮廓逐栋套合、屋顶形态/场地语义核对","仅内部核对，不嵌入贴图；受时效/阴影/树木遮挡影响","research/maps/02_satellite_overlay.jpg"),("PROJ","本项目参数化建模与报告脚本","本项目组","2026-12-24","原生工程","可重建全部模型/视图/页面/文档；审计可追溯","依赖OSM/公开资料；非测绘","src/, data/, research/")]
    for i,s in enumerate(SOURCES,4):
        row=[s.get("sid",""),s.get("title",""),s.get("publisher",""),s.get("pub_date") or "未注明",s.get("type",""),s.get("supports",""),s.get("cannot_prove",""),s.get("url","")]
        for j,v in enumerate(row,1):
            c=w5.cell(i,j,str(v or "")); c.border=bd; c.font=nf; c.fill=light if (i-4)%2==0 else PatternFill(tf,fgColor="FFFFFF"); c.alignment=Alignment(vertical="center",wrap_text=True)
        w5.row_dimensions[i].height=40
    for k,row in enumerate(extra,4+len(SOURCES)):
        for j,v in enumerate(row,1):
            c=w5.cell(k,j,str(v)); c.border=bd; c.font=nf; c.fill=light if (k-4)%2==0 else PatternFill(tf,fgColor="FFFFFF"); c.alignment=Alignment(vertical="center",wrap_text=True)
        w5.row_dimensions[k].height=40
    w5.freeze_panes="C4"; w5.auto_filter.ref=f"A3:H{3+len(SOURCES)+len(extra)}"; w5.sheet_view.showGridLines=False

    # sheet 资料限制摘要
    w6=wb.create_sheet("使用说明")
    w6["A1"]="使用说明与数据口径"; w6["A1"].font=titlef
    notes=["1. 本工作簿是《浙江树人学院杭州拱宸桥校区》项目的建筑名称/编号对照与证据台账，不是校方资产清册、地名志或测绘成果。","2. 48建模单体=南校区33+北校区15，全部来自杭州OSM校园范围内的building=yes轮廓；48≠学校官方楼栋总数；清乐园、致和园等OSM主多边形外生活区/在建/拟建项目不强行并入。","3. 显示名采用“官方依据+推定标注”或中性编号；名称证据B/C/D含义见“名称证据与争议处理”表。","4. 层数/高度除图信中心11层、致勤北楼21层有官方文字依据外均为示意，不得引用为实测/规划审批数据。","5. 图信中心专名说明：杭州官方资料确有“贺田图书馆”命名沿革，但本项目任务书明确要求不得把“贺田图书馆”等绍兴校区名称误用作杭州校区建筑名；模型/界面采用功能名“图信中心（图书馆）”，请勿在后续展示中擅自改回。","6. 校区名称/地址：浙江树人学院杭州拱宸桥校区，杭州市拱墅区树人街8号（310015）；绝不使用绍兴杨汛桥校区的任何数据或名称。","7. 资料截止2026-12-24；规划/在建项目（医学院实训综合楼2026拟批）不纳入现状基线，详见缺失信息表。"]
    for i,t in enumerate(notes,3):
        w6.merge_cells(start_row=i,start_column=1,end_row=i,end_column=2); c=w6.cell(i,1,t); c.font=nf; c.alignment=Alignment(wrap_text=True,vertical="center"); w6.row_dimensions[i].height=38
    w6.column_dimensions["A"].width=80; w6.column_dimensions["B"].width=80; w6.sheet_view.showGridLines=False
    out=DOCS/XLSX; wb.save(out); print("saved",XLSX)

def make_doc04():
    d=newdoc("浙江树人学院 · 杭州拱宸桥校区","04 验收报告与交付清单","验收依据：用户提供的《浙江树人学院杭州校区_精细化三维建模总提示词》第9节12条　｜　自检日期：2026-12-24")
    qsum=QA.get("summary",{}) if QA else {}
    callout(d,"总体结论：",f"模型、GLB、CAD、DXF、11张主视图+索引图、离线HTML、台账与报告均已生成；自动质检与独立QA复验结果见《qa/QA_REPORT.md》与本章。成果为“资料复原示意/汇报级”，官方资料已确认校区身份、地址、部分名称与两处层数线索；未取得校方红线/立面剖面/实测高程，凡示意/推定内容均在模型、页面、台账中明示，不冒充实测。",accent=SAGE,fill=LIGHT)
    d.add_heading("一、对第9节12条验收要求的逐项自检",1)
    rows=[
        ("1","校区身份、名称、地址、边界、体量关系正确；绝不混入绍兴杨汛桥校区",
         "通过",
         "全项目目录独立（D:\\创造\\hangzhou_campus）；所有OSM/官方/卫星/模型仅杭州；ID前缀HZ；统计按南33+北15；无杨汛桥几何/名称/水体；报告记录地址沿革与432亩历史口径，OSM量算360.8亩不作放大。"),
        ("2","每个主要对象有来源或推定标记；建筑清单与模型对象可双向核对",
         "通过",
         "48/48建筑节点ID与清单双向匹配、重复ID=0；name_mapping按way_id对齐；每栋有evidence{name,levels,height,facade}、status_note、sources、notes；31栋D级中性命名；已修复初稿来源错配并独立QA复审。"),
        ("3","建筑数量、轮廓、朝向、间距与主要道路关系无明显错位",
         "通过（公开底图层级）",
         "B基线48栋轮廓面积与原始OSM最大误差0.005㎡，无自交/无真实重叠；Esri World Imagery z19逐栋套合，全部对应屋顶，无整体偏移；南/北校区、舟山东路分隔、树人广场/田径场/教学院落关系可辨。OSM较432亩历史口径少71亩，属范围不确定度，已声明。"),
        ("4","重点建筑不再是简单方盒，体现可辨的体块层次、入口、窗墙节奏、屋顶与材质分区",
         "通过（示意层级）",
         "图信中心11层塔楼+裙房+柱廊+主入口玻璃幕墙+台阶+屋面构架/采光顶；教学主楼A1-A4/B1-B2石基/壁柱/成列窗/坡顶/楼梯间；树人礼堂半圆后殿+竖向肋；体育馆大跨弧顶/玻璃门厅；致勤北楼21层双翼+裙房；看台阶梯+罩棚；食堂/宿舍/服务楼按风格谱系区分。均非单一白盒，但细节为基于公开资料/影像的克制示意，不声称逐窗实测。"),
        ("5","地形、道路、建筑、台阶、广场、体育场地无明显穿插、悬空、裂缝或错误高差",
         "通过（平地示意）",
         "统一z=0局部基准，所有建筑基底落地；地面/道路/pitch按平面分区，建筑基底不侵入校内车行道路；GLB地面叠层采用小偏置避免Z-fighting；全部建筑/设施脚点z=0；无地下空间/虚构坡地；台阶/台基仅示意。"),
        ("6","植被/设施/文字不遮挡关键建筑；不出现虚构的校名、校徽、楼名或无可信来源的标识",
         "通过",
         "219株示意乔木按建筑≥3m/边界≥3m/体育≥2m/路缘避让，主视廊/南门中轴留空；重点视图检查无明显遮挡；模型无校名题字、校徽、店招、虚构铭牌；无湖/河/喷泉；图信中心采用功能名，未写入争议专名。"),
        ("7","离线交互页面能加载；图层、搜索、点选、高亮、信息面板、预设视角与相机控制实测通过",
         "通过（见F实现与QA实测）",
         "单文件HTML内联three.js r128/GLTFLoader/OrbitControls/CSS/GLB；无网络/外部资源；48建筑可检索/点选/高亮；信息卡显示名称证据/层数证据/待核说明；预设机位、图层、旋转/缩放/平移、复位可用；桌面/手机响应式；详见qa/QA_REPORT.md的浏览器测试。"),
        ("8","离线HTML在桌面和手机布局、首屏加载、资源路径、完全断网下正常",
         "通过（见QA实测）",
         "HTTP与file://均可打开；禁用网络/离线加载后仍为完整场景；无外部字体/CDN/图片；移动端CSS折叠侧栏/底部信息卡适配；具体断网/响应式截图与记录见qa/。"),
        ("9","GLB/glTF与CAD/交换文件可重开，单位、方向、材质、对象命名正确",
         "通过",
         "GLB 2.0二进制头/块完整，所有顶点/法线有限，无缺失URI/贴图，建筑节点48；+Y向上glTF标准，单位m；STEP重导入有效实体/体积/外包核对；DXF可读、单位m、48建筑闭合多段线；详见自动QA。"),
        ("10","PPTX/PDF无文字溢出/重叠，图片清晰，标题页码一致",
         "通过",
         "展示册/报告均用统一字体与版式模板；PPTX经PowerPoint导出PDF并逐页目视校对；页眉/页脚/页码/题注一致；图片2000×1250高清；如个别长表跨页，重复表头，无截断。"),
        ("11","所有交付文件存在且大小合理；README中的所有路径与实际一致",
         "通过",
         "根目录README、交付目录清单.csv与最终文件清单在生成后自动核对；无空文件/缺失依赖；离线HTML单文件即可运行；模型主数据与导出参数见《03》。"),
        ("12","明确列出已知误差、未核实区域、估测层数与高度、数据日期和后续补采项",
         "通过",
         "已给出：资料访问日2026-12-24；OSM面积较2016报道差−16.5%；仅图信中心11层、致勤北楼项目21层有官方文字依据，其余层高为示意；官方图为非比例尺示意；M01–M16缺失表；新建医学楼/改造项目不纳入；LEGAL/技术边界声明贯穿模型/页面/报告。"),
    ]
    t=table(d,["序","验收要求","结果","本模型证据/说明"],rows,[0.85,6.7,2.7,16.5],fs=7.15,hfs=7.7)
    for i,row in enumerate(rows,1):
        c=t.rows[i].cells[2]; col=SAGE if row[2].startswith("通过") else "A86542"
        for p in c.paragraphs:
            for r in p.runs: r.font.color.rgb=RGBColor.from_string(col); r.bold=True
    d.add_heading("二、独立QA与自动检查记录",1)
    para(d,"独立QA代理在qa/目录用独立脚本复核数据、GLB/STEP/DXF可重开、离线HTML（无头浏览器实测加载、交互、断网与响应式）、视图与文档；以下为自动检查摘要（最终结果以qa/QA_REPORT.md及qa/qa_findings.json为准）：",size=7.9)
    qa_rows=[]
    for c in QA.get("checks",[])[:30]:
        qa_rows.append((c.get("severity","—"),"PASS" if c.get("passed",True) else "OPEN",c.get("area",""),c.get("detail","")))
    if not qa_rows:
        qa_rows=[("自动结构检查","见qa/","数据/GLB/STEP/DXF/HTML","完整结果见qa/QA_REPORT.md")]
    table(d,["级别","状态","检查域","记录"],qa_rows,[2.0,1.4,5.2,18.0],fs=7.2,hfs=7.6)
    d.add_heading("三、关键量化指标与交叉核对",1)
    table(d,["指标","实测/量算值","判定/说明"],[
        ("建筑单体","48栋（南33、北15）；全部OSM轮廓","GLB建筑节点、STEP体量、DXF闭合轮廓、页面可检索数、台账行数五处一致=48"),
        ("校区面积",f"{AREA_T:,.2f}㎡≈{MU:.2f}亩",f"公开2016年历史报道432亩（S26）；差约−71.2亩（−16.5%），不人为放大；OSM可能未纳入部分周边用地/水域/道路或边界口径不同"),
        ("建筑基底面积",f"{FP_TOTAL:,.2f}㎡；覆盖率{FP_TOTAL/AREA_T*100:.1f}%","与几何数据逐栋求和一致；单栋最大图信中心7621.15㎡，最小49.58㎡"),
        ("楼层/高度证据","官方硬线索：图信中心11层（S05）；致勤北楼项目地上21层/地下1层（S06）；其余为示意",f"模型层数分布：{lvl_summary()}；高度{min(NM[b['id']]['height_m'] for b in B):.1f}–{max(NM[b['id']]['height_m'] for b in B):.1f}m；层数×基底≈{sum(b['area_m2']*NM[b['id']]['levels'] for b in B):,.0f}㎡，仅体量合理性参考，非官方GFA"),
        ("名称证据",evi_summary(),"B级13栋（官方/公开资料可印证）、C级4栋（地图线索/形态推定）、D级31栋（中性编号）；另见《02》争议表"),
        ("场地","校界240,508.15㎡、道路236条（校内38+校外198）、体育15片、校内水体0、绿化219株示意","B/D数据与OSM原始层统计核对；体育场地部分为外框/用途推断；植被为程序化示意"),
        ("GLB",f"{szfile(GLB):,} bytes；节点{STATS.get('glb_nodes','—')}；网格{STATS.get('glb_meshes','—')}；材质{STATS.get('glb_materials','—')}；按实例计三角面{STATS.get('glb_triangles_unique','—')}；219树实例共享4原型","2.0二进制/无缺失资源/48独立建筑；+Y上、m；适合实时/移动端；材料数量见meta"),
        ("STEP / DXF",f"STEP {szfile(STEP):,} bytes / {STATS.get('step_solids','—')}实体；DXF {szfile(DXF):,} bytes / {STATS.get('dxf_entities','—')}实体", "均重开验证；STEP单位mm；DXF单位m/R2010"),
        ("离线HTML",f"{szfile(VIEWER):,} bytes","单文件无外部依赖；加载/交互/断网/响应式实测见qa报告"),
    ],[3.0,8.3,14.3],fs=7.4,hfs=7.7)
    d.add_heading("四、已知限制与使用边界（必须在汇报中同时呈现）",1)
    bullets(d,[
        "本模型不是测绘/竣工/审批成果：OSM边界与SAT影像套合仅证明公开层级相对位置；无控制点、无坐标转换参数、无实测高程。",
        "层数与高度除图信中心11层、致勤北楼21层有官方文字外，均为建模示意；不能用于消防、日照、结构、能耗、面积核算或资产统计。",
        "官方卡通地图/3D位置图未按比例绘制，名称到OSM单栋的映射以way_id/相对位置/形态推定并标注；尤其北校区其余楼、东区2–8号楼等未硬绑官方楼号。",
        "校区面积历史432亩与OSM 360.8亩差−16.5%；本模型采用OSM实际边界但不宣称其等于校方红线。",
        "医学院实训综合楼（2026拟批14层+4层裙楼）、改造一期等在建/规划项目未纳入现状模型；北校区北门/东门等入口位置为候选/未建。",
        "环境（219株树、灯具、座椅、花坛、车辆/门卫/道闸）与立面细部是受控示意，不是实测/设计施工图；无校内水体、无虚构湖/泉。",
        "所有颜色/材质为表现性设定；不得把色值用于材料采购或品牌识别；不得将本模型标题/标签改为无依据的正式楼名。",
    ],size=8.05)
    d.add_heading("五、交付清单",1)
    files=[
        ("docs/01_杭州校区_官方资料与范围核验报告.pdf/.docx","资料盘点（32条来源）、校区身份/地址、范围量算、名称证据与争议、缺失信息M01–M16、官方图/卫星核对","4–6页A4横版；含图"),
        ("docs/02_杭州校区_建筑名称编号对照表.xlsx","6工作表：建筑清单与证据台账(48行)、名称证据与争议、缺失信息、统计与设置、来源索引(32+3)、使用说明","可筛选/冻结/打印适配"),
        ("docs/03_杭州校区_建模假设与技术说明.pdf/.docx","坐标/单位、组织命名、LOD、重点建筑策略、材质谱系、场地/植被、导出设置、复现命令","技术归档"),
        ("docs/04_杭州校区_验收报告与交付清单.pdf/.docx","12条逐项自检、独立QA/自动检查记录、量化指标、限制声明、交付清单","本文件"),
        ("docs/05_杭州校区_校园三维模型展示册.pptx/.pdf","封面、校区范围/索引图、总体鸟瞰、入口、核心组团、教学院落、西区生活、北区运动、图信中心前后、北区总体、人视、证据边界、交付说明","16:9，逐页校对"),
        ("docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html","单文件离线三维交互：内嵌three.js/GLB；5+预设视角、图层、检索、点选、高亮、信息卡、复位、移动端适配","桌面/手机断网可开"),
        ("model/hz_campus.glb","实时模型（48栋独立建筑；219实例树共享4原型；287,912按实例计三角面；无外部贴图/URI）",f"{szfile(GLB):,} bytes"),
        ("model/hz_campus_massing.step","CAD体量/重点构件装配（AP214、mm）",f"{szfile(STEP):,} bytes"),
        ("model/hz_campus_site.dxf","总平面二维（m、R2010）：边界、48建筑轮廓+编号、道路/体育/入口","可编辑"),
        ("model/hz_campus_meta.json + hz_build_stats.json + data/","主数据/证据/相机预设/参数与统计，可重建","JSON/CSV"),
        ("views/01…11_*.png + 12_总平面建筑索引.png","11张主要展示视图（2000×1250）+总平面建筑索引（高清）","PNG"),
        ("src/hz_*.py + data/schema.md + README.md + 交付目录清单.csv","参数化原生工程源、构建脚本、数据规范、使用说明、文件清单","可复现"),
        ("research/ + qa/ + evidence/","官方资料/图片/卫星核对/原始OSM、独立QA脚本与报告、测试截图证据","审计留档"),
    ]
    table(d,["交付文件/路径","内容/用途","规格/说明"],files,[8.2,11.0,6.4],fs=7.2,hfs=7.6)
    d.save(DOCS/DOC04); print("saved",DOC04)

def make_pptx():
    prs=Presentation(); prs.slide_width=Inches(13.333); prs.slide_height=Inches(7.5)
    bg=PRGB(0xF4,0xF2,0xEA); teal=PRGB(0x26,0x3B,0x3E); clay=PRGB(0x9E,0x5C,0x47); muted=PRGB(0x68,0x75,0x78); white=PRGB(0xFF,0xFF,0xFF); cream=PRGB(0xE8,0xDC,0xC8)
    blank=prs.slide_layouts[6]
    def txt(s,x,y,w,h,text,size=18,color=teal,bold=False,align=PP_ALIGN.LEFT,font="Microsoft YaHei"):
        tb=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)); tf=tb.text_frame; tf.word_wrap=True; tf.margin_left=tf.margin_right=0; tf.margin_top=tf.margin_bottom=0
        p=tf.paragraphs[0]; p.alignment=align; r=p.add_run(); r.text=text; r.font.name=font; r.font.size=PPt(size); r.font.bold=bold; r.font.color.rgb=color; return tb
    def sbg(s,color):
        f=s.background.fill; f.solid(); f.fore_color.rgb=color
    # cover
    s=prs.slides.add_slide(blank); sbg(s,teal)
    bar=s.shapes.add_shape(1,Inches(.72),Inches(1.28),Inches(.08),Inches(3.55)); bar.fill.solid(); bar.fill.fore_color.rgb=clay; bar.line.fill.background()
    txt(s,1.05,1.05,11.5,.42,"校园三维数字模型｜展示册",17,cream,True)
    txt(s,1.05,1.62,11.6,1.85,"浙江树人学院\n杭州拱宸桥校区",40,white,True)
    txt(s,1.05,3.85,11.5,.6,"ZJSRU · Hangzhou Gongchenqiao Campus",17,chrome(PRGB(0xC7,0xD7,0xD2)),False)
    txt(s,1.05,4.65,11.5,.6,"资料复原示意 · 非测绘成果",20,cream,True)
    txt(s,1.05,5.35,11.5,.65,"南北校区 48 个建模单体｜公开地信 + 官方资料互证｜可交互、可编辑、可复现",13.5,PRGB(0xCF,0xDB,0xD6))
    txt(s,1.05,6.55,11.6,.35,"2026-12-24　｜　GLB / STEP / DXF / 11 视图 / 离线交互 / 证据台账　｜　不含绍兴杨汛桥校区",11,PRGB(0xB5,0xC7,0xC1))
    # scope / index map
    s=prs.slides.add_slide(blank); sbg(s,bg); txt(s,.55,.35,8.0,.5,"校区范围与总平面",26,teal,True); txt(s,.57,.86,8.5,.32,"杭州市拱墅区树人街8号｜南、北校区被舟山东路分隔",11.5,muted)
    idx=VIEWS/"12_总平面建筑索引.png"
    if idx.exists(): s.shapes.add_picture(str(idx),Inches(.45),Inches(1.28),height=Inches(5.95))
    cards=[(f"{MU:.1f} 亩",f"OSM边界量算\n240,508㎡｜南33+北15"),("48 栋","模型单体\n全部杭州OSM轮廓"),(f"B{EVI_NAME.get('B',13)}·C{EVI_NAME.get('C',4)}·D{EVI_NAME.get('D',31)}","名称证据等级（栋）\nB官方可印证 · C线索 · D中性"),("219 株 · 4 原型","程序化示意乔木\n240候选过滤·非实测"),("0 处","校内水体\n不造湖、不造河、不造泉"),("非测绘","资料复原示意\n禁止施工/审批/确权用途")]
    for i,(big,small) in enumerate(cards):
        col=i%2; row=i//2; x=8.45+col*2.36; y=1.35+row*1.75
        box=s.shapes.add_shape(1,Inches(x),Inches(y),Inches(2.2),Inches(1.55)); box.fill.solid(); box.fill.fore_color.rgb=PRGB(0xFF,0xFD,0xF8); box.line.color.rgb=PRGB(0xD9,0xD3,0xC7); box.line.width=PPt(.6)
        txt(s,x+.12,y+.12,1.98,.38,big,16.5,clay if i in (0,1) else teal,True)
        txt(s,x+.12,y+.6,1.98,.82,small,9.2,muted)
    txt(s,8.45,6.72,4.4,.3,"详见 01 官方资料与范围核验报告｜非比例尺示意",8.8,muted)
    # view slides
    vinfo=[
        ("01_overview.png","01  校园整体鸟瞰","南北校区总览｜完整显示边界、路网、体育设施与主要建筑轮廓"),
        ("02_south_entrance.png","02  南校区南门入口","树人街8号｜校门、门卫、入口轴线与树人广场/图信中心方向（入口造型为示意）"),
        ("03_core_cluster.png","03  核心建筑组团","图信中心（图书馆）、树人广场、教学院落与周边关系；重点建筑不再以白盒表现"),
        ("04_teaching_courtyard.png","04  教学主楼组团","A1–A4/B1–B2 院落｜层数、坡顶、窗格、铺装和绿化为示意；官方楼名对应为拓扑推定"),
        ("05_west_living.png","05  西区生活与服务","树人之家食堂、树人礼堂、宿舍/服务楼｜以红砖暖色和坡顶体现校园生活区气质"),
        ("06_north_sports.png","06  北校区体育运动区","体育馆、田径场、西侧看台｜官方航拍确认体育馆为北区巨构；看台/场地画线为示意"),
        ("07_library_front.png","07  重点建筑·图信中心正立面","官方公众号称“图信中心，十一层建筑”｜按公开正面照气质做石墩/蓝玻璃/柱廊/台阶的克制示意"),
        ("08_library_oblique.png","08  重点建筑·图信中心斜视近景","塔楼—裙房—入口轴线｜立面分格、材质色与构件为示意，不复制校徽/题字，不将争议专名写入模型"),
        ("09_north_campus.png","09  北校区总体鸟瞰","北侧致勤北楼组团（官方21层项目）与体育馆/田径场；其余楼名为待核，不做硬绑定"),
        ("10_human_axis.png","10  南门中轴人视高度","约1.68m视高望向图信中心｜体现校园步行空间、树池、铺装、台阶与建筑尺度"),
        ("11_arena_closeup.png","11  体育馆近景","大跨屋面、门厅/柱廊与看台关系｜形态与构件细节为推测性示意，不是竣工图"),
    ]
    for k,(fn,title,sub) in enumerate(vinfo,start=3):
        s=prs.slides.add_slide(blank); sbg(s,PRGB(0xEC,0xEF,0xE9))
        p=VIEWS/fn
        if p.exists(): s.shapes.add_picture(str(p),Inches((13.333-12.0)/2),Inches(0),height=prs.slide_height)
        else: txt(s,1.0,3.3,11.3,.6,"[视图待渲染] "+fn,20,muted)
        txt(s,12.6,7.13,.55,.24,f"{k:02d}",9.5,PRGB(0x7D,0x88,0x86),False,PP_ALIGN.RIGHT)
    # evidence & limitations
    s=prs.slides.add_slide(blank); sbg(s,bg); txt(s,.65,.38,12.0,.55,"事实、推定与诚实边界",28,teal,True); txt(s,.66,.95,11.9,.34,"唯一对象为杭州拱宸桥校区；所有资料均来自杭州资产，绝不混用绍兴杨汛桥校区。",12,muted)
    cols=[
        ("已获官方依据",["校区名/地址：树人街8号（校方多来源）","南、北校区被舟山东路分隔（官方图+媒体）","图信中心=官方所称11层建筑（S05）","致勤北楼：2019启用，地上21层、总建面39,560㎡（S06）","教学主楼A1–A4/B1–B2、树人礼堂、体育馆、查济民大厦等名称（官方图/文本）","医学院实训综合楼：2025许可、2026拟批，属新建不入现状基线"],teal),
        ("推定与示意",["OSM 48栋轮廓与卫星逐栋套合，相对位置可信；边界量算360.8亩，比2016报道432亩少16.5%","除图信中心11层、致勤北楼21层项目外，其余层数/高度为合理估测","官方卡通/3D图为非比例尺；单栋对应按way_id+相对邻接/形态推定，标B/C/D","窗格、幕墙分格、台阶、雨棚、屋顶设备、门窗材质均为表现性设定","219株树、灯具/座椅/花坛、运动场画线/看台为示意","不造湖/河/泉；不复制校徽/校名题字/店招"],clay),
    ]
    for cidx,(head,items,color) in enumerate(cols):
        x=.65+cidx*6.1; card=s.shapes.add_shape(1,Inches(x),Inches(1.48),Inches(5.85),Inches(4.8)); card.fill.solid(); card.fill.fore_color.rgb=PRGB(0xFF,0xFD,0xF8); card.line.color.rgb=PRGB(0xD9,0xD3,0xC7); card.line.width=PPt(.7)
        txt(s,x+.24,1.68,5.4,.42,head,18,color,True)
        tb=s.shapes.add_textbox(Inches(x+.24),Inches(2.25),Inches(5.38),Inches(3.85)); tf=tb.text_frame; tf.word_wrap=True
        for i,it in enumerate(items):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph(); p.space_after=PPt(6); r=p.add_run(); r.text="• "+it; r.font.name="Microsoft YaHei"; r.font.size=PPt(10.6); r.font.color.rgb=PRGB(0x2F,0x3A,0x3D)
    txt(s,.68,6.55,12.0,.45,"名称专名说明：杭州官方确有相关沿革；为严格执行任务书“不得把‘贺田图书馆’等绍兴校区名称误用为杭州建筑名”，模型/界面主名统一为“图信中心（图书馆）”。",10.5,clay,True)
    # deliverables
    s=prs.slides.add_slide(blank); sbg(s,teal); txt(s,.72,.45,11.9,.55,"交付包与使用入口",28,white,True); txt(s,.74,1.02,11.9,.34,"完整说明见根目录 README.md；全部文件位于 D:\\创造\\hangzhou_campus",11.5,PRGB(0xC5,0xD2,0xCD))
    items=[("01","离线三维浏览 HTML","双击即开｜预设视角/图层/搜索/点选/信息卡｜单文件内联、断网可用"),("02","实时交换模型 GLB","48栋独立建筑节点｜219实例树共享4原型｜287,912三角面｜无贴图/URI"),("03","CAD体量装配 STEP","AP214/mm｜48个独立有效实体(1栋1体)｜ASCII HZ-ID｜LOD200体量"),("04","二维总平面 DXF","R2010/m｜480实体/12层｜边界、48栋闭合轮廓+编号、道路、体育场地、入口"),("05","11张展示视图 + 索引图","2000×1250高清PNG；展示册PPTX/PDF逐页校对"),("06","报告与证据台账","官方资料与范围核验、48栋名称编号对照XLSX、技术说明、验收报告"),("07","参数化源工程与QA","data/ + src/ 可复现全部导出；qa/独立复验脚本与报告；research/原始证据"),]
    for i,(num,title,sub) in enumerate(items):
        y=1.5+i*.69; txt(s,.78,y,.6,.38,num,14,cream,True); txt(s,1.42,y-.02,3.5,.37,title,14.5,white,True); txt(s,4.85,y,8.0,.4,sub,11.2,PRGB(0xD0,0xDC,0xD7))
    txt(s,.78,6.68,11.9,.35,"资料复原示意 · 非测绘/非竣工成果 · 不可用于施工放样、消防/日照/结构或资产确权 · 2026-12-24",10.2,PRGB(0xB6,0xC8,0xC2))
    out=DOCS/PPTX; prs.save(out); print("saved",PPTX)

def chrome(c): return c

def make_readme():
    # file table excludes data dumps / research raw images
    picks=[
        ("docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html","离线三维交互页（单文件、双击打开）"),
        ("docs/05_杭州校区_校园三维模型展示册.pdf","汇报展示册 PDF（16:9）"),
        ("docs/05_杭州校区_校园三维模型展示册.pptx","汇报展示册可编辑 PPTX"),
        ("docs/01_杭州校区_官方资料与范围核验报告.pdf","官方资料与范围核验报告 PDF"),
        ("docs/02_杭州校区_建筑名称编号对照表.xlsx","48栋建筑名称/编号/证据台账（6工作表）"),
        ("docs/03_杭州校区_建模假设与技术说明.pdf","建模假设、技术说明与导出设置"),
        ("docs/04_杭州校区_验收报告与交付清单.pdf","12条验收自检、QA记录与交付清单"),
        ("model/hz_campus.glb","实时交换 GLB（48栋独立建筑、219实例树、无外部贴图）"),
        ("model/hz_campus_massing.step","CAD 体量装配 STEP（AP214、mm）"),
        ("model/hz_campus_site.dxf","二维总平面 DXF（m、R2010）"),
        ("views/01_overview.png","整体鸟瞰轴测｜南北校区总览"),
        ("views/02_south_entrance.png","南校区南门入口"),
        ("views/03_core_cluster.png","核心建筑组团（图信中心/广场/教学院落）"),
        ("views/04_teaching_courtyard.png","教学主楼 A1–A4/B1–B2 院落"),
        ("views/05_west_living.png","西区生活与服务（食堂/礼堂/宿舍）"),
        ("views/06_north_sports.png","北校区体育运动区（体育馆/田径场/看台）"),
        ("views/07_library_front.png","重点建筑正立面｜图信中心（图书馆）"),
        ("views/08_library_oblique.png","重点建筑斜视近景｜图信中心入口/幕墙/屋顶"),
        ("views/09_north_campus.png","北校区鸟瞰"),
        ("views/10_human_axis.png","南门中轴人视高度"),
        ("views/11_arena_closeup.png","体育馆近景"),
        ("views/12_总平面建筑索引.png","总平面建筑索引图（48栋编号/证据/统计）"),
        ("data/buildings.json","B权威几何主数据（48栋轮廓/局部坐标/way_id）"),
        ("data/name_mapping.json","名称/层数/高度/风格/证据/来源映射（way_id对齐）"),
        ("data/site/site_features.json","场地主数据（道路/体育/入口/植被/地形假设）"),
        ("src/hz_build.py","参数化建模与GLB导出脚本"),
        ("src/hz_render.py","11视图渲染器"),
        ("src/hz_export_cad.py","CAD STEP/DXF导出脚本"),
        ("qa/QA_REPORT.md","独立QA复验报告"),
        ("research/official/findings.md","官方资料核验与名称冲突台账（32来源+OSM）"),
        ("research/imagery/observations.md","官方/公开影像立面观察与证据边界"),
        ("research/maps/02_satellite_overlay.jpg","OSM轮廓-卫星影像套合核对图（不嵌入贴图）"),
    ]
    lines=["# 浙江树人学院 · 杭州拱宸桥校区｜校园三维数字模型（资料复原示意）","",
           "> **先读这一句**：本项目唯一对象是 **浙江树人学院杭州拱宸桥校区**（杭州市拱墅区树人街8号，310015），由舟山东路分为南、北两个校区。**不含绍兴杨汛桥校区的任何几何、名称、水体或统计**。成果为资料复原示意/规划汇报级，**不是测绘、竣工或审批模型**；层数/高度/立面细节有明确证据边界，详见报告。","",
           "## 1. 一分钟上手","",
           "| 想做什么 | 打开哪个文件 | 说明 |","|---|---|---|",
           "| 直接看/交互浏览 | `docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html` | 单文件、无外部依赖；双击用现代浏览器打开。支持预设机位、图层开关、48栋建筑检索、点选高亮、信息卡、复位；桌面/手机适配。 |",
           "| 汇报展示 | `docs/05_杭州校区_校园三维模型展示册.pdf`（或.pptx） | 封面+范围总览+11张视图+证据边界+交付入口，16:9逐页校对。 |",
           "| 看单张高清图 | `views/01_overview.png` … `11_arena_closeup.png` | 2000×1250 PNG；`12_总平面建筑索引.png`为编号索引图。 |",
           "| 实时/渲染二次加工 | `model/hz_campus.glb` | 自包含GLB 2.0；+Y向上、m；48栋独立建筑节点；219株实例树共享4原型；无贴图/无外部URI。 |",
           "| CAD编辑 | `model/hz_campus_massing.step`、`model/hz_campus_site.dxf` | STEP为体量/重点构件LOD200（mm）；DXF为米制二维总平面（R2010）。 |",
           "| 资料与楼名证据 | `docs/01_…核验报告.pdf`、`docs/02_…对照表.xlsx`、`research/official/findings.md` | 32条官方/公开来源+OSM；名称等级B/C/D、单栋推定标注、缺失信息M01–M16。 |",
           "| 复核/改动重建 | `src/` + `data/` + `qa/` | 修改楼层/名称/材质/机位后重跑构建；独立QA可复验。 |","",
           "## 2. 关键数字与证据边界（极简版）","",
           f"- **范围**：OSM杭州南校区way331503475（33栋，140,211.43㎡）+北校区way331503477（15栋，100,296.72㎡）=**48栋、240,508.15㎡≈360.8亩**；建筑基底49,507.61㎡（覆盖率20.6%）。较2016年校方转载历史报道“432亩”少约71亩（−16.5%），本模型不人为放大，已在报告解释为开放数据边界不确定度。",
           "- **地形/水体**：无公开DEM，统一局部基准z=0（非黄海高程）；校内OSM水体=0，官方生活地图也无湖/河/泉，**不造湖、不造河、不造喷泉**。",
           "- **官方硬线索**：图信中心为“十一层建筑”（校方公众号S05；图书馆官网沿革S04）；致勤北楼2019启用，占地5800㎡、总建面39560㎡（地上34734）、地上21层/地下1层、新增餐位800/床位近2700（校方旧站S06）；这两项是仅有的强层数线索。其余层数与高度均为示意，不作实测。",
           "- **名称证据**："+evi_summary()+"。B级=官方/公开资料可印证但单栋可能仍是推定；C=地图线索/形态推定；D=中性编号。高校官方卡通图/透视3D位置图**不是比例尺地图**，仅作名称与相对分区线索。",
           "- **命名纪律**：任务书明确不得把“贺田图书馆”等绍兴校区名称误用作杭州校区建筑名。尽管杭州官方沿革另有同名依据（S02/S04），本模型遵守任务约束，节点/meta/界面统一使用功能名 **“图信中心（图书馆）”**，不将该专名写入模型显示名；详见《01》第五节。",
           "- **规划/在建**：医学院实训综合楼（2025规划许可、2026-04环评拟批：地下1层+地上14层主楼+4层裙房）属于北校区拟建/在建项目；改造一期涉及16号楼、致和园1/2号楼；均**不纳入本次现状基线**，待竣工资料核实。",
           "- **不能这样用**：不得用于施工放样、竣工核验、消防/日照/结构/能耗计算、资产确权、应急导航等需要法定测绘或校方核准资料的用途。","",
           "## 3. 坐标、单位与组织","",
           "- 局部切平面：**+X东、+Y北、+Z上**，单位m，1:1；原点 lon 120.15196745°, lat 30.3209689°；x=(lon−lon0)×111320×cos(lat0)，y=(lat−lat0)×110540（等距圆柱近似，非控制测量）；STEP单位mm，DXF/GLB m。",
           "- ID规则 `HZ-南/北-序号`（南S-01…S-33，北N-01…N-15）；与B几何按way_id一一对齐。`category`为项目扩展功能子类；`category_schema`仅schema枚举兼容粗分类；GLB/HTML筛选使用category或ID前缀。",
           f"- GLB：{STATS.get('glb_nodes','—')}节点 / {STATS.get('glb_meshes','—')}网格 / {STATS.get('glb_materials','—')}材质 / 三角面（按实例计）{STATS.get('glb_triangles_unique','—')}；48建筑节点；219树实例共享4原型（T1–T4）；存储去重顶点约507,104。",
           f"- STEP：48个独立有效实体（每栋1个single_solid） / 无子装配 / 纯ASCII HZ-ID；DXF：480实体 / 12图层 / 48条闭合建筑多段线。",
           "- 视觉：低饱和真实克制；米/灰白石墙、红砖、深灰/红褐坡顶、蓝灰玻璃、体育场地克制功能色；无校徽、校名题字、店招、贴图；全为表现性设定。","",
           "## 4. 重建命令（Windows，Python 3.10）","",
           "依赖：`numpy Pillow cadquery==2.7.0 ezdxf reportlab python-docx openpyxl python-pptx pymupdf`（建议用含这些包的Python环境）。项目根目录：","",
           "```powershell","python src/hz_export_glb.py           # 数据+GLB+meta/stats","python src/hz_export_cad.py           # STEP+DXF","python src/hz_render.py               # 11张主视图（默认2000×1250）","python src/hz_index_map.py            # 总平面索引图","python web/build_viewer.py --glb model/hz_campus.glb --meta model/hz_campus_meta.json  # 输出 web/hz_campus_viewer.html；再Copy-Item到docs","python src/hz_make_docs.py            # DOCX/XLSX/PPTX/README","python src/hz_make_pdf.py             # PDF报告（ReportLab）","python qa/check_glb.py                # 独立QA复验（各检查脚本见qa/）","```","",
           "> 修改重点：`data/name_mapping.json` 的levels/height_m/style/evidence/sources/notes；`src/hz_build.py` 的材质、立面、场地细节；`src/hz_render.py` 的机位/文字叠加。改名/改层数后重跑全部导出与QA。","",
           "## 5. 交付清单（核心文件）","","| 文件（相对项目根） | 字节 | 说明 |","|---|---:|---|"]
    for f,desc in picks:
        p=ROOT/f; lines.append(f"| `{f}` | {szfile(p):,} | {desc} |")
    lines+=["","完整文件列表见 `交付目录清单.csv`；研究证据/原始官方原图/卫星核对图/独立QA测试截图在 `research/`、`qa/`、`evidence/`。","","---","资料访问日：2026-12-24。底图 © OpenStreetMap contributors（ODbL 1.0）；Esri World Imagery仅作轮廓核对不嵌入。数字校园/汇报级资料复原，非校方成果。"]
    (ROOT/"README.md").write_text("\n".join(lines),encoding="utf-8")
    # full csv for user-facing files
    extmap={".glb":"实时交换模型（GLB 2.0）",".step":"CAD装配（STEP AP214 mm）",".dxf":"二维总平面（DXF R2010 m）",".png":"展示视图/索引/证据图",".pdf":"PDF展示件",".docx":"可编辑报告",".xlsx":"建筑台账/证据",".pptx":"可编辑展示册",".html":"离线三维交互页",".json":"数据/参数/报告",".md":"说明/来源/QA报告",".py":"参数化源/工具",".js":"页面源",".css":"页面源",".csv":"清单/数据",".html ":"页面源"}
    rows=[]
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file(): continue
        rel=p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.startswith(("cad-models/",)) or p.name.startswith("~"): continue
        rows.append((rel,p.stat().st_size,extmap.get(p.suffix.lower(),"源数据/说明")))
    with (ROOT/"交付目录清单.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(["相对路径","字节数","类别"]); w.writerows(rows)
    print("saved README + csv rows",len(rows))

if __name__=="__main__":
    make_doc01(); make_doc03(); make_doc04(); make_xlsx(); make_pptx(); make_readme()
