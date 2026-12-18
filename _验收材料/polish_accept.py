# -*- coding: utf-8 -*-
from docx import Document
out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d = Document(out)
def set_para_text(p, text):
    runs=p.runs
    if runs:
        first=runs[0]
        for r in runs[1:]: r._element.getparent().remove(r._element)
        first.text=text
    else: p.add_run(text)
def replace(old,new):
    for p in d.paragraphs:
        if old in p.text:
            set_para_text(p,new); print('replaced:',old[:20]); return
    print('NOT FOUND', old[:30])
# remove TOC hints
for p in list(d.paragraphs):
    if p.text.strip() in ('右键此处 → 更新域 → 生成目录','提示：定稿后右键“更新域—更新整个目录”，页码方可同步。'):
        p._element.getparent().remove(p._element)
replace('4.1.1  填表方式','4.1.1  统计口径')
replace('4.2.2  填写要求','4.2.2  核验方法')
replace('● 汇总表一行一个需求，需求编号与需求报告编号一致，不得自行编号。','● 汇总表一行一个需求，需求编号与需求报告编号一致。')
replace('● 附件中的验收报告须按本模板 4.3 的六项内容编写，保证与正文口径一致。','● 附件验收报告按 4.3 的六项内容组织，与正文口径一致。')
replace('4.3 附件验收报告的编制要求','4.3 附件验收报告的内容要求')
replace('汇总只为核对总量，明细见第 4 章与 3.1 清单。合计须等于 4.1.4 批次汇总与 4.2.1 需求清单之和。','汇总只为核对总量，明细见第 4 章与 3.1 清单。合计等于 4.1.3 批次汇总与 4.2.1 需求清单之和。')
replace('定制采集与外部采集的数量少、单个体量大、责任重，不在正文逐项展开。正文只保留一张汇总表与一段总体结论；每个需求的详细验收情况另成单项《验收报告》，需求依据见对应的单项《采集需求报告》，附件清单见 4.2.3。','定制采集与外部采集的数量少、单个体量大、责任重，不在正文逐项展开。正文只保留一张汇总表与一段总体结论；每个需求的详细验收情况另成《数据集验收报告》，需求依据见对应的《数据集采集需求报告》，附件清单见 4.2.3。')
d.save(out)
print('done')
