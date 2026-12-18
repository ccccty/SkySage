# -*- coding: utf-8 -*-
import sqlite3, sys, re, json
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3"); c.row_factory = sqlite3.Row
Q = "json_extract(meta,'$.source')='catalog_scraper'"
rows = [dict(r) for r in c.execute(f"select * from weapon_models where {Q}")]
cn = lambda s: bool(re.search(r"[\u4e00-\u9fff]", s or ""))
print("mine", len(rows))
print("中文名", sum(1 for r in rows if cn(r["name"])), "英文名", sum(1 for r in rows if not cn(r["name"])))
print("有 service_year", sum(1 for r in rows if r["service_year"]))
print("level", {k: sum(1 for r in rows if r["category_level"]==k) for k in ("missile","aircraft","ship","tank")})
print("src", {k: sum(1 for r in rows if r["source_level"]==k) for k in ("high","medium","low")})
print("src by domain", {d: sum(1 for r in rows if r["source_level"]=="high" and d in (r["source_url"] or "")) for d in ("csis","globalsecurity","wikipedia")})
print("summary len ok", sum(1 for r in rows if 40 <= len(r["summary"] or "") <= 70))
others = [dict(r) for r in c.execute("select * from weapon_models where meta not like '%catalog_scraper%'")]
print("others", len(others), "其中 summary 越界", sum(1 for r in others if r["summary"] and not (40<=len(r['summary'])<=70)),
      "无 source_level", sum(1 for r in others if not r["source_level"]),
      "无 country", sum(1 for r in others if not (r['country'] or '').strip()))
