# -*- coding: utf-8 -*-
from docx import Document

def set_para_text(p, text):
    if p.runs:
        fr=p.runs[0]
        for r in p.runs[1:]: r._element.getparent().remove(r._element)
        fr.text=text
    else:
        p.add_run(text)

def cell_set(cell, text):
    p=cell.paragraphs[0]
    for extra in cell.paragraphs[1:]: extra._element.getparent().remove(extra._element)
    set_para_text(p, text)

base = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
# 1 数据线索清单
p=base+r"\天穹谋断_数据线索清单_V1.0.docx"
d=Document(p)
for para in d.paragraphs:
    if para.text.strip().startswith("填写人："):
        set_para_text(para, "填写人：崔天一　　校对人：质量验收组　　填报日期：2026年12月15日")
        print("clue header updated")
t=d.tables[0]
for row in t.rows[1:]:
    if len(row.cells)>=9:
        cell_set(row.cells[8], "崔天一")
d.core_properties.author="崔天一"; d.core_properties.last_modified_by="崔天一"
d.save(p)

# 2 验收报告
p=base+r"\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d=Document(p)
t0=d.tables[0]
if "填报人" in t0.rows[2].cells[0].text:
    cell_set(t0.rows[2].cells[1], "崔天一 / 质量验收组")
d.core_properties.author="崔天一"; d.core_properties.last_modified_by="崔天一"
d.save(p)

# 3 测试报告
p=base+r"\天穹谋断_软件测试报告_V0.9.9.docx"
d=Document(p)
t0=d.tables[0]
# 找到 编制人 行
for row in t0.rows:
    if "编制人" in row.cells[0].text.replace(" ",""):
        cell_set(row.cells[1], "崔天一")
        print("test report 编制人 updated")
d.core_properties.author="崔天一"; d.core_properties.last_modified_by="崔天一"
d.save(p)
print("done")
