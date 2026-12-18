# -*- coding: utf-8 -*-
import sys, pathlib, re, collections
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G, catalog as CAT
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
def nk(s):
    s = CAT.t2s(s or "")
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", s.lower())
g = collections.defaultdict(list)
for r in rows:
    for f in ("name", "alias"):
        k = nk(r[f])
        if k and len(k) >= 3:
            g[k].append((f, r["name"], r["alias"], G.meta_of(r).get("source"), r["category_level"]))
print("== t2s 归一化后同名/同别名 ==")
for k, v in g.items():
    names = {x[1] for x in v}
    if len(names) > 1:
        print("  ", k, v)
