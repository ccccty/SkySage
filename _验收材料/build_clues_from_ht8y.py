# -*- coding: utf-8 -*-
import os, re, copy, shutil
import openpyxl
from docx import Document
from docx.shared import Emu
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

SRC_XLSX = r"C:\Users\50357\Downloads\HT-8Y.xlsx"
TEMPLATE = r"D:\资产_产出\攻坚队\20261215_最终验收\模版\数据线索清单模板_V1.0.docx"
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_数据线索清单_V1.0.docx"
BACKUP_DIR = r"D:\work\天穹谋断\_验收材料\backup"
os.makedirs(BACKUP_DIR, exist_ok=True)
if os.path.exists(OUT):
    shutil.copyfile(OUT, os.path.join(BACKUP_DIR, "天穹谋断_数据线索清单_V1.0_旧版15条.docx"))

def clean(v):
    if v is None: return ""
    return re.sub(r"\s+", " ", str(v)).strip()

prof_map = {
"专题/军事理论与期刊": ("军事理论期刊、作战概念与战略研究论文", "跟踪军事思想与理论动向，支撑战略研判"),
"专题/军费与军贸数据": ("全球军费开支、军贸流向与军力统计数据", "支撑军费与军贸趋势分析"),
"专题/政策与立法": ("国防政策、法案、听证与战争权力立法记录", "跟踪政策与立法变化，支撑战略政策研究"),
"专题/数据与算法资源": ("公开数据集、算法与模型资源", "支撑目标检测模型训练与算法验证"),
"专题/智库研究": ("智库研究报告、战略评估与政策分析", "跟踪智库论证成果，支撑战略与装备发展研判"),
"专题/条令与出版物": ("作战条令、战术手册与军队出版物", "支撑作战理论与编制体制研究"),
"专题/科研与技术项目": ("科研项目、技术规划与成果信息", "跟踪前沿技术布局，支撑装备技术趋势预判"),
"专题/编制与战术研究": ("军队编制、战术运用与组织研究资料", "支撑编制体制与战术运用研究"),
"专题/试验与鉴定": ("武器装备作战试验与鉴定评估报告", "掌握装备实战效能与缺陷，支撑装备验证与采购研究"),
"专题/采办与预算": ("国防预算、采办项目与经费监管文件", "核查装备项目进度与成本，支撑采购风险分析"),
"军工企业/主承包商": ("军工主承包商产品、项目与公司动态", "跟踪军工企业产品线与项目进展"),
"军工企业/产业与市场情报": ("国防工业、产业链与市场分析资讯", "支撑国防工业与市场趋势研究"),
"军工企业/军贸与出口": ("军贸出口、订单与装备交付信息", "跟踪军贸动向与出口格局"),
"军机/军种官方": ("军种官方新闻、编制、基地与装备信息", "获取空中力量装备与部署动态"),
"军机/空中力量": ("军机型号、空中力量建设与作战运用报道", "支撑空中力量与装备发展研判"),
"地区局势/冲突事件数据": ("武装冲突事件、地点与伤亡统计数据", "支撑冲突态势与事件分析"),
"地区局势/冲突研判": ("地区冲突态势与作战研判报告", "跟踪冲突进程与战场态势"),
"地区局势/区域防务": ("区域国家防务动态、装备发展与安全政策", "支撑区域防务态势研究"),
"地区局势/台海": ("台海安全态势、防务动态与相关研究", "支撑台海方向态势研判"),
"地区局势/开源战损核查": ("装备损失开源统计与影像核查资料", "支撑战损评估与装备效能分析"),
"地区局势/通道与风险预警": ("海上与空中通道风险监控及预警信息", "支撑通道安全与风险预警"),
"实时态势/官方发布": ("官方新闻稿、政策声明、编制与行动公告", "获取权威官方信息，支撑实时态势跟踪"),
"实时态势/官方影像": ("国防部及军种图片、视频与行动影像资料", "支撑装备识别与多模态素材建设"),
"实时态势/通讯社": ("通讯社防务与军事新闻报道", "支撑实时态势跟踪"),
"实时态势/防务新闻": ("防务新闻、装备与部署动态报道", "支撑防务动态跟踪与情报平台语料建设"),
"实时态势/防务科技媒体": ("防务科技、信息化与装备发展报道", "跟踪防务科技与信息化装备动态"),
"武器动态/军火溯源": ("武器弹药溯源、转移与扩散调查资料", "支撑军火溯源与扩散研究"),
"武器动态/导弹与反导": ("导弹与反导系统、拦截弹及部署动态资料", "跟踪导弹攻防装备发展与部署进展"),
"武器动态/无人系统": ("无人机、巡飞弹等无人系统数据与动态", "支撑无人系统研究与目标检测模型训练"),
"武器动态/核力量": ("核力量结构、战略核装备与核政策资料", "支撑战略核力量与核政策研究"),
"武器动态/装备拆解与参数": ("装备拆解分析、技术参数与性能评估资料", "获取装备技术细节，支撑性能评估与参数研究"),
"武器动态/装备新闻": ("装备新闻、武器型号动态与防务工业报道", "跟踪装备发展与型号动态，支撑情报平台语料建设"),
"航天/产业新闻": ("航天产业、发射任务与卫星运营新闻", "跟踪航天产业与发射动态"),
"航天/军种官方": ("航天军种官方新闻、编制与装备信息", "跟踪太空力量建设与装备动态"),
"航天/太空政策与安全": ("太空政策、空间安全与外空治理研究资料", "跟踪国际太空规则与政策动态"),
"航天/学术与文献": ("航天学术论文、会议与技术文献", "支撑航天技术研究与文献检索"),
"航天/对地观测数据": ("光学、SAR、高光谱等对地观测数据与产品", "支撑目标变化检测与对地观测应用"),
"航天/气象与大气数据": ("气象、云图、大气与海洋遥感数据", "支撑气象反演与环境态势监测"),
"舰船/军种官方": ("海军官方新闻、编制与装备信息", "跟踪海上力量建设与部署"),
"舰船/海军新闻": ("海军舰艇、舰队部署与海战装备动态", "支撑海上力量与舰船装备研究"),
}

