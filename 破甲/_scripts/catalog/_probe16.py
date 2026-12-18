# -*- coding: utf-8 -*-
import sys, pathlib, hashlib, json
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G, catalog as CAT
c = G.Corpus()
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
for name in ["Scud 飞毛腿", "THAAD 萨德", "F-16", "Iskander", "SM-3"]:
    r = next(x for x in rows if x["name"] == name)
    q = r["alias"] or r["name"]
    key = "gvxs_" + hashlib.md5(q.encode()).hexdigest()[:16]
    p = G.CACHE / (key + ".json")
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    hits = [h["title"] for h in ((d.get("query") or {}).get("search") or [])]
    print("==", name, "| q:", q, "| hits:", hits)
    for t in hits:
        ex = c.get_en(t)
        print("    ", t, "len", len(ex), "| strict:", G._relevant(ex, r["name"], r["category_level"] or "missile", strict=True),
              "| badT:", bool(G.BAD_RESOLVE.search(t)), "| qc:", G._qcore(q), "in:", G._qcore(q) in G._qcore(ex))
