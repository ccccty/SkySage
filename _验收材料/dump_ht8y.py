# -*- coding: utf-8 -*-
import openpyxl, os
p = r"C:\Users\50357\Downloads\HT-8Y.xlsx"
wb = openpyxl.load_workbook(p, data_only=True)
print("sheets:", wb.sheetnames)
for ws in wb.worksheets:
    print("="*90)
    print("SHEET", ws.title, "dims", ws.dimensions, "max", ws.max_row, ws.max_column, "merged", list(ws.merged_cells.ranges)[:20])
    print("widths:", {k:v.width for k,v in ws.column_dimensions.items()})
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 15)):
        vals = []
        for c in row:
            if c.value is not None:
                vals.append(f"{c.coordinate}={str(c.value)[:300]!r}")
        if vals: print(" | ".join(vals))
