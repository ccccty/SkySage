# -*- coding: utf-8 -*-
from docx import Document
out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d=Document(out)
def set_para_text(p,text):
    if p.runs:
        fr=p.runs[0]
        for r in p.runs[1:]: r._element.getparent().remove(r._element)
        fr.text=text
    else: p.add_run(text)
for p in d.paragraphs:
    if p.style.name=='Heading 2' and p.text.strip()=='4.3 附件验收报告的编制要求':
        set_para_text(p,'4.3 附件验收报告的内容要求'); print('fixed heading')
d.save(out)
