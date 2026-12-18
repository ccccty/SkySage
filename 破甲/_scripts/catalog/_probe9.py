# -*- coding: utf-8 -*-
import json, sys, pathlib, sqlite3, re, collections, unicodedata
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\work\天穹谋断")
CF = ROOT/"破甲"/"_data"/"catalog_cache"
cjk = re.compile(r"[\u4e00-\u9fff]")
zh, en = {}, {}
for p in CF.glob("page_*.json"):
    d = json.loads(p.read_text(encoding="utf-8"))
    pages = (d.get("query") or {}).get("pages") or []
    it = pages.values() if isinstance(pages, dict) else pages
    for pg in it:
        t, ex = pg.get("title"), pg.get("extract") or ""
        if not t or not ex: continue
        if len(cjk.findall(ex)) > 5: zh[t] = ex
        else: en[t] = ex
print("catalog_cache zh:", len(zh), " en:", len(en))
for t in ["Tomahawk", "Terminal High Altitude Area Defense", "Scud", "MIM-104 Patriot", "Pershing II", "RIM-161 Standard Missile 3", "FGM-148 Javelin", "MIM-104F PAC-3", "V-2 rocket", "9K720 Iskander", "General Dynamics F-16 Fighting Falcon"]:
    print("  ", t, "in en:", t in en, " in zh:", t in zh)
