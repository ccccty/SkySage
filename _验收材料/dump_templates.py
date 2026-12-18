import sys, os
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
base = r"D:\资产_产出\攻坚队\20261215_最终验收\模版"
for fn in os.listdir(base):
    if not fn.endswith(".docx"): continue
    p = os.path.join(base, fn)
    print("="*100)
    print("FILE:", fn)
    d = Document(p)
    body = d.element.body
    idx_p = 0; idx_t = 0
    for child in body.iterchildren():
        tag = child.tag.split('}')[-1]
        if tag == 'p':
            para = Paragraph(child, d)
            txt = para.text
            style = para.style.name if para.style is not None else ''
            if txt.strip():
                print(f"[P{idx_p}][{style}] {txt}")
            idx_p += 1
        elif tag == 'tbl':
            tbl = Table(child, d)
            print(f"[TABLE {idx_t}] rows={len(tbl.rows)} cols={len(tbl.columns)} style={tbl.style.name if tbl.style else ''}")
            for ri,row in enumerate(tbl.rows):
                cells = []
                seen=set()
                for c in row.cells:
                    if id(c._tc) in seen: continue
                    seen.add(id(c._tc))
                    cells.append(c.text.replace("\n"," / "))
                print(f"   R{ri}: " + " || ".join(cells))
            idx_t += 1
    print("--- sections headers/footers ---")
    for s in d.sections:
        for para in s.header.paragraphs:
            if para.text.strip(): print("HEADER:", para.text)
        for t in s.header.tables:
            for row in t.rows:
                print("HEADER TBL:", " || ".join(c.text for c in row.cells))
        for para in s.footer.paragraphs:
            if para.text.strip(): print("FOOTER:", para.text)
