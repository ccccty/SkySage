# -*- coding: utf-8 -*-
import openpyxl, os
p = r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\个人成果及交接物清单.xlsx"
wb = openpyxl.load_workbook(p, data_only=False)
print("sheets:", wb.sheetnames)
for ws in wb.worksheets:
    print("="*90)
    print("SHEET", ws.title, "dims", ws.dimensions, "max", ws.max_row, ws.max_column, "merged", ws.merged_cells.ranges)
    print("col widths:", {k:v.width for k,v in ws.column_dimensions.items()})
    print("freeze", ws.freeze_panes, "print_area", ws.print_area, "orientation", ws.page_setup.orientation)
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row,60)):
        vals=[]
        for c in row:
            if c.value is not None:
                vals.append(f"{c.coordinate}={c.value!r}")
        if vals:
            print(" | ".join(vals))
    # styles sample
    for coord in ["A1","A2","B2","A3","B3"]:
        try:
            c=ws[coord]
            print(coord, 'font', c.font.name, c.font.sz, c.font.bold, 'fill', c.fill.fgColor.rgb if c.fill else None, 'align', c.alignment.horizontal, c.alignment.vertical, c.alignment.wrap_text, 'border', c.border.left.style)
        except Exception as e: print(e)
