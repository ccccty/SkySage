import zipfile, os
base=r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
for fn in os.listdir(base):
    if fn.endswith('.docx'):
        z=zipfile.ZipFile(os.path.join(base,fn))
        print(fn, 'bad=', z.testzip(), 'entries=', len(z.namelist()))
