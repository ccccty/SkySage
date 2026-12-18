# -*- coding: utf-8 -*-
import openpyxl, json
wb = openpyxl.load_workbook(r"C:\Users\50357\Downloads\HT-8Y.xlsx", data_only=True)
ws = wb["数据总表"]
hdr=[c.value for c in ws[1]]
rows=[dict(zip(hdr,r)) for r in ws.iter_rows(min_row=2, values_only=True) if any(v is not None for v in r[:13])]
out=[]
for i,x in enumerate(rows,1):
    out.append({
      "i":i,"name":x.get("数据名称"),"id":x.get("数据ID"),"seq":x.get("序号"),"url":x.get("url"),
      "note":x.get("备注"),"exist":x.get("是否已有"),"prio":x.get("线索优先级"),"submit":x.get("提交人"),
      "content":x.get("数据内容"),"use":x.get("使用场景/线索作用"),
      "c1":x.get("一级分类"),"c2":x.get("二级分类"),"c3":x.get("三级分类"),
      "method":x.get("采集方式"),"prof":x.get("专业分类"),"s3":x.get("入库地址")})
for i in range(30, 70):
    print(json.dumps(out[i], ensure_ascii=False))
