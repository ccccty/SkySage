# -*- coding: utf-8 -*-
import os, copy, shutil
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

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
    for r in trs[1:]:
        tbl.remove(r._tr)
    for vals in rows:
        new_tr = copy.deepcopy(src)
        tbl.append(new_tr)
        row = table.rows[-1]
        for i, v in enumerate(vals):
            cell_set(row.cells[i], v)

def find_p(doc, pred):
    for p in doc.paragraphs:
        if pred(p.text.strip()):
            return p
    return None

def replace_p(doc, old_sub, new_text):
    p = find_p(doc, lambda t: old_sub in t)
    if p is None:
        print("WARN not found:", old_sub)
        return None
    set_para_text(p, new_text)
    return p

def remove_p(p):
    if p is not None:
        p._element.getparent().remove(p._element)

def enable_update_fields(doc):
    settings = doc.settings.element
    if settings.find(qn('w:updateFields')) is None:
        el = OxmlElement('w:updateFields')
        el.set(qn('w:val'), 'true')
        settings.append(el)

src = os.path.join(BASE, "领域子库数据集验收报告模板_V1.4.1.docx")
out = os.path.join(OUT, "天穹谋断_领域子库数据集验收报告_V1.4.1.docx")
shutil.copyfile(src, out)
d = Document(out)

# 先捕获表格引用（后续会删除示例表导致索引变化）
t0 = d.tables[0]
t31 = d.tables[3]
t41 = d.tables[4]
t_example = d.tables[5]
t43 = d.tables[6]
t44 = d.tables[7]
t45 = d.tables[8]
t_req = d.tables[9]
t51 = d.tables[10]
t52 = d.tables[11]

# 封面
replace_p(d, "{{XX 领域}}语料库", "防务情报与装备知识语料库")
replace_p(d, "依据《语料库中队详细设计报告》编制", "依据《防务情报与装备知识语料库详细设计报告》编制")
cell_set(t0.rows[0].cells[1], "防务情报与装备知识语料库")
cell_set(t0.rows[1].cells[1], "防务情报与装备知识语料库全部 10 个数据集")
cell_set(t0.rows[2].cells[1], "天穹谋断项目组 / 质量验收组")
cell_set(t0.rows[3].cells[1], " 2026 年 12 月")

# 页眉
for s in d.sections:
    for hp in s.header.paragraphs:
        if "语料库数据集验收报告" in hp.text or "{{XX" in hp.text:
            done = False
            for r in hp.runs:
                if "{{XX 领域}}语料库" in r.text:
                    r.text = r.text.replace("{{XX 领域}}语料库", "防务情报与装备知识语料库")
                    done = True
            if not done and "{{XX" in hp.text:
                set_para_text(hp, hp.text.replace("{{XX 领域}}语料库", "防务情报与装备知识语料库"))

# 第1章
replace_p(d, "本报告验收 {{XX 领域}}语料库全部 {{X}} 个数据集",
    "本报告验收防务情报与装备知识语料库全部 10 个数据集，存储于天穹谋断平台数据仓库（runtime/platform.sqlite3，83.9 MB）及产物目录（runtime/files、data/weapon-models、破甲），归档路径为 D:\\work\\天穹谋断，验收时段为 2026 年 12 月 11 日至 2026 年 12 月 15 日。数据集按获取方式分为网页全采、定制采集、外部采集三类，清单见 3.1。")
replace_p(d, "● 《语料库中队详细设计报告》。", "● 《防务情报与装备知识语料库详细设计报告》。")
replace_p(d, "● 各语料库的数据线索清单。", "● 《天穹谋断数据线索清单》（V1.0）。")

# 2 四性与尾差
replace_p(d, "本报告所称四性：", "本报告所称四性：准确性指文件内容与数据集说明、源站或需求报告一致；可用性指文件可正常打开与解析；完整性指清单内文件无缺失、无零字节、无损坏；一致性指声明规模与实测规模相符、统计自洽。本子库的容量尾差口径为：声明容量与实测容量差异不超过 0.5%，且可由四舍五入或单位换算解释；文件数差异为 0。")
for p in [p for p in d.paragraphs if p.text.strip().startswith("【填写说明】")]:
    remove_p(p)

