# -*- coding: utf-8 -*-
import sqlite3, sys, json
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3")
c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("select * from weapon_models")]
mine = [r for r in rows if json.loads(r["meta"] or "{}").get("source") == "catalog_scraper"]
others = [r for r in rows if r not in mine]
print("我的入库:", len(mine), " 其他来源:", len(others), " 合计:", len(rows))
for tag, group in (("MINE", mine), ("OTHERS", others)):
    print(f"--- {tag} ---")
    print("  level:", {k: sum(1 for r in group if r["category_level"] == k) for k in ("missile","aircraft","ship","tank","other")})
    print("  source_level:", {k: sum(1 for r in group if r["source_level"] == k) for k in ("high","medium","low",None)})
    print("  无 country:", sum(1 for r in group if not (r["country"] or "").strip()))
    print("  无 service_year:", sum(1 for r in group if not r["service_year"]))
    print("  无 summary:", sum(1 for r in group if not (r["summary"] or "").strip()))
    bad = [r for r in group if r["summary"] and not (40 <= len(r["summary"]) <= 70)]
    print("  summary 越界:", len(bad), [ (r["name"], len(r["summary"])) for r in bad[:5]])
print("--- MINE 无 country 明细 ---")
for r in mine:
    if not (r["country"] or "").strip():
        print("   ", r["name"], "|", r["alias"], "|", r["category"])
print("--- MINE 摘要过短样例 ---")
for r in mine:
    if r["summary"] and len(r["summary"]) < 40:
        print("   ", len(r["summary"]), r["name"], r["summary"])
        break
print("--- 其他来源 category 分布 ---")
import collections
print(collections.Counter(r["category"] for r in others).most_common(12))
