# -*- coding: utf-8 -*-
import os, copy, shutil
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

BASE = r"D:\资产_产出\攻坚队\20261215_最终验收\模版"
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
os.makedirs(OUT, exist_ok=True)

def set_para_text(p, text):
    runs = p.runs
    if runs:
        first = runs[0]
        for r in runs[1:]:
            r._element.getparent().remove(r._element)
        first.text = text
    else:
        p.add_run(text)
    return p

def cell_set(cell, text):
    paras = cell.paragraphs
    p = paras[0]
    for extra in paras[1:]:
        extra._element.getparent().remove(extra._element)
    lines = str(text).split("\n")
    set_para_text(p, lines[0])
    for line in lines[1:]:
        np = cell.add_paragraph()
        if p._p.pPr is not None:
            np._p.insert(0, copy.deepcopy(p._p.pPr))
        nr = np.add_run(line)
        if p.runs and p.runs[0]._element.rPr is not None:
            nr._element.insert(0, copy.deepcopy(p.runs[0]._element.rPr))
    return cell

def rebuild_rows_keep_header(table, rows, template_row_idx=1):
    tbl = table._tbl
    trs = list(table.rows)
    src = copy.deepcopy(trs[template_row_idx]._tr)
    # remove all rows after header
    for r in trs[1:]:
        tbl.remove(r._tr)
    for vals in rows:
        new_tr = copy.deepcopy(src)
        tbl.append(new_tr)
        row = table.rows[-1]
        for i, v in enumerate(vals):
            cell_set(row.cells[i], v)

# ============ 1. 数据线索清单 ============
src1 = os.path.join(BASE, "数据线索清单模板_V1.0.docx")
out1 = os.path.join(OUT, "天穹谋断_数据线索清单_V1.0.docx")
shutil.copyfile(src1, out1)
d = Document(out1)

# 抬头
p = d.paragraphs[1]
set_para_text(p, "填写人：天穹谋断项目组　　校对人：质量验收组　　填报日期：2026年12月15日")

