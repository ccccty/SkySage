# -*- coding: utf-8 -*-
import openpyxl
p=r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\个人成果及交接物清单.xlsx"
wb=openpyxl.load_workbook(p)
ws=wb.active
for coord in ["A1","D1","H1","A2","D2","D3","D4","D5","E4","G4","H4","I4","J4"]:
    c=ws[coord]
    print(coord, repr(c.value), 'font', c.font.name, c.font.sz, c.font.bold, c.font.color.rgb if c.font.color and c.font.color.type=='rgb' else c.font.color.type if c.font.color else None, 'fill', c.fill.patternType, c.fill.fgColor.rgb, 'align', c.alignment.horizontal, c.alignment.vertical, c.alignment.wrap_text, 'border', c.border.left.style, c.border.right.style, c.border.top.style, c.border.bottom.style)
print('row heights:', {k:v.height for k,v in ws.row_dimensions.items() if v.height})
for r in range(1,7):
    print(r, [ws.cell(row=r,column=c).value for c in range(1,11)], [ws.cell(row=r,column=c).border.left.style for c in range(1,11)])