wb = openpyxl.load_workbook(SRC_XLSX, data_only=True)
ws = wb["数据总表"]
hdr = [c.value for c in ws[1]]
rows = [dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True) if any(v is not None for v in r[:13])]
print("input rows:", len(rows))

infer_custom = {"专题/数据与算法资源","航天/对地观测数据","航天/气象与大气数据","专题/军费与军贸数据","航天/学术与文献","地区局势/冲突事件数据","武器动态/装备拆解与参数"}
out_rows = []
missing_prof = set()
for i, x in enumerate(rows, 1):
    name = clean(x.get("数据名称"))
    url = clean(x.get("url"))
    if url and not url.startswith("http"):
        url = "https://" + url
    prof = clean(x.get("专业分类"))
    if prof not in prof_map:
        missing_prof.add(prof)
    default_content, default_use = prof_map.get(prof, ("", ""))
    content = clean(x.get("数据内容")) or default_content
    use = clean(x.get("使用场景/线索作用")) or default_use
    note = clean(x.get("备注"))
    if note and any(k in note for k in ("需要申请", "下载", "打不开", "官网各类文件")):
        content = content + "（" + note + "）"
    c1 = clean(x.get("一级分类")); c2 = clean(x.get("二级分类"))
    parts = []
    if c1 and c2: parts.append(c1 + "-" + c2)
    elif c1: parts.append(c1)
    if prof:
        part = prof.replace("/", "-")
        if part not in parts: parts.append(part)
    cls = "；".join(parts)
    raw_method = clean(x.get("采集方式"))
    if raw_method == "网页全采": method = "☑网页全采"
    elif raw_method == "定制采集": method = "☑定制采集"
    elif raw_method in ("单一文档/数据集", "外部采购"): method = "☑外部采集"
    elif not raw_method:
        method = "☑定制采集" if prof in infer_custom else "☑网页全采"
    else: method = "☑外部采集"
    submit = clean(x.get("提交人"))
    if submit == "原本已有": submit = "原有清单"
    elif not submit: submit = "数据攻坚队"
    out_rows.append([str(i), "XS-2026-%03d" % i, name, url, content, use, cls, method, submit])

print("missing prof map:", missing_prof)
print("rows out:", len(out_rows))
print("sample:", out_rows[0])
print("sample15:", out_rows[14])

# 载入模板并填充
shutil.copyfile(TEMPLATE, OUT)
d = Document(OUT)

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
    set_para_text(p, str(text).replace("\n", " "))
    return cell

# 抬头
for p in d.paragraphs:
    if p.text.strip().startswith("填写人："):
        set_para_text(p, "填写人：崔天一　　校对人：质量验收组　　填报日期：2026年12月16日")
        break

t = d.tables[0]
tbl = t._tbl
trs = list(t.rows)
src_tr = copy.deepcopy(trs[1]._tr)
for r in trs[1:]:
    tbl.remove(r._tr)
for vals in out_rows:
    new_tr = copy.deepcopy(src_tr)
    tbl.append(new_tr)
    row = t.rows[-1]
    for i, v in enumerate(vals):
        cell_set(row.cells[i], v)

# 列宽
widths = [350000, 720000, 1300000, 1400000, 1800000, 1250000, 1350000, 700000, 550000]
t.autofit = False
for i, w in enumerate(widths):
    t.columns[i].width = Emu(w)
for row in t.rows:
    for i, c in enumerate(row.cells):
        c.width = Emu(widths[i])

# 行不跨页 / 表头重复
for ri, row in enumerate(t.rows):
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn('w:cantSplit')) is None:
        trPr.append(OxmlElement('w:cantSplit'))
trPr = t.rows[0]._tr.get_or_add_trPr()
if trPr.find(qn('w:tblHeader')) is None:
    trPr.append(OxmlElement('w:tblHeader'))

cp = d.core_properties
cp.title = "天穹谋断数据线索清单（V1.0）"
cp.subject = "数据攻坚队 HT-8Y 数据线索清单"
cp.author = "崔天一"
cp.last_modified_by = "崔天一"
d.save(OUT)
print("saved", OUT)

# 验证
d2 = Document(OUT)
print("table rows:", len(d2.tables[0].rows))
print("header:", [c.text for c in d2.tables[0].rows[0].cells])
for ri in (1, 2, 15, 105):
    print(ri, [c.text[:60] for c in d2.tables[0].rows[ri].cells])
