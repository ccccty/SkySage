# -*- coding: utf-8 -*-
import os, re
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
base = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
for fn in os.listdir(base):
    if not fn.endswith('.docx'): continue
    d = Document(os.path.join(base, fn))
    # collect all text
    texts=[]
    for child in d.element.body.iterchildren():
        tag=child.tag.split('}')[-1]
        if tag=='p':
            texts.append(Paragraph(child,d).text)
        elif tag=='tbl':
            t=Table(child,d)
            for row in t.rows:
                for c in row.cells:
                    texts.append(c.text)
    for s in d.sections:
        for p in s.header.paragraphs: texts.append(p.text)
    alltext='\n'.join(texts)
    print('='*80); print(fn, os.path.getsize(os.path.join(base,fn)))
    for pat in [r'\{\{', r'XX', r'【填写', r'待补充', r'待填', r'示例：', r'模板）', r'正文里', r'更新域']:
        m=re.findall(pat, alltext)
        if m: print('  found', pat, len(m))
    print('  paragraphs:', len(d.paragraphs), 'tables:', len(d.tables))
    print('  core title:', d.core_properties.title if d.core_properties.title else '')
