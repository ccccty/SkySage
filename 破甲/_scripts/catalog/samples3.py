# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3"); c.row_factory = sqlite3.Row
Q = "json_extract(meta,'$.source')='catalog_scraper'"
print("MINE", c.execute(f"select count(*) from weapon_models where {Q}").fetchone()[0],
      "ALL", c.execute("select count(*) from weapon_models").fetchone()[0])
print("LEVEL", [(r[0], r[1]) for r in c.execute(f"select category_level,count(*) from weapon_models where {Q} group by 1 order by 2 desc")])
print("SRC", [(r[0], r[1]) for r in c.execute(f"select source_level,count(*) from weapon_models where {Q} group by 1")])
print("ALLSRC", [(r[0], r[1]) for r in c.execute("select coalesce(source_level,'null'),count(*) from weapon_models group by 1")])
print("SAMPLES")
for lv in ("missile", "aircraft", "ship", "tank"):
    rows = [dict(r) for r in c.execute(
        f"select * from weapon_models where {Q} and category_level=? order by (source_level='high') desc, name limit 2", (lv,))]
    for r in rows:
        print(f"[{lv}]")
        for f in ("id","name","alias","category","category_level","country","origin","service_year",
                  "source_level","source_url","summary","docs_count","parts_count","meta","created_at"):
            print(f"   {f:14s}: {r[f]}")
