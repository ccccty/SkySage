# -*- coding: utf-8 -*-
import openpyxl, collections
wb = openpyxl.load_workbook(r"C:\Users\50357\Downloads\HT-8Y.xlsx", data_only=True)
ws = wb["数据总表"]
hdr=[c.value for c in ws[1]]
rows=[dict(zip(hdr,r)) for r in ws.iter_rows(min_row=2, values_only=True) if any(v is not None for v in r[:13])]
c=collections.Counter(str(x.get("专业分类")) for x in rows)
for k,v in sorted(c.items()): print(v, k)
print("----missing content rows----")
for i,x in enumerate(rows,1):
    if not x.get("数据内容"):
        print(i, x.get("数据名称"), "|", x.get("专业分类"), "|", x.get("url"), "|", x.get("是否已有"), "|", x.get("备注"))
