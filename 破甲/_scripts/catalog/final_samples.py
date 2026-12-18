# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3"); c.row_factory = sqlite3.Row
Q = "json_extract(meta,'$.source')='catalog_scraper'"
names = ["布拉莫斯导弹", "9M133短号反坦克飞弹", "A-10雷霆二式攻击机", "AH-64阿帕契直升机",
         "004型航空母舰", "基隆号驱逐舰", "MBT-70主力战车", "10式战车"]
F = ("id","name","alias","category","category_level","country","origin","service_year",
     "source_level","source_url","summary","docs_count","parts_count","meta","created_at")
for nm in names:
    r = c.execute(f"select * from weapon_models where {Q} and name=?", (nm,)).fetchone()
    if not r:
        print("MISSING", nm); continue
    d = dict(r)
    print(f"### {nm}")
    for f in F:
        print(f"{f}: {d[f]}")
    print()
