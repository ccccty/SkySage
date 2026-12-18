from docx import Document
from docx.shared import Pt
import os
base=r"D:\资产_产出\攻坚队\20261215_最终验收\模版"
for fn in os.listdir(base):
    if not fn.endswith('.docx'): continue
    d=Document(os.path.join(base,fn))
    print('='*90); print(fn)
    s=d.sections[0]
    print('page', s.page_width, s.page_height, 'margins', s.left_margin, s.right_margin, s.top_margin, s.bottom_margin)
    print('--- styles used ---')
    for name in ['Normal','Heading 1','Heading 2','Heading 3','Heading 4','toc 1','toc 2','Title']:
        try:
            st=d.styles[name]
            f=st.font
            print(name, 'font=',f.name,'size=',f.size,'bold=',f.bold)
        except Exception as e: pass
    print('--- first paragraphs ---')
    for i,p in enumerate(d.paragraphs[:16]):
        runs=[(r.text[:20], r.font.name, r.font.size.pt if r.font.size else None, r.bold, r.font.element.rPr.rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia') if r.font.element.rPr is not None and r.font.element.rPr.rFonts is not None else None) for r in p.runs[:3]]
        print(i, p.style.name, p.alignment, repr(p.text[:60]), runs)
    print('--- tables width ---')
    for ti,t in enumerate(d.tables[:4]):
        print('table',ti,'cols',len(t.columns),'rows',len(t.rows),[c.width for c in t.columns])
        # first row cell font
        for ci,c in enumerate(t.rows[0].cells[:4]):
            for p in c.paragraphs[:1]:
                for r in p.runs[:1]:
                    print('  cell',ci,'font',r.font.name,r.font.size.pt if r.font.size else None,'bold',r.bold)
        print('  row heights', [r.height for r in t.rows[:3]])
