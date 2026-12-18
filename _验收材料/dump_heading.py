from docx import Document
p=r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx"
d=Document(p)
for i in [24,25,26,32,33,34,35,36,37,38,39]:
    para=d.paragraphs[i]
    print(i, repr(para.text), para.style.name)
    print(para._p.pPr.xml[:800] if para._p.pPr is not None else 'no pPr')
