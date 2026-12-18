from docx import Document
p=r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx"
d=Document(p)
t=d.tables[7]
print("rows",len(t.rows))
for ri,row in enumerate(t.rows):
    cells=row.cells
    print(ri, len(cells), [ (c.text.replace('\n',' / ')[:80]) for c in cells])
    # check gridSpan
    import docx
    tcPr = row.cells[0]._tc.tcPr
    gs = tcPr.gridSpan.val if tcPr is not None and tcPr.gridSpan is not None else None
    print("   first gridSpan", gs)
for t in d.tables[4],d.tables[5],d.tables[6]:
    print('TABLE', len(t.rows), len(t.columns))
    for row in t.rows:
        print('  ', [c.text for c in row.cells])
# font of case table
for ri in [0,3,4]:
    for ci,c in enumerate(t.rows[ri].cells[:2]):
        for p in c.paragraphs:
            for r in p.runs[:2]:
                print(ri,ci,'font',r.font.name,r.font.size.pt if r.font.size else None,'bold',r.bold)
