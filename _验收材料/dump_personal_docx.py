# -*- coding: utf-8 -*-
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
p = r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\数据攻坚队结队个人总结.docx"
d = Document(p)
print("sections", len(d.sections), "paras", len(d.paragraphs), "tables", len(d.tables))
s=d.sections[0]
print("page", s.page_width, s.page_height, "margins", s.left_margin, s.right_margin, s.top_margin, s.bottom_margin)
for i,ch in enumerate(d.element.body.iterchildren()):
    tag=ch.tag.split('}')[-1]
    if tag=='p':
        para=Paragraph(ch,d)
        if para.text.strip():
            print(f"[P{i}][{para.style.name}][align={para.alignment}] {para.text}")
    elif tag=='tbl':
        tbl=Table(ch,d)
        print(f"[TABLE {i}] rows={len(tbl.rows)} cols={len(tbl.columns)} style={tbl.style.name if tbl.style else ''}")
        for ri,row in enumerate(tbl.rows):
            seen=set(); cells=[]
            for c in row.cells:
                if id(c._tc) in seen: continue
                seen.add(id(c._tc)); cells.append(c.text.replace('\n',' / '))
            print("   R%d: "%ri + " || ".join(cells))
print("--- fonts first paragraphs ---")
for i,para in enumerate(d.paragraphs[:12]):
    if para.text.strip():
        print(i, para.style.name, repr(para.text[:50]), [(r.font.name, r.font.size.pt if r.font.size else None, r.bold, r.font.element.rPr.rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia') if r.font.element.rPr is not None and r.font.element.rPr.rFonts is not None else None) for r in para.runs[:3]])
for s in d.sections:
    for hp in s.header.paragraphs:
        if hp.text.strip(): print('HEADER:', hp.text)
    for fp in s.footer.paragraphs:
        if fp.text.strip(): print('FOOTER:', fp.text)
