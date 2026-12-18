from docx import Document
import re
d=Document(r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx")
for n in ['Heading 1','Heading 2','Heading 3','Heading 4']:
    xml=d.styles[n].element.xml
    m=re.findall(r'<w:numPr>.*?</w:numPr>', xml)
    print(n, m)
    print(re.findall(r'<w:outlineLvl[^/]*/>', xml))
