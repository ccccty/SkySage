# -*- coding: utf-8 -*-
from docx import Document
from docx.shared import Emu
p = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_数据线索清单_V1.0.docx"
d = Document(p)
t = d.tables[0]
widths = [350000, 720000, 1300000, 1400000, 1500000, 1250000, 1350000, 700000, 850000]
t.autofit = False
for i,w in enumerate(widths):
    t.columns[i].width = Emu(w)
for row in t.rows:
    for i,c in enumerate(row.cells):
        c.width = Emu(widths[i])
d.save(p)
print("widths updated")
