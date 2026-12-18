# -*- coding: utf-8 -*-
import openpyxl, collections, json
p = r"C:\Users\50357\Downloads\HT-8Y.xlsx"
wb = openpyxl.load_workbook(p, data_only=True)
ws = wb["数据总表"]
hdr = [c.value for c in ws[1]]
print(hdr)
rows = []
for r in ws.iter_rows(min_row=2, values_only=True):
    if all(v is None for v in r[:13]): continue
    rows.append(dict(zip(hdr, r)))
print("rows", len(rows))
for k in ["是否加入知识库","是否重复","是否已有","线索优先级","提交人","一级分类","二级分类","三级分类","采集方式","采集状态","验收结论","专业分类","需求优先级"]:
    c = collections.Counter(str(x.get(k)) for x in rows)
    print("\n", k, c.most_common(20))
print("\nFIRST 30 ROWS:")
for i,x in enumerate(rows[:30],1):
    print(i, "|", x.get("数据名称"), "|", x.get("数据ID"), "|", x.get("url"), "|", x.get("提交人"), "|", x.get("一级分类"), "/", x.get("二级分类"), "/", x.get("三级分类"), "|", x.get("采集方式"), "|", x.get("采集状态"), "|", x.get("验收结论"), "|", str(x.get("数据内容"))[:60], "|", str(x.get("使用场景/线索作用"))[:60])