HEAD = ["序号","线索编号","数据线索名称","数据来源（网址/机构）","数据内容","用途","数据分类体系（一级-二级，多选）","采集方式","提交人"]
rows = [
 ["1","XS-2026-001","美国防务媒体 RSS 集群",
  "Defense News、Defense One、Military Times、Breaking Defense、The War Zone、Naval News、USNI News、Air & Space Forces、C4ISRNET、DefenseScoop、Aviation Week 等",
  "军事动态、装备发展、军贸采购、演习部署、政策预算等公开资讯，以 RSS 摘要与正文抓取入库",
  "防务情报领域语料库（实时态势）",
  "军事领域-装备与武器系统；军事领域-政策与预算；冲突与作战-打击与交火",
  "☑网页全采　□定制采集　□外部采集","情报组"],
 ["2","XS-2026-002","美国防部与战区司令部官方发布",
  "defense.gov、CENTCOM、INDOPACOM、ACC、AMC、CPF、美国空军与海军等官方站点",
  "官方新闻稿、演训通报、政策声明与部队动态",
  "防务情报领域语料库（官方信源）",
  "军事领域-演习与部署；军事领域-战略与核力量；军事领域-政策与预算",
  "☑网页全采　□定制采集　□外部采集","情报组"],
 ["3","XS-2026-003","欧亚防务媒体与军工动态源",
  "VPK（俄罗斯军工）、Russian Forces、Defence Blog、Army Technology、AeroTime、Oryx 等",
  "俄乌冲突、欧洲军工产能、装备损失统计、军贸与制裁等公开报道",
  "防务情报领域语料库（地区局势与冲突）",
  "冲突与作战-打击与交火；军事领域-军贸与国防工业；军事领域-装备与武器系统",
  "☑网页全采　□定制采集　□外部采集","情报组"],
 ["4","XS-2026-004","中文军事媒体与官方账号",
  "人民网、新华网军情、中新网、环球时报、中国航天报、国家航天局、中国载人航天工程官网等",
  "中文防务新闻、航天发射与在轨动态、装备公开报道",
  "防务情报领域语料库（中文语料）",
  "航天领域-发射与在轨；军事领域-装备与武器系统；综合情报-其他",
  "☑网页全采　□定制采集　□外部采集","情报组"],
 ["5","XS-2026-005","Google News 镜像补充源",
  "news.google.com/rss/search?q=site:<域名>（在库 520 条查询串）",
  "对被 WAF 或网络阻断的官方站、垂类媒体做检索镜像采集，补足直连不可达的站点",
  "防务情报领域语料库（补充采集）",
  "军事领域-综合军事；航天领域-太空态势；综合情报-其他",
  "☑网页全采　□定制采集　□外部采集","情报组"],
 ["6","XS-2026-006","导弹防御与防空反导公开文献",
  "CSIS Missile Threat、Missile Defense Advocacy、Physics Today、Comparative Strategy 等 2,335 个来源",
  "8,289 篇英/中/俄文文献（1957–2025），含摘要、分类、机构、国家与装备标签，12 个一级类、241 个节点",
  "反导反无与武器装备知识库",
  "反导反无-预警与探测；反导反无-拦截武器；装备-导弹武器",
  "□网页全采　□定制采集　☑外部采集","装备组"],
 ["7","XS-2026-007","武器装备型号与参数库",
  "公开资料、CSIS Missile Threat、各国国防部与制造商公开信息（平台抽取与校核）",
  "1,068 个型号档案（48 国、20 类）、2,040 条型号参数、58 个部件、262 条部件参数、241 个分类节点",
  "武器装备知识库 / 武器型号库",
  "装备-导弹武器；装备-主战装备；装备-航空装备",
  "□网页全采　□定制采集　☑外部采集","装备组"],
 ["8","XS-2026-008","武器装备三维模型库",
  "Sketchfab 等公开模型库（CC 署名，来源与作者见署名清单）",
  "392 个 GLB 模型（934 MB）与 4 份署名清单，覆盖导弹、战机、装甲车辆、舰艇等",
  "武器型号三维展示 / 多模态素材",
  "装备-导弹武器；装备-主战装备；装备-航空装备",
  "□网页全采　□定制采集　☑外部采集","装备组"],
 ["9","XS-2026-009","武器装备页面与新闻库",
  "missilethreat.csis.org、各国防务媒体与 Google News 等 222 个来源",
  "2,802 个网页（正文/栏目页）与 407 条装备新闻，含国别、平台、射程段、主题标签",
  "武器装备知识库 / 装备动态",
  "装备-导弹武器；军事领域-装备与武器系统",
  "☑网页全采　□定制采集　□外部采集","装备组"],
 ["10","XS-2026-010","太空态势与防护专题语料",
  "ESA、CNES、LeoLabs、Umbra、Space Foundation、SpaceWatch Global、C4ISRNET Space 等 64 个航天信源，以及 DeepSeek 检索 212 条查询",
  "2,687 条太空域语料；按 SSA/SPT/CSW/ENB/POL 五域、18 个二级、47 个三级节点打标，含中文标题与摘要",
  "太空态势与防护专题语料库",
  "太空态势-态势感知；太空态势-防护；太空态势-对抗与威胁；太空态势-使能支撑；太空态势-政策与产业",
  "□网页全采　☑定制采集　□外部采集","太空组"],
 ["11","XS-2026-011","太空专题研判与精选研报",
  "天穹谋断平台依据太空语料与证据链生成，12 个固定专题（SP-T01～SP-T12）",
  "251 个研报版本、22 个主题，含正文、证据引用与精选研报",
  "研报中心 / 情报研判",
  "太空态势-态势感知；太空态势-政策与产业；综合情报-其他",
  "□网页全采　☑定制采集　□外部采集","太空组"],
 ["12","XS-2026-012","多模态仿真数据集（空空三模态）",
  "天穹谋断平台仿真引擎 simkit，场景 sk3_high_air2air，种子 20261124",
  "100 帧可见光/红外/雷达三模态，1,612 个文件（PNG/JSON/NPZ/NPY/MD），1.67 GB，含标注、数据卡与 SHA256",
  "多模态仿真数据集 / 算法训练与管线验证",
  "仿真-多模态；仿真-空空场景",
  "□网页全采　☑定制采集　□外部采集","仿真组"],
 ["13","XS-2026-013","七部快速飞行器数据库",
  "装备公开文献（8,289 条）与平台抽取的分类树、型号、参数（七部）",
  "_fvdb.json 9.82 MB（12 个一级节点、241 个节点、8,289 条文献、407 条新闻、2,804 条词条）与 HTML 查询系统 3.93 MB",
  "快速飞行器数据库查询系统 / 知识库增强",
  "装备-导弹武器；装备-航空装备；工程-推进与能源",
  "□网页全采　□定制采集　☑外部采集","装备组"],
 ["14","XS-2026-014","科研知识库灌库清单（QY 图文完整）",
  "知识库服务 10.140.84.67:8091；S3 ht-process/sciverse-corpus/QY/20261016（21,507 篇、47.4 万条图注）",
  "21,507 篇文献的题录、正文路径、图表与图注路径、摘要路径清单 qy_ingest_list.tsv（16.3 MB）",
  "科研知识库检索 / 知识库测评集底库",
  "知识库-科研文献；知识库-图文语料",
  "□网页全采　□定制采集　☑外部采集","知识库组"],
 ["15","XS-2026-015","天穹谋断平台运行数据",
  "平台本地库 runtime/platform.sqlite3（83.9 MB）：documents / document_versions / evidence / manuscripts / artifacts 等",
  "7,064 份文档、9,286 个版本、81 条证据、256 份稿件、290 个产物，以及项目与任务记录",
  "平台运行底库 / 统一数据中心",
  "平台-运行数据；综合情报-其他",
  "□网页全采　☑定制采集　□外部采集","平台组"],
]
t = d.tables[0]
rebuild_rows_keep_header(t, rows)

d.save(out1)
print("saved", out1)
# verify
d2 = Document(out1)
print("table rows", len(d2.tables[0].rows), "first data row:", [c.text[:20] for c in d2.tables[0].rows[1].cells])
