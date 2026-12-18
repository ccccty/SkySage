# -*- coding: utf-8 -*-
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G, catalog as CAT
c = G.Corpus()
conn = G.connect()
rows = {r["name"]: dict(r) for r in conn.execute("select * from weapon_models")}
for n in ["KALCM Cheonryong", "HAL Rudra", "AgustaWestland AW159 Wildcat"]:
    r = rows[n]
    txt, kind = G.corpus_text(c, r)
    print("==", n, "| text:", kind, len(txt), "| cat:", r["category"], r["category_level"], "| country:", r["country"])
    body = CAT.build_summary(r["category_level"], r["category"] or "", r["country"] or "", r["service_year"], txt or "", [], seed=n)
    print("   raw:", len(body), body)
    print("   after strip:", G._strip_gen(body, r["category"] or "", n))
    out, how = G.make_summary(r, c, r["country"] or "", r["category"] or "", r["category_level"])
    print("   make_summary:", how, len(out), out)
