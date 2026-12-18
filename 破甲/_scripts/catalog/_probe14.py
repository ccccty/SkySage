# -*- coding: utf-8 -*-
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = {r["name"]: dict(r) for r in conn.execute("select * from weapon_models")}
names = ["Scud 飞毛腿", "THAAD 萨德", "SM-3", "PAC-3", "V-2", "F-16", "Iskander", "Pershing 潘兴", "Patriot 爱国者"]
for n in names:
    r = rows.get(n)
    if not r: print("missing", n); continue
    try:
        ps = json.loads(r["params"] or "[]")
    except Exception:
        ps = []
    print("==", n, "| params:", len(ps) if isinstance(ps, list) else "?")
    if isinstance(ps, list):
        for p in ps[:12]:
            print("    ", p.get("key"), "=", p.get("value"), p.get("unit"), "|", str(p.get("source_ref"))[:40])
