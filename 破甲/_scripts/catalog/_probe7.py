# -*- coding: utf-8 -*-
import json, sys, pathlib, collections, sqlite3, re
sys.stdout.reconfigure(encoding="utf-8")
CF = pathlib.Path(r"D:\work\天穹谋断\破甲\_data\catalog_fast")
cjk = re.compile(r"[\u4e00-\u9fff]")
zh, en = {}, {}
for p in CF.glob("*.json"):
    d = json.loads(p.read_text(encoding="utf-8"))
    pages = (d.get("query") or {}).get("pages") or []
    for pg in pages:
        t, ex = pg.get("title"), pg.get("extract") or ""
        if not t or not ex: continue
        if len(cjk.findall(ex)) > 5: zh[t] = ex
        else: en[t] = ex
print("zh pages:", len(zh), " en pages:", len(en))
ROOT = pathlib.Path(r"D:\work\天穹谋断")
c = sqlite3.connect(str(ROOT/"runtime"/"platform.sqlite3")); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("select * from weapon_models")]
def meta(r):
    try: return json.loads(r["meta"] or "{}")
    except Exception: return {}
scope = [r for r in rows if meta(r).get("source") != "catalog_scraper"]
hzh = [r for r in scope if (meta(r).get("zh_name") or "") in zh]
hen = [r for r in scope if (meta(r).get("title_en") or "") in en]
print("命中 zh extract:", len(hzh), " 命中 en extract:", len(hen), "/", len(scope))
for r in hzh[:3]:
    zn = meta(r)["zh_name"]
    print("==", r["name"], "|", zn, "| len_zh", len(zh[zn]))
    print("  db:", r["summary"][:100])
    print("  zh:", re.sub(r"\s+", " ", zh[zn])[:260])
print("--- en 样例 ---")
for r in hen[:3]:
    print("==", r["name"], "|", meta(r)["title_en"])
    print("  db:", r["summary"][:100])
    print("  en:", re.sub(r"\s+", " ", en[meta(r)["title_en"]])[:260])
