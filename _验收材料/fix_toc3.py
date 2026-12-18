# -*- coding: utf-8 -*-
from docx import Document
out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d = Document(out)
toc42 = [p for p in d.paragraphs if p.style.name.startswith('toc') and p.text.strip().startswith('4.2')]
print('count 4.2:', len(toc42))
for p in toc42[1:]:
    runs = p.runs
    for i,r in enumerate(runs):
        if '4.2 定制采集与' in r.text:
            r.text = '4.3 附件验收报告的内容要求'
        elif r.text.strip() == '外部采集':
            r.text = ''
d.save(out)
d2=Document(out)
for p in d2.paragraphs:
    if p.style.name.startswith('toc') and p.text.strip().startswith(('4.2','4.3')):
        print(repr(p.text))
