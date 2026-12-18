# -*- coding: utf-8 -*-
import sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3"); c.row_factory = sqlite3.Row
Q = "json_extract(meta,'$.source')='catalog_scraper'"
print("MINE", c.execute(f"select count(*) from weapon_models where {Q}").fetchone()[0],
      "ALL", c.execute("select count(*) from weapon_models").fetchone()[0])
print("LEVEL", [(r[0], r[1]) for r in c.execute(f"select category_level,count(*) from weapon_models where {Q} group by 1 order by 2 desc")])
print("SRC", [(r[0], r[1]) for r in c.execute(f"select source_level,count(*) from weapon_models where {Q} group by 1")])
print("ALL-SRC", [(r[0], r[1]) for r in c.execute("select coalesce(source_level,'null'),count(*) from weapon_models group by 1")])
print("FULL-CATS")
for r in c.execute(f"select category,count(*) n from weapon_models where {Q} group by 1 order by n desc"):
    print(f"   {r['category']:12s} {r['n']}")
print("COUNTRY-TOP")
for r in c.execute(f"select country,count(*) n from weapon_models where {Q} group by 1 order by n desc limit 12"):
    print(f"   {str(r['country']):8s} {r['n']}")
print("YEAR", c.execute(f"select count(*) from weapon_models where {Q} and service_year is not null").fetchone()[0])
print("LEN_OK", c.execute(f"select count(*) from weapon_models where {Q} and length(summary) between 40 and 70").fetchone()[0])
print("HIGH_DETAIL")
for r in c.execute(f"select name,category,category_level,source_url from weapon_models where {Q} and source_level='high' limit 6"):
    print("   ", r["name"], "|", r["category"], "|", r["source_url"])
