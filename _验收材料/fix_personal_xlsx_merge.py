# -*- coding: utf-8 -*-
import openpyxl
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\个人成果及交接物清单_崔天一.xlsx"
wb = openpyxl.load_workbook(OUT)
ws = wb.active
for rng in list(ws.merged_cells.ranges):
    ws.unmerge_cells(str(rng))
ws.merge_cells("A2:A14")
ws.merge_cells("B2:B14")
ws.merge_cells("C2:C14")
wb.save(OUT)
wb2=openpyxl.load_workbook(OUT)
print(wb2.active.merged_cells.ranges)
print(wb2.active.max_row, wb2.active.max_column, wb2.active.print_area)
