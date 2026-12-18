# -*- coding: utf-8 -*-
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
c = G.Corpus()
conn = G.connect()
r = {x["name"]: dict(x) for x in conn.execute("select * from weapon_models")}["KALCM Cheonryong"]
m = G.meta_of(r)
print("meta:", m)
for t in (m.get("zh_name"), r["name"]):
    ex = c.get_zh(t) if t else ""
    print("zh title:", t, "len", len(ex))
    if ex:
        txt = G.clean_text(ex)
        print("clean:", len(txt), txt[:160])
        cls = G.clause_split(txt)
        print("clauses:", cls[:6])
        print("build:", repr(G.build_zh_summary(G.display_name(r["name"]), ex, r["country"], r["category"], r["category_level"])))