# 3.1
rows31 = [
 ["1","en-web-001","防务情报·实时态势与军情动态语料","网页全采","3,812","0.003 GB","4.1.2","通过"],
 ["2","en-web-002","防务情报·航展与专题语料","网页全采","1,269","0.003 GB","4.1.2","通过"],
 ["3","en-web-003","防务情报·社媒与地区局势语料","网页全采","1,160","0.001 GB","4.1.2","通过"],
 ["4","en-web-004","防务情报·舰船武器动态与军机语料","网页全采","357","0.001 GB","4.1.2","通过"],
 ["5","en-web-005","太空态势与防护专题语料","定制采集","2,687","0.002 GB","4.2.1","通过"],
 ["6","en-web-006","太空专题研判与精选研报","定制采集","251","0.002 GB","4.2.1","通过"],
 ["7","en-web-007","武器装备型号与参数库","外部采集","3,669","0.001 GB","4.2.1","通过"],
 ["8","en-web-008","武器装备公开文献与动态库","外部采集","11,498","0.006 GB","4.2.1","通过"],
 ["9","en-web-009","武器装备三维模型库","外部采集","396","0.870 GB","4.2.1","通过"],
 ["10","en-web-010","空空领域三模态仿真数据集","定制采集","1,612","1.554 GB","4.2.1","通过"],
 ["—","合计","10 个数据集","—","26,711","2.44 GB","—","—"],
]
rebuild_rows_keep_header(t31, rows31)

# 4.1.1 口径
replace_p(d, "一行一条线索，线索编号与《数据线索台账》一致", "● 一行一条线索，线索编号与《数据线索清单》一致；同一线索含多个栏目的合并为一行，在“站点 / 栏目”列写明采集范围。本子库以结构化记录为统计单元，1 条记录计 1 个文件，容量按记录内容 UTF-8 字节统计。")
replace_p(d, "实测规模按该线索对应的存储目录全量统计", "● 实测规模按该线索对应数据集全量统计，不按压缩包个数估算。")

# 4.1.2 批次表
replace_p(d, "4.1.2  批次验收表（模板）", "4.1.2  批次 B-001 网页全采验收表")
replace_p(d, "表 4-1  网页全采批次验收表", "表 4-1  批次 B-001 网页全采验收表")
rows41 = [
 ["1","L-001","en-web-001","实时态势 / 检索线索 / 未归类 / 非太空航天","2026-11-18 至 2026-12-11","3,812 / 3.28 MB","一致","通过"],
 ["2","L-002","en-web-002","航展 / 专题","2026-11-18 至 2026-12-11","1,269 / 3.20 MB","一致","通过"],
 ["3","L-003","en-web-003","社媒 / 地区局势","2026-11-18 至 2026-12-11","1,160 / 0.79 MB","一致","通过"],
 ["4","L-004","en-web-004","舰船 / 武器动态 / 军机","2026-11-18 至 2026-12-11","357 / 0.69 MB","一致","通过"],
 ["—","合计","—","4 个栏目组 / 665 个在库信源","—","6,598 / 7.96 MB","—","通过"],
]
rebuild_rows_keep_header(t41, rows41)

# 删除示例节
example_heading = find_p(d, lambda t: t.startswith("4.1.3") and "示例" in t)
example_caption = find_p(d, lambda t: t.startswith("表 4-2"))
example_note = find_p(d, lambda t: "示例中 L-003" in t)
for el in [example_heading, example_caption, t_example, example_note]:
    if el is None: continue
    e = el._element if hasattr(el, "_element") else el._tbl
    e.getparent().remove(e)

# 4.1.4 -> 4.1.3
replace_p(d, "4.1.4  批次汇总", "4.1.3  批次汇总")
replace_p(d, "表 4-3  网页全采批次汇总", "表 4-2  网页全采批次汇总")
rebuild_rows_keep_header(t43, [
 ["B-001","4","665","6,598","0.008 GB","通过"],
 ["合计","4","665","6,598","0.008 GB","—"],
])

# 4.2.1
replace_p(d, "表 4-4  定制采集与外部采集验收汇总", "表 4-3  定制采集与外部采集验收汇总")
rebuild_rows_keep_header(t44, [
 ["1","R-2026-001","en-web-005","太空态势与防护专题语料","定制采集","2,687 个 / 0.002 GB","文件数、容量、目录结构均与需求一致，无缺失与损坏","四性通过","附件 1、2"],
 ["2","R-2026-002","en-web-006","太空专题研判与精选研报","定制采集","251 个 / 0.002 GB","文件数、容量、主题与证据引用一致，无缺失与损坏","四性通过","附件 3、4"],
 ["3","R-2026-003","en-web-007","武器装备型号与参数库","外部采集","3,669 个 / 0.001 GB","文件数、容量、分类与参数条目一致，无缺失与损坏","四性通过","附件 5、6"],
 ["4","R-2026-004","en-web-008","武器装备公开文献与动态库","外部采集","11,498 个 / 0.006 GB","文件数、容量、来源与标签一致，无缺失与损坏","四性通过","附件 7、8"],
 ["5","R-2026-005","en-web-009","武器装备三维模型库","外部采集","396 个 / 0.870 GB","模型与署名清单齐全，GLB 可读取，无缺失与损坏","四性通过","附件 9、10"],
 ["6","R-2026-006","en-web-010","空空领域三模态仿真数据集","定制采集","1,612 个 / 1.554 GB","文件数、容量、模态与标注构成一致，质检通过","四性通过","附件 11、12"],
 ["—","合计","6 个需求","—","—","20,113 个 / 2.435 GB","—","—","—"],
])
replace_p(d, "验收结论：本子库定制采集 {{X}} 个需求", "验收结论：本子库定制采集 3 个需求、外部采集 3 个需求，交付规模合计 20,113 个文件、2.435 GB。经逐项核验，各需求的文件总数、容量、目录结构与格式构成均与需求报告所述要求一致，清单比对无缺失、无多余，抽样文件可正常打开与解析，准确性、可用性、完整性、一致性均验收通过；未发现影响验收结论的问题。")

