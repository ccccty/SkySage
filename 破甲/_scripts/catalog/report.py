# -*- coding: utf-8 -*-
"""武器型号库入库结果核对：分类条数、信源等级分布、样例、缺口。"""
import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\work\天穹谋断\runtime\platform.sqlite3"
EXISTING17 = {"Scud", "Tomahawk", "Minuteman", "THAAD", "Patriot", "V-2", "Hellfire", "Pershing",
              "SM-3", "Iron Dome", "Javelin", "Trident", "S-400", "F-16", "PAC-3", "Exocet", "Iskander"}

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
cols = [r[1] for r in conn.execute("PRAGMA table_info(weapon_models)")]

total = conn.execute("SELECT COUNT(*) FROM weapon_models").fetchone()[0]
print(f"== 总数: {total} ==")
print("-- 按 category_level --")
for r in conn.execute("SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC"):
    print(f"   {str(r['category_level']):10s} {r['n']}")
print("-- 按 source_level --")
for r in conn.execute("SELECT source_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC"):
    print(f"   {str(r['source_level']):10s} {r['n']}")
print("-- 按中文细分 category (top 25) --")
for r in conn.execute("SELECT category, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC LIMIT 25"):
    print(f"   {str(r['category']):16s} {r['n']}")
print("-- 按国别 (top 15) --")
for r in conn.execute("SELECT country, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC LIMIT 15"):
    print(f"   {str(r['country']):10s} {r['n']}")

print("-- 字段完整率 --")
for f in ("name", "alias", "category", "category_level", "country", "origin", "service_year",
          "summary", "source_url", "source_level"):
    n = conn.execute(f"SELECT COUNT(*) FROM weapon_models WHERE {f} IS NOT NULL AND {f}<>''").fetchone()[0]
    print(f"   {f:15s} {n}/{total}")

print("-- 样例（每类 2 条，本次新增优先）--")
for lv in ("missile", "aircraft", "ship", "tank"):
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM weapon_models WHERE category_level=? ORDER BY docs_count DESC, name LIMIT 40", (lv,))]
    pick = [r for r in rows if json.loads(r["meta"] or "{}").get("source") == "catalog_scraper"][:2] or rows[:2]
    for r in pick:
        print(f"   [{lv}]")
        for c in ("id", "name", "alias", "category", "category_level", "country", "origin",
                  "service_year", "source_level", "source_url", "summary", "docs_count", "parts_count"):
            print(f"      {c:14s}: {r[c]}")
        print(f"      meta          : {r['meta']}")

print("-- 摘要字数分布 --")
bad = conn.execute("SELECT COUNT(*) FROM weapon_models WHERE summary IS NOT NULL AND summary<>'' "
                   "AND (length(summary)<40 OR length(summary)>70)").fetchone()[0]
ok = conn.execute("SELECT COUNT(*) FROM weapon_models WHERE summary IS NOT NULL AND summary<>'' "
                  "AND length(summary)>=40 AND length(summary)<=70").fetchone()[0]
print(f"   40-70 字: {ok} 条；越界: {bad} 条")
print("-- 缺失 name 唯一性检查 --")
dup = conn.execute("SELECT name, COUNT(*) n FROM weapon_models GROUP BY name HAVING n>1").fetchall()
print(f"   重名: {len(dup)} {[d[0] for d in dup][:5]}")
miss_src = conn.execute("SELECT name FROM weapon_models WHERE source_url IS NULL OR source_url=''").fetchall()
print(f"   无 source_url: {len(miss_src)} {[m[0] for m in miss_src][:8]}")
miss_sum = conn.execute("SELECT name FROM weapon_models WHERE summary IS NULL OR summary=''").fetchall()
print(f"   无 summary: {len(miss_sum)} {[m[0] for m in miss_sum][:8]}")
