# -*- coding: utf-8 -*-
import copy, re
from docx import Document
from docx.shared import Cm
from docx.table import _Cell
from docx.oxml.ns import qn

out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_软件测试报告_V0.9.9.docx"
d = Document(out)

def set_para_text(p, text):
    if p.runs:
        fr=p.runs[0]
        for r in p.runs[1:]: r._element.getparent().remove(r._element)
        fr.text=text
    else:
        p.add_run(text)

# 记录各级样式标题的 numPr 模板
tmpl = {}
for p in d.paragraphs:
    if p.style.name.startswith('Heading'):
        lvl = p.style.name
        if lvl not in tmpl and p._p.pPr is not None and p._p.pPr.numPr is not None:
            tmpl[lvl] = copy.deepcopy(p._p.pPr.numPr)

print('numPr templates:', list(tmpl.keys()))

# 修正所有标题：去掉手写编号，补齐 numPr
for p in d.paragraphs:
    if not p.style.name.startswith('Heading'):
        continue
    txt = p.text.strip()
    txt2 = re.sub(r'^\d+(?:\.\d+)*\s+', '', txt)
    # 只对原有的“首页”替换过，其余保留
    if txt2 != txt or p._p.pPr is None or p._p.pPr.numPr is None:
        if p._p.pPr is None:
            p._p.get_or_add_pPr()
        if p._p.pPr.numPr is None and p.style.name in tmpl:
            p._p.pPr.insert(0, copy.deepcopy(tmpl[p.style.name]))
        if txt2 != txt:
            set_para_text(p, txt2)
            print('heading:', repr(txt), '->', repr(txt2))

# 调整表格列宽
def set_widths(table, widths):
    assert len(widths) == len(table.columns), (len(widths), len(table.columns))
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

tcount = len(d.tables)
print('tables', tcount)
width_map = {
 0: [5.0, 7.0],
 1: [4.2, 10.45],
 2: [4.2, 3.6, 4.2, 2.65],
 3: [3.0, 4.3, 4.4, 2.95],
 4: [1.2, 3.2, 1.8, 8.45],
 5: [1.0, 2.4, 1.6, 1.6, 1.6, 1.7, 1.7, 3.05],
 6: [1.0, 2.4, 1.7, 3.4, 6.15],
 7: [1.2, 10.0, 3.45],
}
for i,t in enumerate(d.tables):
    ncol = len(t.columns)
    if i in width_map:
        set_widths(t, width_map[i])
    elif i == tcount-1:
        set_widths(t, [1.2, 5.7, 3.3, 4.45])
    elif ncol == 3:
        set_widths(t, [1.2, 10.0, 3.45])
    elif ncol == 2:
        set_widths(t, [5.0, 9.65])
    elif ncol == 4:
        set_widths(t, [1.2, 4.8, 4.3, 4.35])
    else:
        print('unhandled table', i, ncol)

d.save(out)
print('done')