# 4.2.3 附件清单
replace_p(d, "表 4-5  随报告报送的附件清单", "表 4-4  随报告报送的附件清单")
req_names = [
 ("R-2026-001","太空态势与防护专题语料"),
 ("R-2026-002","太空专题研判与精选研报"),
 ("R-2026-003","武器装备型号与参数库"),
 ("R-2026-004","武器装备公开文献与动态库"),
 ("R-2026-005","武器装备三维模型库"),
 ("R-2026-006","空空领域三模态仿真数据集"),
]
rows45 = []
n = 1
for rid, name in req_names:
    rows45.append([f"附件 {n}", f"《{name}采集需求报告》", rid, "另册", "含需求范围、字段、量级与验收标准"]); n += 1
    rows45.append([f"附件 {n}", f"《{name}验收报告》", rid, "另册", "六项内容齐全，附统计表与截图"]); n += 1
rebuild_rows_keep_header(t45, rows45)

replace_p(d, "表 4-6  附件验收报告的内容要求", "表 4-5  附件验收报告的内容要求")
replace_p(d, "附件验收报告的统计口径须与本报告第 3 章、第 5 章一致", "附件验收报告的统计口径须与本报告第 3 章、第 5 章一致：同一数据集的文件数、容量只能有一个值；附件中如有与本报告不一致的数字，以本报告为准并说明原因。")

# 5.1
rebuild_rows_keep_header(t51, [
 ["网页全采","批次","1 批","6,598","0.008 GB","1 / 0 / 0"],
 ["定制采集","需求","3 个","4,550","1.558 GB","3 / 0 / 0"],
 ["外部采集","需求","3 个","15,563","0.877 GB","3 / 0 / 0"],
 ["合计","—","7 个单元","26,711","2.44 GB","7 / 0 / 0"],
])
replace_p(d, "网页全采以批次为单元统计，不按线索展开", "网页全采以批次为单元统计，线索级明细见 4.1.2 与《数据线索清单》。")
replace_p(d, "线索级明细见 4.1.3 与线索台账", "线索级明细见 4.1.2 与《数据线索清单》。")

# 5.2
rebuild_rows_keep_header(t52, [
 ["1","B-001 / 境外部分 RSS 源","境外部分 RSS 源不可达，个别线索源零条目","局部源覆盖不足","改用 Google News 镜像与 DeepSeek 检索通道补采，按线索全量复核","2026-12-08","已闭环"],
 ["2","R-2026-006","仿真数据为合成域产物，真实域验证未运行","结论仅适用于管线验证与算法联调","在数据卡与任务产物中标注合成边界，不用于真实域性能结论","2026-12-11","已说明"],
 ["3","无","—","—","—","—","—"],
])

# 6 结论
replace_p(d, "{{XX 领域}}语料库本次交付 {{X}} 个数据集",
    "防务情报与装备知识语料库本次交付 10 个数据集，其中网页全采 1 批、4 条线索，定制采集 3 个需求，外部采集 3 个需求；文件总数 26,711 个，总容量 2.44 GB，覆盖 JSON、CSV、GLB、PNG、NPZ、NPY、MD 共 7 类扩展名。")
replace_p(d, "验收结论：本子库 {{X}} 个数据集的准确性、可用性、完整性、一致性均验收通过",
    "验收结论：本子库 10 个数据集的准确性、可用性、完整性、一致性均验收通过，同意接收并转入解析、清洗与入库流程；遗留事项按 5.2 闭环。")

enable_update_fields(d)
d.save(out)
print("saved", out)
d2 = Document(out)
alltext = "\n".join([p.text for p in d2.paragraphs] + [c.text for t in d2.tables for row in t.rows for c in row.cells])
import re
print("remaining placeholders:", re.findall(r"\{\{[^}]*\}\}", alltext)[:10], "XX count", alltext.count("XX"))
print("tables:", len(d2.tables))
for i,t in enumerate(d2.tables):
    print(i, len(t.rows), len(t.columns), t.rows[0].cells[0].text[:20])
print('paras sample:')
for p in d2.paragraphs:
    if p.text.strip().startswith(('4.1.3','4.1.2','4.2.1','4.2.3','表 4','验收结论')) or '{{' in p.text:
        print('  ', p.text[:100])
