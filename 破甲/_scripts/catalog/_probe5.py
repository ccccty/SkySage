# -*- coding: utf-8 -*-
import json, sys, pathlib, collections, sqlite3, re
sys.stdout.reconfigure(encoding="utf-8")
CF = pathlib.Path(r"D:\work\天穹谋断\破甲\_data\catalog_fast")
zh, en = {}, {}
langs = collections.Counter()
for p in CF.glob("*.json"):
    d = json.loads(p.read_text(encoding="utf-8"))
    pages = d.get("query", {}).get("pages")
    if not pages: continue
    it = pages.values() if isinstance(pages, dict) else pages
    for pg in it:
        pl = pg.get("pagelanguage")
        langs[pl] += 1
        if pl == "zh":
            zh[pg.get("title")] = pg.get("extract") or ""
        elif pl == "en":
            en[pg.get("title")] = pg.get("extract") or ""
print("langs:", dict(langs), "zh pages:", len(zh), "en pages:", len(en))
ROOT = pathlib.Path(r"D:\work\天穹谋断")
c = sqlite3.connect(str(ROOT/"runtime"/"platform.sqlite3")); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("select * from weapon_models")]
def meta(r):
    try: return json.loads(r["meta"] or "{}")
    except Exception: return {}
scope = [r for r in rows if meta(r).get("source") != "catalog_scraper"]
hzh = sum(1 for r in scope if meta(r).get("zh_name") and meta(r)["zh_name"] in zh)
hen = sum(1 for r in scope if meta(r).get("title_en") in en)
both = sum(1 for r in scope if meta(r).get("zh_name") and meta(r)["zh_name"] in zh and meta(r).get("title_en") in en)
print("命中 zh extract:", hzh, " 命中 en extract:", hen, " 两者都有:", both, " /", len(scope))
# 抽样看 zh extract
n = 0
for r in scope:
    zn = meta(r)["zh_name"]
    if zn and zn in zh and n < 3:
        n += 1
        print("==", r["name"], "|", zn)
        print("  db_summary:", r["summary"][:100])
        print("  zh_extract:", re.sub(r"\s+", " ", zh[zn])[:300])
        print("  en_extract:", re.sub(r"\s+", " ", en.get(meta(r)["title_en"], ""))[:300])
