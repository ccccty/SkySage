from docx import Document
p=r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx"
d=Document(p)
for i in [24,26,37,38,39,33]:
    para=d.paragraphs[i]
    xml=para._p.pPr.xml if para._p.pPr is not None else ''
    import re
    numpr = re.findall(r'<w:numPr>.*?</w:numPr>', xml)
    print(i, para.text, para.style.name, 'numPr:', numpr)
# write one full pPr without namespaces
from lxml import etree
print(etree.tostring(d.paragraphs[38]._p.pPr, pretty_print=True).decode()[:1500])
print(etree.tostring(d.paragraphs[39]._p.pPr, pretty_print=True).decode()[:1500])
