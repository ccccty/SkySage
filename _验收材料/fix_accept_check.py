# -*- coding: utf-8 -*-
import os, re
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d = Document(out)
def set_para_text(p, text):
    runs=p.runs
    if runs:
        first=runs[0]
        for r in runs[1:]: r._element.getparent().remove(r._element)
        first.text=text
    else: p.add_run(text)
for p in d.paragraphs:
    t=p.text
    if "{{数据集名称}}" in t:
        set_para_text(p, "定制采集与外部采集的数量少、单个体量大、责任重，不在正文逐项展开。正文只保留一张汇总表与一段总体结论；每个需求的详细验收情况另成单项《验收报告》，需求依据见对应的单项《采集需求报告》，附件清单见 4.2.3。")
# 列出全部文本性段落检查
d.save(out)
d2=Document(out)
for i,p in enumerate(d2.paragraphs):
    tx=p.text.strip()
    if tx:
        print(i, '['+p.style.name+']', tx[:140])
