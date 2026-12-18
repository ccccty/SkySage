# -*- coding: utf-8 -*-
from docx import Document
import copy
out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d = Document(out)
old = None; ref = None
for p in d.paragraphs:
    if p.style.name.startswith('toc'):
        if p.text.strip().startswith('4.2'):
            ref = p
        if p.text.strip().startswith('4.3'):
            old = p
print('REF runs:', [(r.text) for r in ref.runs], repr(ref.text))
print('OLD runs:', [(r.text) for r in old.runs], repr(old.text))
newel = copy.deepcopy(ref._p)
# walk runs in copied paragraph, replace label
from docx.text.paragraph import Paragraph
np = Paragraph(newel, old._parent)
for r in np.runs:
    if '定制采集与外部采集' in r.text:
        r.text = r.text.replace('定制采集与外部采集','附件验收报告的内容要求')
# also hyperlink anchor points to old bookmark; keep
old._p.addnext(newel)
old._p.getparent().remove(old._p)
d.save(out)
d2=Document(out)
for p in d2.paragraphs:
    if p.style.name.startswith('toc') and p.text.strip().startswith(('4.2','4.3')):
        print(repr(p.text), [(r.text) for r in p.runs])
