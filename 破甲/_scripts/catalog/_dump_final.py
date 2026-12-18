# -*- coding: utf-8 -*-
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models order by category_level, category, name")]
out = []
for r in rows:
    if not G.is_scope(r):
        continue
    m = G.meta_of(r)
    out.append("%s|%s|%s|%s|%s|%s|%d" % (
        r["name"], r["category"], r["country"] or "-", m.get("summary_src") or "-",
        m.get("summary_gen") or "-", r["summary"].replace("\n", " "), len(r["summary"])))
( pathlib.Path(r"D:\work\天穹谋断\破甲\_data\gov_final_summaries.txt") ).write_text("\n".join(out), encoding="utf-8")
print("wrote", len(out))
