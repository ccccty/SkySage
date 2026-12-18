# -*- coding: utf-8 -*-
from pypdf import PdfReader
p=r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\崔天一简历.pdf"
r=PdfReader(p)
for i,pg in enumerate(r.pages):
    print("="*30, "PAGE", i+1)
    print(pg.extract_text()[:3000] if pg.extract_text() else "(empty)")
