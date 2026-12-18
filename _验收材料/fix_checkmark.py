# -*- coding: utf-8 -*-
from docx import Document
p = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_数据线索清单_V1.0.docx"
d = Document(p)
n=0
for t in d.tables:
    for row in t.rows:
        for c in row.cells:
            for para in c.paragraphs:
                for r in para.runs:
                    if "☑" in r.text:
                        r.text = r.text.replace("☑", "√"); n+=1
d.save(p)
print("replaced", n)
d2=Document(p)
print("rows", len(d2.tables[0].rows))
for ri in (1, 15, 105):
    print(ri, [c.text for c in d2.tables[0].rows[ri].cells][7:9])
