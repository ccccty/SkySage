# -*- coding: utf-8 -*-
from docx import Document
out = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_领域子库数据集验收报告_V1.4.1.docx"
d = Document(out)
for p in d.paragraphs:
    if p.style.name.startswith('toc') and '4.3' in p.text:
        print('toc before:', repr(p.text))
        for r in p.runs:
            if '4.3' in r.text:
                r.text = r.text.replace('附件验收报告的编制要求','附件验收报告的内容要求')
        print('toc after:', repr(p.text))
d.save(out)
