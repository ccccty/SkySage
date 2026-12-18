# -*- coding: utf-8 -*-
import copy
from docx import Document
from docx.shared import Cm
from docx.table import _Cell
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_软件测试报告_V0.9.9.docx"
d = Document(out)

def set_widths(table, widths):
    table.autofit = False
    for j,w in enumerate(widths):
        table.columns[j].width = Cm(w)
    for row in table.rows:
        idx = 0
        for tc in row._tr.tc_lst:
            span = tc.grid_span or 1
            w = sum(widths[idx:idx+span])
            _Cell(tc, table).width = Cm(w)
            idx += span

for i,w in {4:[1.3,3.0,1.6,8.75], 5:[1.3,2.2,1.6,1.6,1.6,1.7,1.7,2.95], 6:[1.3,2.4,1.7,3.4,5.85]}.items():
    set_widths(d.tables[i], w)

# 所有表格行禁止跨页拆分；表头行重复
for ti,t in enumerate(d.tables):
    for ri,row in enumerate(t.rows):
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn('w:cantSplit')) is None:
            trPr.append(OxmlElement('w:cantSplit'))
    if ti in (4,5,6,len(d.tables)-1):
        trPr = t.rows[0]._tr.get_or_add_trPr()
        if trPr.find(qn('w:tblHeader')) is None:
            trPr.append(OxmlElement('w:tblHeader'))

# 选中首页目录项文字同步（缓存域结果，Word 打开后会按 updateFields 重建）
for p in d.paragraphs:
    if p.style.name.startswith('toc') and '3.3.1' in p.text:
        for r in p.runs:
            if '首页' in r.text:
                r.text = r.text.replace('首页','门户首页与平台流程')

d.save(out)
print('patched')
