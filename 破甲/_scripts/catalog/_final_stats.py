# -*- coding: utf-8 -*-
import sys, pathlib, json, sqlite3, collections, re
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G

ROOT = pathlib.Path(r"D:\work\天穹谋断")
removed = json.loads((ROOT/"破甲"/"_data"/"catalog_removed.json").read_text(encoding="utf-8"))
print("== 移除备份 ==", len(removed), "条")
print("  动作:", dict(collections.Counter(x["_action"] for x in removed)))
print("  理由:", dict(collections.Counter(x["_reason"] for x in removed)))
print("  删除行 source 分布:", dict(collections.Counter(G.meta_of(x).get("source") for x in removed if x["_action"] == "delete")))
print()
print("== 删除清单（前 20 + 总数） ==")
dels = [x for x in removed if x["_action"] == "delete"]
for i, x in enumerate(dels[:20], 1):
    print("  %2d. %-28s | %-34s | %s" % (i, x["name"], x["alias"], x["category"]))
print("  总数:", len(dels))
print()
print("== 合并 ==")
for x in removed:
    if x["_action"] == "merge":
        print("  drop:", x["name"], "|", x["alias"], "-> into", x.get("_merged_into"))
conn = G.connect()
row = dict(conn.execute("select * from weapon_models where name='Tomahawk 战斧'").fetchone())
print("  保留行:", row["name"], "|", row["alias"], "|", row["category"], row["category_level"], "|", row["country"],
      "| year", row["service_year"], "| level", row["source_level"])
print("  source_url:", row["source_url"])
print("  summary:", row["summary"], len(row["summary"]))
print("  params:", len(row["params"] or ""), "| docs", row["docs_count"], "| parts", row["parts_count"])
print("  meta:", row["meta"][:200])
print()
print("== 最终统计 ==")
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
scope = [r for r in rows if G.is_scope(r)]
print("  总条数:", len(rows), "| 非 scraper:", len(scope), "| scraper:", len(rows)-len(scope))
print("  category_level:", dict(collections.Counter(r["category_level"] for r in rows)))
print("  信源:", dict(collections.Counter(G.meta_of(r).get("source") for r in rows)))
print("  scraper 内 level:", dict(collections.Counter(r["category_level"] for r in rows if not G.is_scope(r))))
print("  非 scraper 内 level:", dict(collections.Counter(r["category_level"] for r in scope)))
print("  source_level:", dict(collections.Counter(r["source_level"] for r in rows)))
print("  country 空:", sum(1 for r in rows if not (r["country"] or "").strip()),
      "| 非 scraper 空:", sum(1 for r in scope if not (r["country"] or "").strip()))
print("  summary 40-70:", sum(1 for r in rows if G.good_summary(r["summary"])), "/", len(rows))
print("  meta.summary_src:", dict(collections.Counter(G.meta_of(r).get("summary_src") for r in scope)))
print("  meta.country_src:", dict(collections.Counter(G.meta_of(r).get("country_src") for r in scope)))
print()
print("== 抽样 14 条最终摘要 ==")
sample = ["F-16", "V-2", "Scud 飞毛腿", "THAAD 萨德", "Iskander", "PAC-3", "Harbin Z-21",
          "AgustaWestland AW159 Wildcat", "F-5戰鬥機", "R-73飛彈", "阿达茨防空反坦克系统",
          "Gezgin missile", "M1A2 SEPv3 艾布拉姆斯", "阿利·伯克级 Flight III"]
for n in sample:
    r = conn.execute("select * from weapon_models where name=?", (n,)).fetchone()
    if not r:
        print("  (缺失)", n); continue
    r = dict(r)
    print("  %-32s %-4s %s" % (r["name"], len(r["summary"]), r["summary"]))
