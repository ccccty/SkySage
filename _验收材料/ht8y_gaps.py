# -*- coding: utf-8 -*-
import openpyxl, collections
wb = openpyxl.load_workbook(r"C:\Users\50357\Downloads\HT-8Y.xlsx", data_only=True)
ws = wb["数据总表"]
hdr=[c.value for c in ws[1]]
rows=[dict(zip(hdr,r)) for r in ws.iter_rows(min_row=2, values_only=True) if any(v is not None for v in r[:13])]
x=rows[14]
for k,v in x.items(): print("ROW15", k, "=", repr(v))
print("missing counts:")
for k in hdr:
    n=sum(1 for x in rows if x.get(k) is None or str(x.get(k)).strip()=="")
    print(f"  {k}: {n}")
print("prof for missing method:", collections.Counter(str(x.get("专业分类")) for x in rows if not x.get("采集方式")).most_common(30))
print("prof for 易宇琼 rows:")
for i,x in enumerate(rows[:14],1):
    print(i,x.get("数据名称"), "|", x.get("备注"), "|", x.get("专业分类"), "|", x.get("采集方式"), "|", x.get("是否已有"))
print("names with newline?", [x.get("数据名称") for x in rows if "\n" in str(x.get("数据名称"))])
print("urls missing scheme:", [(i+1,x.get("url")) for i,x in enumerate(rows) if x.get("url") and not str(x.get("url")).startswith("http")])
print("urls none:", [(i+1,x.get("数据名称")) for i,x in enumerate(rows) if not x.get("url")])
