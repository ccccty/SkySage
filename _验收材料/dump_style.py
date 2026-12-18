from docx import Document
from lxml import etree
d=Document(r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx")
for n in ['Heading 1','Heading 2','Heading 3','Heading 4']:
    st=d.styles[n]
    print(n, etree.tostring(st.element, pretty_print=True).decode()[:1200].replace('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"',''))
# numbering definitions maybe styles use linked char? check numbering.xml count
import zipfile,re
z=zipfile.ZipFile(r"D:\资产_产出\攻坚队\20261215_最终验收\模版\XX软件测试报告模板.docx")
print('numbering' in [x.split('/')[-1] for x in z.namelist()], [x for x in z.namelist()])
