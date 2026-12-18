# -*- coding: utf-8 -*-
from docx import Document
d=Document(r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_软件测试报告_V0.9.9.docx")
for p in d.paragraphs:
    if p.style.name in ('Heading 1','Heading 2','Heading 3') and p.text.strip():
        ppr = p._p.pPr
        if ppr is not None:
            xml = ppr.xml
            has = 'numPr' in xml
            # get pStyle numId
            print(repr(p.text[:30]), p.style.name, 'numPr' in xml, ppr.numPr.xml if ppr.numPr is not None else 'none')
        else:
            print(repr(p.text[:30]), p.style.name, 'no pPr')
        if p.text.strip().startswith('3.3.6'): break
