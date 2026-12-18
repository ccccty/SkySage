# -*- coding: utf-8 -*-
import os, zipfile
from docx import Document
base = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
# 名称核对
d=Document(os.path.join(base,"天穹谋断_数据线索清单_V1.0.docx"))
print("clue header:", d.paragraphs[1].text)
print("clue submitters:", set(r.cells[8].text for r in d.tables[0].rows[1:]))
d=Document(os.path.join(base,"天穹谋断_领域子库数据集验收报告_V1.4.1.docx"))
print("accept cover row2:", [c.text for c in d.tables[0].rows[2].cells])
d=Document(os.path.join(base,"天穹谋断_软件测试报告_V0.9.9.docx"))
for row in d.tables[0].rows:
    print("test cover:", [c.text for c in row.cells])
# zip check
for fn in os.listdir(base):
    if fn.endswith('.docx'):
        z=zipfile.ZipFile(os.path.join(base,fn)); print(fn, 'bad=', z.testzip())
print("files:")
for f in sorted(os.listdir(base)):
    print("  ", f)
