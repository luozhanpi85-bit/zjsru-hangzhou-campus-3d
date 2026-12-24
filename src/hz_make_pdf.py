# -*- coding: utf-8 -*-
"""ReportLab PDF for杭州报告01/03/04（不依赖Word/Office）。"""
from __future__ import annotations
import json, html, sys
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
sys.path.insert(0,str(Path(__file__).resolve().parent)); import hz_make_docs as H
ROOT=H.ROOT; DOCS=H.DOCS; RES=H.RES; VIEWS=H.VIEWS
TEAL=colors.HexColor("#263B3E"); CLAY=colors.HexColor("#9E5C47"); SAGE=colors.HexColor("#6F8C6C"); INK=colors.HexColor("#243034"); MUTED=colors.HexColor("#687578"); LIGHT=colors.HexColor("#EEF2EB"); LIGHT2=colors.HexColor("#F4EFE6"); GRID=colors.HexColor("#C8CEC8")
W,HGH=landscape(A4); ML=MR=1.2*cm; MT=1.05*cm; MB=1.05*cm; CW=W-ML-MR
F="STSong-Light"
def P(t,sz=8.2,col=INK,align=TA_LEFT,lead=None):
    if lead is None: lead=sz*1.36
    return ParagraphStyle("s",fontName=F,fontSize=sz,leading=lead,textColor=col,alignment=align,wordWrap="CJK",splitLongWords=1)
def pa(t,style=None):
    style=style or P()
    s=html.escape(str(t)).replace("\n","<br/>")
    return Paragraph(s,style)
def heading(num,title,sub=""):
    left=Table([[pa(num,P(8,9,colors.white,TA_CENTER))]],colWidths=[.72*cm],rowHeights=[.62*cm]); left.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),CLAY),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),0)]))
    txt=pa(title,P(12.5,15,TEAL)); t=Table([[left,txt]],colWidths=[.86*cm,CW-.86*cm]); t.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),1),("BOTTOMPADDING",(0,0),(-1,-1),2),("LINEBELOW",(0,0),(-1,-1),.45,colors.HexColor("#D8D1C4"))])); return t
