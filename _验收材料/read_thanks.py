# -*- coding: utf-8 -*-
from docx import Document
import os
for fn in ["感谢信v2.docx","感谢信-中国航天科技体系与创新研究院-致上海无线电设备研究所.docx"]:
    p=os.path.join(r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12",fn)
    d=Document(p)
    print("="*70, fn)
    for para in d.paragraphs:
        if para.text.strip(): print(para.text[:500])
    for t in d.tables:
        for row in t.rows:
            print(" | ".join(c.text.replace("\n"," / ")[:200] for c in row.cells))
