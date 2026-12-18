import zipfile,re,os
base="D:\\资产_产出\\攻坚队\\20261215_最终验收\\模版"
for f in ['XX软件测试报告模板.docx','领域子库数据集验收报告模板_V1.4.1.docx']:
    z=zipfile.ZipFile(os.path.join(base,f))
    xml=z.read('word/document.xml').decode('utf-8')
    print(f, 'TOC field:', 'TOC' in xml and 'instrText' in xml, 'instrText count:', xml.count('instrText'), 'fldChar:', xml.count('fldChar'), 'updateFields:', 'updateFields' in z.read('word/settings.xml').decode('utf-8'))
    i=xml.find('instrText')
    print(xml[i-200:i+300] if i>0 else 'no instr')