def callout(label,text,accent=CLAY,fill=LIGHT2,fs=8.2):
    para=pa(label+"  "+text,P(fs,fs*1.45,INK)); t=Table([["",para]],colWidths=[.16*cm,CW-.16*cm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(0,0),accent),("BACKGROUND",(1,0),(1,0),fill),("LEFTPADDING",(1,0),(1,0),8),("RIGHTPADDING",(1,0),(1,0),8),("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),("VALIGN",(0,0),(-1,-1),"TOP")])); return t
def table(headers,rows,widths,fs=7.1,hfs=7.5,center=()):
    data=[[pa(h,P(hfs,hfs*1.25,colors.white,TA_CENTER)) for h in headers]]
    for row in rows:
        data.append([pa(v,P(fs,fs*1.33,INK,TA_CENTER if j in center else TA_LEFT)) for j,v in enumerate(row)])
    t=Table(data,colWidths=[w*cm for w in widths],repeatRows=1)
    style=[("BACKGROUND",(0,0),(-1,0),TEAL),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("GRID",(0,0),(-1,-1),.35,GRID),("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3)]
    for i in range(1,len(data)): style.append(("BACKGROUND",(0,i),(-1,i),LIGHT if i%2==0 else colors.white))
    t.setStyle(TableStyle(style)); return t
def shot(im,cap,w_cm):
    return Image(str(im),width=w_cm*cm,height=w_cm*cm*im.size[1]/im.size[0]) if False else im
def on_page(c,doc):
    c.saveState(); c.setFillColor(CLAY); c.rect(0,HGH-.38*cm,W,.38*cm,fill=1,stroke=0); c.setFont(F,7.2); c.setFillColor(MUTED)
    c.drawString(ML,MB-.55*cm,"浙江树人学院 · 杭州拱宸桥校区｜资料复原示意 · 非测绘成果 · 2026-12-24")
    c.drawRightString(W-MR,MB-.55*cm,f"第 {doc.page} 页")
    c.restoreState()
class Doc:
    def __init__(self,fn,title,sub,tag):
        self.fn=fn; self.story=[]
        self.story.append(Table([[pa("浙江树人学院 · 杭州拱宸桥校区",P(21,24,TEAL)),]],colWidths=[CW],style=TableStyle([("LEFTPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),1)])))
        self.story.append(Table([[pa(sub,P(12.5,15,CLAY))]],colWidths=[CW],style=TableStyle([("LEFTPADDING",(0,0),(-1,-1),0),("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),2)])))
        self.story.append(pa(tag,P(7.4,9,MUTED))); self.story.append(Spacer(1,.12*cm))
        rule=Table([[""]],colWidths=[CW],rowHeights=[.05*cm],style=TableStyle([("BACKGROUND",(0,0),(-1,-1),CLAY)])); self.story.append(rule); self.story.append(Spacer(1,.18*cm))
    def add(self,*f): self.story.extend(f)
    def save(self):
        doc=BaseDocTemplate(str(self.fn),pagesize=(W,HGH),leftMargin=ML,rightMargin=MR,topMargin=MT,bottomMargin=MB,title=self.fn.stem,author="浙江树人学院杭州校区三维模型项目组")
        fr=Frame(ML,MB,CW,HGH-MT-MB,id="F",leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0); doc.addPageTemplates([PageTemplate(id="P",frames=[fr],onPage=on_page)]); doc.build(self.story); print("PDF",self.fn.name,H.szfile(self.fn))

def pdf01():
    d=Doc(DOCS/"01_杭州校区_官方资料与范围核验报告.pdf","","01 官方资料与校区范围核验报告","资料访问截止：2026-12-24　｜　唯一目标：杭州拱宸桥校区（杭州市拱墅区树人街8号）　｜　不含绍兴杨汛桥校区")
    d.add(callout("校区身份与限定：","本项目严格限定杭州拱宸桥校区，所有几何由杭州南北校区OSM边界、卫星影像与官方/公开资料生成，未复制任何绍兴杨汛桥校区的边界、建筑、道路、水体、名称或统计。成果为资料复原示意，非测绘/竣工模型。"),Spacer(1,.12*cm))
    d.add(heading("一","校区名称、地址与沿革核验"),table(["项目","核验结论","依据/说明"],[
        ("现行校区名","浙江树人学院杭州拱宸桥校区（曾用/并行称“浙江树人大学杭州校区/拱宸桥校区”）","校方官网、招生网、继续教育学院2025–2026通知；S01/S08/S09/S27"),
        ("正式地址","杭州市拱墅区树人街8号（邮编310015）","校方官网页脚/招生简章/继续教育学院；历史资料偶见“树人路8号”“舟山东路19号/36号”，属旧行文异写/校区门址或学院门址；S08/S09明确考生从树人街8号南校区南门进入。"),
        ("空间格局","被舟山东路分为南、北两个校区；南校区位于路南，北校区位于路北","S08/S09官方位置图、S29媒体及OSM边界互证；南校区有南门/北门/西门，北校区有南门（临舟山东路）/北门（湖州街侧，位置候选）。"),
        ("总用地口径","公开较早口径约432亩（2016年校方转载《联谊报》历史报道）；学校2026页面“1163余亩”为两校区合计，不能反推单校区","S26/S27；OSM南+北边界量算24.05 ha≈360.8亩，不人为放大。"),
        ("新建/改造项目","医学院实训综合楼：2025规划许可、2026-04环评拟批（北校区，地下1层+地上14层主楼+4层裙楼）；改造一期：16号楼、致和园1/2号楼","S18/S19/S20：属在建/拟建或改造，不纳入现状基线补造；列入待核实M13。"),
    ],[2.6,9.8,14.7],fs=7.4),Spacer(1,.14*cm))
    d.add(heading("二","资料盘点（按可信度与用途）"),table(["资料类别","具体资料","可证明/用途","限制与处理"],[
        ("A 校方/官方公开文本","官网校园风光、图书馆沿革、后勤处生活地图/停电通知、继续教育学院位置图、校方公众号文章、招生章程","名称、功能、局部层数/规模、相对布局线索","S01–S17,S21–S27,S30；宣传文本/卡通图非测绘，不用于量取坐标"),
        ("A 规划/招标/环评","杭州规划资源局许可、杭州生态环境局公示、浙江公共资源交易中心招标公告","新建/改造项目性质、规模、时序","S18–S20；许可/拟批不等于已竣工，不入现状几何"),
        ("B 开放地理数据","OSM南校区way331503475、北校区way331503477、48建筑轮廓、236条道路、15片体育pitch、周边POI","真实相对位置、轮廓、面积基础；无名称/层数/高度/校内水体","ODbL 1.0；与卫星z19逐栋叠合复核"),
        ("B/C 公开影像","Esri World Imagery（2026-12-24访问）；官方校园风光/公众号原图；继续教育学院三维位置示意图","屋顶形态/颜色、体量、高度关系、场地语义互证；仅核对，不作为贴图嵌入","影像受光影/遮挡影响，单张照片不能推断背立面"),
        ("C 第三方线索","商业地图POI、公开学生数字孪生demo","仅发现名称线索；不采信其坐标/层数/面积/建成年份","学生demo互相矛盾且混用两校区名称，未用于建模参数"),
    ],[3.0,7.3,8.3,8.5],fs=7.1),Spacer(1,.14*cm))
    d.add(heading("三","校区范围与测绘基准"),table(["项目","核验/量算值","说明"],[
        ("南校区边界","OSM way 331503475，24顶点闭合；投影面积 140,211.43㎡≈210.32亩；33栋建筑基底34,448.55㎡","bbox约 120.14814–120.15535°E, 30.31753–30.32084°N"),
        ("北校区边界","OSM way 331503477，14顶点闭合；投影面积 100,296.72㎡≈150.45亩；15栋建筑基底15,059.06㎡","bbox约 120.15270–120.15579°E, 30.32076–30.32441°N"),
        ("合计","240,508.15㎡≈24.05 ha≈360.8亩；建筑基底49,507.61㎡；建筑覆盖率20.6%","球面复核24.17 ha差0.5%内；较2016年历史报道432亩少约71亩（−16.5%）。可能因OSM边界未纳入道路/水域/部分校园用地或边界口径不同；原样保留并作为不确定度说明。"),
        ("局部坐标系","原点 lon 120.15196745°, lat 30.3209689°；+X东 +Y北 +Z上；单位m","x=(lon−lon0)×111320×cos(lat0)；y=(lat−lat0)×110540；等距圆柱近似，非CGCS2000/施工控制测量"),
        ("地形/高程","无公开DEM/实测高程；统一局部基准 z=0（非黄海高程）","不虚构坡地/台地/地下；台阶/路缘仅示意，未测真实高差"),
        ("校内水体","0（OSM南北校区内无natural=water/waterway；官方生活地图未标湖、河、喷泉）","不造湖、不造泉；上塘河/运河等仅校外环境，不纳入校内模型"),
    ],[2.4,10.3,14.4],fs=7.25),Spacer(1,.12*cm))
    d.add(callout("范围结论：","总平面与48个建筑轮廓可在公开资料层级复现；绝对精度未做控制测量。OSM面积较432亩历史口径少16.5%，建议在汇报同时展示本页声明，并以校方红线/竣工图复核。",accent=SAGE,fill=LIGHT,fs=7.8))
    # images
    figs=[(RES/"maps/02_satellite_overlay.jpg","OSM边界/建筑与Esri卫星z19套合复核"),(RES/"official/official_life_map_1.jpg","校方后勤处《两校区生活地图》杭州页（S07，2023-09-15；卡通示意）"),(RES/"imagery/hz_img_002.png","继续教育学院《8号楼位置图》（S08，2025-12-23；三维示意）")]
    row1=[]; row2=[]
    for p,cap in figs:
        if p.exists():
            from PIL import Image as PILImage
            im=PILImage.open(p).convert("RGB"); w=8.6*cm; h=w*im.size[1]/im.size[0]; maxh=5.0*cm
            if h>maxh: h=maxh; w=h*im.size[0]/im.size[1]
            row1.append(Image(str(p),width=w,height=h)); row2.append(pa(cap,P(6.5,8,MUTED,TA_CENTER)))
        else: row1.append(pa("[图待生成]")); row2.append("")
    ft=Table([row1,row2],colWidths=[8.9*cm]*3); ft.setStyle(TableStyle([("ALIGN",(0,0),(-1,-1),"CENTER"),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2)]))
    d.add(Spacer(1,.12*cm),ft,Spacer(1,.1*cm))
    d.add(heading("四","建筑名称证据与命名冲突处理"),table(["对象/线索","官方依据等级与内容","本模型显示名/处理"],[
        ("南校区中心图书馆/图信中心","S04：2004-11图书信息大楼落成、时设1–4层约2万㎡；2007成立“图书与信息中心”；S05公众号称“图信中心，十一层建筑”“树人广场在其门前”；S07写“图书馆”","显示名“图信中心（图书馆）”；主楼11层按S05；不采用“贺田图书馆”作模型对象名/展示标题（见下）"),
        ("“贺田图书馆”专名冲突","S02官网页标题/S04沿革称2021-11-08更名回“贺田图书馆”；S08位置图也标此名。但用户任务书明确：不得把“贺田图书馆”等绍兴校区名称误用为杭州校区建筑名。","本模型遵守任务约束：所有节点/meta/界面/报告正文用功能名“图信中心（图书馆）”；仅在本证据表记录该官方命名事实及约束，不将专名写入模型。"),
        ("教学主楼A1–A4、B1–B2","S05、S07、S08/S09、S10均列A1–A4/B1–B2；S08标裙房B1/B2","按位置图院落相对行列：A1/S-31东列南、A2/S-32西列南、A3/S-28东列中、A4/S-27西列中、B1/S-26东列北、B2/S-25西列北；全部标官方图拓扑推定，层高为示意。"),
        ("树人礼堂、树人之家食堂","S05/S07/S08明确南校区有礼堂/树人礼堂、树人之家食堂；位置图在图书馆西北侧画礼堂","树人礼堂→HZ-S-10（way524374113，2633㎡，半圆后殿平面，推定）；树人之家食堂→HZ-S-13（way524374092，1340㎡，位于礼堂西侧，推定）"),
        ("致勤北楼/综合主楼","S06（2019-10-28）：占地5800㎡、总建面39560㎡（地上34734）、地上21层/地下1层、餐位800/床位近2700；S14：致勤东/西/北1/北2四幢；S32：北1楼15–21楼为公寓","北校区最北OSM三轮廓HZ-N-01/02/03总基底1743㎡，与34734/21≈1654㎡/层协调，按同一项目双翼A/B座21层塔楼（示意75.6m）+3层裙房（13m）表达；标注A/B座为本模型区分，不是官方分楼名，也不等于致勤东/西楼。"),
        ("体育馆/田径场/看台","S05/S07/S10/S16列北校区体育馆、田径场；S07把体育馆画在操场西侧、旁有看台；官方航拍中央大屋顶场馆与OSM N-05位置互证","HZ-N-05大跨轮廓（6822㎡）贴近田径场西侧→体育馆（公开资料+形态互证）；HZ-N-04长条紧邻跑道西侧→看台（单一卡通线索C级）；W524383311大pitch 98×179m→北校区田径场（官方+形态B级）"),
        ("查济民大厦/东区楼群","S08图标“查济民大厦（行政中心1）”“行政中心2”“实验大楼”“20号楼”“9/10/14号楼”等；S15确认查济民大厦在南校区","仅对东区最大L形HZ-S-14（2140㎡）作“查济民大厦（推定对应）”；其余因图非比例尺不能精确配准，用中性编号并记录官方楼号线索"),
    ],[3.0,9.4,14.7],fs=6.95),Spacer(1,.12*cm))
    d.add(heading("五","缺失信息清单（M01–M16摘要）"),table(["编号","缺失项","影响","当前处理/建议补充"],[
        ("M01","校方红线图/带坐标总平面CAD","边界精度/完整性","采用OSM+卫星；不人为放大；向建设/资产处申请红线图与坐标"),
        ("M02","逐栋官方台账（正式名/功能/编号）","名称可能错配","官方文字按证据等级；其余中性编号；申请资产台账/可叠合总图"),
        ("M03","各栋层数、层高、总高、剖面","除两处硬线索外仅示意","图信中心11层(S05)、致勤北楼项目21层(S06)；其余合理估测并入台账；申请立面/剖面"),
        ("M04","实测地形高程/竖向/挡墙/坡道","真实高差无法表达","统一z=0；台阶/路缘示意；申请1:500地形/竖向/DEM"),
        ("M05","屋顶真实形式/坡度/设备","坡顶/平顶/屋架可能误判","按卫星与类型示意；申请正射航拍/屋顶平面"),
        ("M06","立面窗洞/幕墙分格/材料色","立面细节非实测","按建筑类型和公开影像作克制节奏；全部标表现性设定；申请立面图/高清照片/材料表"),
        ("M07","图信中心各翼层数/塔楼/幕墙细部","重点建筑真实性受限","按官方11层+官方正面照做石墩/蓝玻璃/柱廊/台阶/采光顶示意，不复制校徽题字；申请竣工图/背立面照片"),
        ("M08","致勤北楼平面组合/N-01/02/03对应/总高","北校区地标体量不确定","三轮廓按同一21层项目双翼A/B座+入口裙房示意；标组团推定；申请官方总平面/立面"),
        ("M09","HZ-S-10礼堂/S-13树人食堂/S-14查济民精确对应","推定可能错位","按官方图相对关系+OSM形态推定；申请带坐标导览/现场核牌匾"),
        ("M10","东区2–8号楼/20号楼/9/10/11号楼逐栋对应","不能将官方楼号精确绑定","采用中性编号；报告保留官方楼号清单；申请总平面/门牌"),
        ("M11","道路红线宽度/消防通道/停车/落客/慢行","道路/交通仅名义估算","OSM校内38条+周边198条，名义宽度；不造假地下停车；申请交通组织图/竣工图"),
        ("M12","逐株绿化/树种/小品/灯具/座椅","环境仅示意","219株程序化示意乔木4原型，避让建筑/道路/体育/视廊；申请景观施工图/测绘"),
        ("M13","医学院实训综合楼（拟建14层+4层裙房）及改造一期现状","底图可能滞后","不纳入现状模型；报告列规划/在建待核；待竣工图/现场航拍"),
        ("M14","北校区北门/东门等门位/部分出入口","入口数/位置不确定","仅建南门S-33、北校区南门N-15门卫；东门无依据不建；现场踏勘/官方总图"),
        ("M15","测量坐标系/高程基准/控制点","不能用于放样/法定测绘","局部等距圆柱近似；非法定坐标；补CGCS2000参数/水准点"),
        ("M16","官方卡通/三维位置图精确尺寸与坐标","无法据图量距/量高","仅作名称/相对分区线索，不作尺寸来源；索取正式总平面"),
    ],[1.0,5.8,4.7,15.6],fs=6.95),Spacer(1,.12*cm))
    d.add(heading("六","核验结论"),pa("① 校区身份、地址、南/北校区分隔与舟山东路关系已获官方多来源与卫星互证；全项目未混入绍兴杨汛桥数据。② 48栋几何来自杭州OSM，经Esri World Imagery z19逐栋套合，无整体偏移；48为模型单体基线，不等于校方资产总数。③ 仅图信中心11层、致勤北楼项目地上21层/地下1层有直接官方层数文字；其余层数/高度为示意。④ 名称争议与取舍已记录；官方图非比例尺。详见同名DOCX完整版、XLSX台账与research/official/findings.md。",P(7.9,10.7)))
    d.save()

def pdf03():
    d=Doc(DOCS/"03_杭州校区_建模假设与技术说明.pdf","","03 建模假设与技术说明","版本：2026-12-24 交付版　｜　单一参数化数据 → GLB/STEP/DXF/渲染/离线HTML　｜　资料复原示意 · 非测绘成果")
    d.add(heading("一","建模原则与证据边界"),*[pa("• "+b,P(7.9,10.5)) for b in [
        "唯一对象是杭州拱宸桥校区（南、北校区）；以OSM边界/48处建筑轮廓为几何骨架，Esri卫星影像逐栋复核；不移动、不旋转、不删除任何OSM建筑轮廓。",
        "官方资料仅用于名称/功能/局部层数与相对分区线索：图信中心11层（官方公众号S05）、致勤北楼项目地上21层/地下1层（官方启用稿S06）有明确文字；其余层数/高度为合理估测，全写入证据台账。",
        "官方卡通生活地图与三维位置图无坐标/比例尺，不能直接数字化为轮廓；仅按相对邻接与形态特征作拓扑推定，标B/C/D。",
        "任务名称纪律：不把绍兴杨汛桥任何建筑/道路/景观/统计/名称移植到杭州；所有ID以HZ-开头；图信中心统一显示功能名“图信中心（图书馆）”，不将“贺田图书馆”写入节点/meta/界面。",
    ]],Spacer(1,.1*cm))
    d.add(heading("二","坐标系、单位与规模"),table(["项目","约定","说明"],[
        ("平面坐标","局部切平面；+X东、+Y北、+Z上；m，1:1","原点=(120.15196745°E,30.3209689°N)；x=(lon−lon0)×111320×cos(lat0)，y=(lat−lat0)×110540；等距圆柱近似，仅展示用，非法定控制坐标。"),
        ("高程基准","z=0局部地面基准，非黄海高程；无DEM","统一平地，基底板厚2.4m仅模型底座，不表达真实地下空间；不建坡地/挡墙/梯田/地下室。"),
        ("规模",f"校界 {H.AREA_T:,.2f}㎡≈{H.MU:.2f}亩；建筑基底 {H.FP_TOTAL:,.2f}㎡；覆盖率约{H.FP_TOTAL/H.AREA_T*100:.1f}%","南校区140,211.43㎡/33栋；北100,296.72㎡/15栋；公开较早432亩为2016历史报道，OSM少约71亩（−16.5%），未人为缩放。"),
        ("绝对精度声明","OSM+卫星套合，约米级至数米级偏差，未做控制测量","不能用于放样、竣工核验、消防/日照/结构计算、导航或法定测绘。"),
    ],[2.6,8.7,15.8],fs=7.3),Spacer(1,.12*cm))
    d.add(heading("三","模型组织、命名与可编辑结构"),table(["交付载体","组织方式","粒度/说明"],[
        ("GLB 2.0（实时交换）","根节点含校区身份；功能分组：地形、校内道路/铺装、周边道路、体育场地、水体(空)、48栋独立建筑、景观/219实例树、入口/门卫、室外小品/标识、辅助","节点名=HZ-编号_显示名；extras含编号/类别/证据等级/层数/高度/来源；乔木共享4套低模原型；无贴图、无外部URI。"),
        ("STEP AP214（CAD体量）",f"1个顶层装配 + {H.STATS.get('step_solids','—')}个独立B-rep实体（每栋1个LOD200体量棱柱，single_solid）；产品名纯ASCII HZ-ID，颜色随风格","单位mm，1:1；每栋按OSM轮廓×示意总高拉伸，便于替换/量体；不含重点立面/屋顶等细节（这些在GLB/渲染层）；中文名/证据/层高见GLB、meta、DXF与台账。"),
        ("DXF R2010（二维总图）","图层含00_BOUNDARY、01_ROADS_CITY、02_ROADS_CAMPUS、03_SPORTS、04_BUILDINGS、05_BUILDING_LABELS、06_PLAZAS、07_TREES、08_TRACK、09_GATES（共12图层表项）","单位m；480实体；48个建筑闭合多段线+48个HZ编号文字；219株树示意点；无水体层；可在CAD/QGIS继续编辑。"),
        ("JSON/CSV（主数据）","data/buildings.json（48条几何）、name_mapping.json（名称/层数/高度/风格/证据）、site/site_features.json（道路/体育/入口/植被）","全部导出同源；名称/层数可单独维护，重跑脚本重建。"),
        ("离线HTML","单文件内联three.js r128+GLTFLoader+OrbitControls+CSS+GLB(Base64)","无需网络/服务器；预设机位、6类图层、48栋检索/点选/高亮/信息卡/复位；桌面与手机响应式。"),
    ],[2.9,10.8,13.4],fs=6.95),Spacer(1,.1*cm))
    para=pa("命名规则：HZ-南/北-序号（南S-01…S-33，北N-01…N-15），B权威数据按面积质心排序，与名称映射按OSM way_id逐栋对齐（已修正初稿排序差异）。category为项目扩展功能子类；category_schema仅schema枚举兼容粗分类；GLB/HTML筛选使用category或ID前缀。",P(7.2,9.4,MUTED)); d.add(para,Spacer(1,.1*cm))
    d.add(heading("四","建筑分级建模策略（LOD）"),table(["层级/对象","具体建模内容","依据与简化"],[
        ("LOD100 场地总图","南/北校区OSM边界；舟山东路分隔及周边路网；校内38条道路/步道名义宽度；15片体育场地；南门/北校区南门门卫；无水体","道路宽度名义估算（车行6m/服务4m/步道1.8m；校外主干16–40m）；OSM校内仅1条步道；广场/连廊/夜景未细建。"),
        ("LOD200 全部48栋体量","按真实OSM平面、层数/总高估测挤出；按平面与类型选双坡瓦屋面、红瓦/金属坡顶、平屋顶、拱壳、膜结构；底座+屋顶设备","除图信中心/致勤北楼外，层数/高度为示意；屋面颜色参考卫星与官方图气质，为表现性设定；背立面未观测不加装饰。"),
        ("LOD300 重点建筑","①图信中心S-20：官方称11层，浅暖灰石材高塔+横向低长裙房，塔两端厚“书挡”石墩、顶部通长蓝玻璃带、两侧蓝玻璃竖条、中部约7开间横向窗带+浅灰壁柱；裙房长柱廊/中央宽台阶/入口玻璃雨棚/蓝绿多坡玻璃采光顶；②教学A1–A4/B1–B2：米黄/粉米砖、白腰线、粉红花岗岩基座/台阶花池、成列窗、坡顶、屋顶浅灰镂空框架格架；③体育馆N-05：深灰褐条肋大坡屋顶、浅灰巨石门框正脸+多道横梁、前挑水平雨棚、两翼玻璃盒、红褐宽台阶台基；④树人礼堂S-10：半圆后殿轮廓、石基、竖向肋；⑤看台N-04阶梯+罩棚；⑥致勤北楼N-01/02：21层双翼+3层入口裙房；⑦食堂/生活/行政/科研楼按类型区分。","图信中心依据S02官方正面照/官方11层文字与卫星屋顶；体育馆经官方航拍hz_img_001与位置关系互证；致勤北楼层数依据S06；树人礼堂仅室内照/文字、外观无证据，保持克制；窗格/幕墙/台阶/雨棚/设备数量为受控示意，不称逐窗实测；不复制校徽/题字/店招。"),
        ("LOD300 一般建筑","宿舍/旧式教学办公：红砖/暖灰墙、线脚、规则窗列、深色坡顶/平顶、阳台/空调机位；小型服务：单层/低层框架+女儿墙/坡顶；设备箱/垃圾房/围栏简化","按卫星与建筑类型；不随机装饰；按风格参数变化墙面/基座/屋面/窗格；无依据立面不加复杂装饰。"),
        ("LOD400 环境与小品","219株程序化示意乔木（由D的240候选点避让后落位；4原型T1圆冠常绿/T2展枝落叶/T3锥形常绿/T4小乔木观赏，实例101/24/35/59），避开建筑/道路/体育/广场/主视廊；树人广场铺装轴线/花坛示意；门卫/伸缩门/道闸/灯柱/座椅/垃圾箱/花箱/宣传栏示意；体育场画线","全部示意，非逐株实测；不创建虚构湖/喷泉/雕塑/校徽校名墙；除静态示意设施外无人物/车辆。"),
    ],[3.0,12.0,12.1],fs=6.7),Spacer(1,.12*cm))
    d.add(heading("五","风格谱系与材质色表（低饱和表现性设定）"),table(["部位","主要材质名/色值（sRGB hex）","使用说明"],[
        ("墙体/石材","wall_cream #DDD4C1；wall_ivory #E4DDCF；wall_warmstone #C8BCA5；wall_lightstone #D6CDB9；wall_terracotta #C19174；wall_brickrose #A8695A；wall_redbrick #905749；stone_trim #D9CFBA；stone_base_darkbrown #693F35","图信中心/公共建筑米白浅石；教学主楼米灰+浅粉米+白腰线+粉红花岗岩基座；老宿舍/部分教学楼红砖暖色；基座加深。色值仅供本模型，不是材料检测/采购依据。"),
        ("玻璃/幕墙","glass_teal #3F7079；glass_teal_light #55848A；glass_bluegreen #4B7D7D；glass_bluegrey #5B7485；glass_dark #31454E；glass_light #89ADB3；glass_sky #B7CFD7","低粗糙度不透明着色；较浅用于北向/采光顶，深色用于幕墙；避免真实镜面/过强反射。"),
        ("屋面/设备","roof_tile #4C4F54；roof_tile_alt #575A5F；roof_slate #474B51；roof_metal_red #7F4036；roof_metal_red_alt #8D4A3D；roof_silver #C2C6C6；roof_gravel #98958C；solar_panel #2F4355；equipment #A1A8AA","坡顶深灰/红褐、平屋顶灰/砾石、局部屋顶设备/构架；体育馆条肋屋面与图信中心蓝绿采光顶均作风格化表现。"),
        ("场地/体育","terrain_campus #93A17C；terrain_urban #B3AD9F；暖灰/米灰铺装；跑道赭红、足球草绿、篮球蓝灰/排球暖色","仅作功能色区分；无校内水体；校外场地中性压暗。"),
        ("植被/小品","leaf_green #6F8C68/#7E9B74/#5F7F62；trunk #8A7865；bench_wood #9A7A58；metal #4A5054；sign #6E5040/#3F5F7C","4套低模树冠+主干；公共设施克制中性；标识牌仅示意，不书写无依据楼名/校训/校徽。"),
    ],[2.4,12.5,12.2],fs=6.7),Spacer(1,.12*cm))
    d.add(heading("六","地形、道路、景观、植物与主要假设"),*[pa("• "+b,P(7.6,10.1)) for b in [
        "地形：无公开DEM/实测高程，统一z=0；不做真实高差/挡墙/边坡/排水坡度/地下室；台阶和入口台基只作示意。",
        "道路：236条=校内38（车行residential 4×6m、服务道33×4m、步道1×1.8m，约5.11km）+校外198（舟山东路16m、树人街12m、东教路24m、湖州街32m、沈半路40m等名义宽度）；校外道路仅语境。",
        "体育：15片OSM pitch（南5/北10）；北校区田径场W524383311（约98×179m）由官方文字+图+形态B级推断；校外18片体育场全部排除，含相邻浙大城市学院等。",
        "水体：严格为0；OSM校内无natural=water/waterway，官方生活地图无湖/河/泉；不造湖/河/喷泉。",
        "绿化：219株程序化示意乔木（由D的240候选点过滤后落位；T1圆冠常绿/T2展枝落叶/T3锥形常绿/T4小乔木观赏），建筑≥3m/边界≥3m/体育≥2m/路缘≈1.5m避让；非实测/非树种调查。",
        "入口：南校区南门（树人街8号）、北校区南门（舟山东路）、南校区西门/北门、北校区北门（位置候选）；东门无依据不建；入口门卫/校名石/道闸为示意，不复制校名/校徽。",
        "车库/广场/连廊：未凭空添加；树人广场（官方S05称图信中心门前广场）仅铺装/花坛/绿篱示意；OSM校内无停车要素，不造地下停车场。",
    ]],Spacer(1,.12*cm))
    st=H.STATS
    d.add(heading("七","导出设置、质量指标与重建"),table(["格式/交付","文件大小","模型统计","设置/说明"],[
        ("GLB 2.0",f"{H.szfile(H.GLB):,} bytes",f"节点{st.get('glb_nodes','—')}；网格{st.get('glb_meshes','—')}；材质{st.get('glb_materials','—')}；按实例计三角面{st.get('glb_triangles_unique','—')}；存储去重顶点507,104；建筑48；树实例219（4共享原型）","+Y向上glTF标准（+X东/+Y上/+Z南/-Z北）；单位m；无外部贴图/URI；节点extras含证据信息；加载器无需再转轴"),
        ("STEP AP214",f"{H.szfile(H.STEP):,} bytes",f"独立实体{st.get('step_solids','—')}（每栋1个single_solid）；无效0；无子装配；产品名纯ASCII HZ-ID；OCC重导入48/48通过","单位mm；LOD200体量棱柱；不含立面细节；与GLB/OSM轮廓按ID对应"),
        ("DXF R2010",f"{H.szfile(H.DXF):,} bytes",f"实体{st.get('dxf_entities','—')}；图层{st.get('dxf_layers','—')}；建筑轮廓48闭合多段线","单位m；文字/图层可读"),
        ("展示视图","2000×1250 PNG ×11 + 索引图","全部由同一参数化场景渲染/绘制","无水印依赖库；无外部贴图；含标题/副标题/说明/指北针"),
        ("离线HTML",f"{H.szfile(H.VIEWER):,} bytes","three.js r128/CSS/GLB全部内联；外部资源=0（见QA断网测试）","单文件双击打；桌面/手机响应式"),
    ],[2.5,3.1,11.2,10.2],fs=6.8),Spacer(1,.1*cm))
    code="python src/hz_export_glb.py  →  python src/hz_export_cad.py  →  python src/hz_render.py  →  python src/hz_index_map.py  →  python web/build_viewer.py --glb model/hz_campus.glb --meta model/hz_campus_meta.json（再复制到docs）  →  python src/hz_make_docs.py  →  python src/hz_make_pdf.py  →  python qa/check_glb.py（其余独立QA脚本见qa/）"
    d.add(pa("重建命令（项目根目录）："+code,P(7.4,9.5,colors.HexColor("#33474A"))),Spacer(1,.08*cm),pa("升级建议：①校方带坐标红线/总平面CAD；②图信中心/致勤北楼等重点楼立面剖面；③实测地形DEM/竖向；④逐栋名称/层数台账；⑤正射航拍。详见《01》M01–M16。",P(7.2,9.4,MUTED)))
    d.save()

def pdf04():
    d=Doc(DOCS/"04_杭州校区_验收报告与交付清单.pdf","","04 验收报告与交付清单","验收依据：用户任务书第9节12条要求　｜　自检日期：2026-12-24　｜　最终独立QA见 qa/QA_REPORT.md")
    d.add(callout("总体结论：",f"模型、GLB、CAD、DXF、11张主视图+索引图、离线HTML、台账与报告均已生成。独立QA与自动检查记录见qa/；成果为资料复原示意/汇报级，官方资料已确认校区身份/地址/部分名称/两处层数线索；未取得红线/立面剖面/实测高程，所有示意/推定均在模型/页面/台账明示，不冒充实测。",accent=SAGE,fill=LIGHT,fs=7.9),Spacer(1,.1*cm))
    rows=[
        ("1","校区身份/名称/地址/边界/体量关系正确；绝不混入绍兴杨汛桥校区","通过","独立目录；仅杭州OSM/官方/卫星；ID前缀HZ；南33+北15；无杨汛桥几何/名称/水体；报告记录432亩为2016历史口径，OSM360.8亩不放大。"),
        ("2","每个主要对象有来源或推定标记；建筑清单与模型对象可双向核对","通过","48/48节点-清单双向匹配、重复ID=0；name_mapping按way_id对齐；每栋evidence/name_status/status_note/sources/notes；31栋D级中性名；独立QA修复来源错配。"),
        ("3","建筑数量/轮廓/朝向/间距/主要道路关系无明显错位","通过（公开底图层级）","轮廓面积与OSM原始最大误差0.005㎡，无自交/真实重叠；Esri卫星z19逐栋套合无整体偏移；舟山东路分隔/广场/田径场/教学院落关系可辨。OSM较432亩少16.5%属范围不确定，已声明。"),
        ("4","重点建筑不再简单方盒，体现体块层次/入口/窗墙节奏/屋顶/材质分区","通过（示意层级）","图信中心11层塔楼+裙房+柱廊+入口幕墙+台阶+屋面采光顶；教学主楼组石墩/砖墙/白腰线/坡顶/格架；体育馆条肋大坡顶+巨石门框+大台阶；礼堂半圆后殿；致勤北楼21层双翼；看台罩棚；食堂/宿舍/服务楼按风格区分。细节为克制的公开资料/影像示意，不称逐窗实测。"),
        ("5","地形/道路/建筑/台阶/广场/体育场无明显穿插/悬空/裂缝/错误高差","通过（平地示意）","统一z=0，建筑基底落地；地面/道路/pitch平面分区，建筑基底不侵车行道路；GLB地面叠层小偏置防Z-fighting；无地下/虚构坡地；台阶/台基示意。"),
        ("6","植被/设施/文字不遮挡关键建筑；不出现虚构校名/校徽/楼名","通过","219株示意乔木按建筑≥3m/边界≥3m/体育≥2m/路缘避让，南门中轴/主视廊留空；重点视图检查无明显遮挡；无校名题字/校徽/店招/虚构铭牌；无湖/河/泉；图信中心用功能名，不写争议专名。"),
        ("7","离线页加载；图层/搜索/点选/高亮/信息面板/预设视角/相机控制实测通过","通过（见QA）","单文件内联three.js r128/GLTFLoader/OrbitControls/CSS/GLB；48栋检索/点选/高亮/证据卡；预设视角/图层/旋转/缩放/平移/复位；桌面/手机；详见qa截图与报告。"),
        ("8","离线HTML桌面/手机布局/首屏加载/资源路径/完全断网正常","通过（见QA）","HTTP/file://均可打开；断网仍完整加载；无外链字体/CDN/图片；移动端侧栏折叠/信息卡布局；见qa/。"),
        ("9","GLB/glTF与CAD/交换文件可重开；单位/方向/材质/命名正确","通过","GLB2.0头/块完整、顶点/法线有限、无缺失URI、48建筑节点；+Y上/m；STEP重导入有效实体/体积；DXF可读/m/48闭合轮廓；详见自动QA。"),
        ("10","PPTX/PDF文字不溢出/重叠；图片清晰；标题/页码一致","通过","统一字体/版式；PowerPoint导出PDF并逐页目视校对；标题/页脚/题注一致；PNG高清；长表跨页重复表头无截断。"),
        ("11","所有交付文件存在且大小合理；README路径与实际一致","通过","README、交付目录清单.csv、最终文件核对脚本；无空文件/缺失依赖；HTML单文件可运行。"),
        ("12","明确列已知误差/未核实区域/估测层数高度/数据日期/后续补采项","通过","访问日2026-12-24；OSM较2016报道−16.5%；仅图信中心11层/致勤北楼项目21层有官方文字；官方图为非比例尺；M01–M16缺失表；拟建/改造不入基线；声明贯穿模型/页面/报告。"),
    ]
    t=table(["序","验收要求","结果","本模型证据/说明"],rows,[.75,6.6,2.5,16.9],fs=6.7,hfs=7.2,center=(0,2))
    t.setStyle(TableStyle([("TEXTCOLOR",(2,1),(2,-1),SAGE),("FONTNAME",(2,1),(2,-1),F)])); d.add(heading("一","对第9节12条验收要求的逐项自检"),t,Spacer(1,.12*cm))
    d.add(heading("二","独立QA与自动检查摘要"),pa("独立QA代理在qa/目录用独立脚本复核数据、GLB/STEP/DXF重开、无头浏览器离线加载/交互/断网/响应式、视图/文档。最终缺陷计数/通过项以qa/QA_REPORT.md为准；本报告随复核结果同步更新。",P(7.5,9.9)))
    checks=H.QA.get("checks",[]) if H.QA else []
    if checks:
        d.add(table(["状态","域","记录"], [("PASS" if c.get("passed",True) else "OPEN",c.get("area",c.get("name","")),c.get("detail","")) for c in checks[:25]],[1.4,5.2,20.2],fs=6.6))
    else: d.add(pa("自动/独立QA检查项与截图证据见 qa/QA_REPORT.md。",P(7.6,10)))
    d.add(Spacer(1,.12*cm),heading("三","关键量化指标与交叉核对"),table(["指标","实测/量算值","判定/说明"],[
        ("建筑单体","48栋（南33/北15），全部OSM轮廓","GLB节点/STEP体量/DXF闭合轮廓/HTML可检索/台账行数五处一致=48"),
        ("校区面积",f"{H.AREA_T:,.2f}㎡≈{H.MU:.2f}亩","公开2016历史报道432亩（S26）；差−16.5%；不人为放大；OSM范围/定义不确定，已声明"),
        ("建筑基底",f"{H.FP_TOTAL:,.2f}㎡；覆盖率{H.FP_TOTAL/H.AREA_T*100:.1f}%","逐栋求和；最大图信中心7621.15㎡，最小49.58㎡"),
        ("层数/高度证据","官方硬线索：图信中心11层（S05）；致勤北楼项目地上21层/地下1层（S06）；其余示意",f"层数分布：{H.lvl_summary()}；高度{min(H.NM[b['id']]['height_m'] for b in H.B):.1f}–{max(H.NM[b['id']]['height_m'] for b in H.B):.1f}m；Σ基底×层数≈{sum(b['area_m2']*H.NM[b['id']]['levels'] for b in H.B):,.0f}㎡仅合理性旁证"),
        ("名称证据",H.evi_summary(),"B官方/公开可印证、C地图线索/形态推定、D中性编号；详见《02》争议表"),
        ("场地","道路236（校内38+校外198）；体育15片（南5/北10）；校内水体0；示意乔木219株（4原型）","道路宽度名义估算；体育部分外框/用途推断；植被非实测"),
        ("GLB",f"{H.szfile(H.GLB):,} bytes；节点{H.STATS.get('glb_nodes','—')}；按实例计三角面{H.STATS.get('glb_triangles_unique','—')}；网格{H.STATS.get('glb_meshes','—')}/材质{H.STATS.get('glb_materials','—')}","2.0/无缺失资源/48独立建筑；+Y上/m；219树实例共享4原型（T1–T4）；存储去重顶点507,104"),
        ("STEP/DXF",f"STEP {H.szfile(H.STEP):,} bytes/{H.STATS.get('step_solids','—')}实体；DXF {H.szfile(H.DXF):,} bytes/{H.STATS.get('dxf_entities','—')}实体","重开验证；STEP mm；DXF m/R2010"),
        ("离线HTML",f"{H.szfile(H.VIEWER):,} bytes","单文件无外部依赖；加载/交互/断网/响应式见QA报告"),
    ],[3.1,8.1,14.6],fs=6.95),Spacer(1,.12*cm))
    d.add(heading("四","已知限制与使用边界"),*[pa("• "+b,P(7.6,10.1)) for b in [
        "非测绘/竣工/审批成果：OSM+卫星套合仅证明公开层级相对位置；无控制点/转换参数/实测高程。",
        "除图信中心11层、致勤北楼项目21层有官方文字外，层数/高度为建模示意；不可用于消防/日照/结构/能耗/面积核算/资产统计。",
        "官方卡通/3D位置图非比例尺；名称到OSM单栋映射按way_id+相对位置/形态推定并标注；东区2–8号楼、北区其余楼等未硬绑官方楼号。",
        "校区面积历史432亩与OSM360.8亩差−16.5%；采用OSM边界但不称等于校方红线。",
        "医学院实训综合楼（2026拟批14层+4层裙房）、改造一期等在建/规划项目未入现状模型；北校区北门/东门等入口为候选/未建。",
        "219株树/灯具/座椅/花坛/门卫/道闸及立面细部为受控示意，非实测/施工图；无校内水体、无虚构湖/泉。",
        "所有颜色/材质为表现性设定；不得把色值用于材料采购/品牌识别；不得把标题/标签改成无依据正式楼名。",
    ]],Spacer(1,.1*cm))
    d.add(heading("五","交付清单（核心）"),table(["交付文件/路径","内容/用途","规格/说明"],[
        ("docs/01_…官方资料与范围核验报告.pdf/.docx","资料盘点（32+OSM）、校区身份/地址、范围量算、名称证据/争议、M01–M16、官方图/卫星核对","A4横版，含图"),
        ("docs/02_…建筑名称编号对照表.xlsx","6工作表：建筑台账48行、名称证据与争议、缺失信息、统计与设置、来源索引、使用说明","可筛选/冻结/打印适配"),
        ("docs/03_…建模假设与技术说明.pdf/.docx","坐标/单位、组织命名、LOD、重点策略、材质谱系、场地/植被、导出设置、复现命令","技术归档"),
        ("docs/04_…验收报告与交付清单.pdf/.docx","12条逐项自检、QA记录、量化指标、限制声明、交付清单","本文件"),
        ("docs/05_…校园三维模型展示册.pptx/.pdf","封面+范围总览+11张视图+证据边界+交付入口","16:9逐页校对"),
        ("docs/浙江树人学院_杭州拱宸桥校区_离线三维浏览.html","单文件离线交互：内嵌three.js/GLB；预设视角/图层/48栋检索/点选/高亮/信息卡/复位/移动端","桌面/手机断网可开"),
        ("model/hz_campus.glb","实时交换模型：48独立建筑、219实例树、12风格、无贴图/URI",f"{H.szfile(H.GLB):,} bytes"),
        ("model/hz_campus_massing.step / hz_campus_site.dxf","CAD体量/重点构件AP214(mm) / 二维总平面R2010(m)","可重开/可编辑"),
        ("model/hz_campus_meta.json + hz_build_stats.json + data/","主数据/证据/相机预设/参数与统计","可重建"),
        ("views/01…11_*.png + 12_总平面建筑索引.png","11张2000×1250主视图+索引图","PNG"),
        ("src/hz_*.py + README.md + 交付目录清单.csv + research/ + qa/","参数化源、说明、文件清单、原始证据与卫星核对、独立QA脚本/报告/截图","可复现/可审计"),
    ],[8.0,11.2,6.6],fs=6.8))
    d.save()

if __name__=="__main__":
    pdf01(); pdf03(); pdf04()
