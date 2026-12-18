# -*- coding: utf-8 -*-
from docx import Document
from collections import Counter
p = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_数据线索清单_V1.0.docx"
d=Document(p)
t=d.tables[0]
rows=[[c.text for c in r.cells] for r in t.rows[1:]]
print("rows:", len(rows), "cols:", len(rows[0]))
print("blank cells:", sum(1 for r in rows for v in r if not v.strip()))
print("methods:", Counter(r[7] for r in rows))
print("submitters:", Counter(r[8] for r in rows))
print("last:", rows[-1])
print("header:", d.paragraphs[1].text)
import zipfile
print("zip ok:", zipfile.ZipFile(p).testzip() is None)
