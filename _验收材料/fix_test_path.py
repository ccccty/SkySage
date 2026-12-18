# -*- coding: utf-8 -*-
from docx import Document
p=r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\天穹谋断_软件测试报告_V0.9.9.docx"
d=Document(p)
for para in d.paragraphs:
    if '_验收材料' in para.text:
        for r in para.runs:
            r.text = r.text.replace('_验收材料\\pytest_result.txt','测试记录\\pytest_result.txt').replace('_验收材料\\vitest_result.txt','测试记录\\vitest_result.txt')
        # if split across runs fallback
        if '_验收材料' in ''.join(r.text for r in para.runs):
            txt = para.text.replace('_验收材料\\pytest_result.txt','测试记录\\pytest_result.txt').replace('_验收材料\\vitest_result.txt','测试记录\\vitest_result.txt')
            if para.runs:
                para.runs[0].text = txt
                for r in para.runs[1:]: r._element.getparent().remove(r._element)
        print('updated:', para.text[-80:])
d.save(p)
