# -*- coding: utf-8 -*-
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
c = G.Corpus()
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
bad = []
for r in rows:
    if not G.is_scope(r):
        continue
    txt, kind = G.corpus_text(c, r)
    if not txt or len(txt) < 120:
        continue
    low = txt.lower()[:600]
    scores = {lv: sum(low.count(k) for k in ks) for lv, ks in G.LVL_KW.items()}
    own = scores.get(r["category_level"], 0)
    top = max(scores, key=scores.get)
    if top != r["category_level"] and scores[top] >= 3 and own <= 1:
        bad.append((r["name"], r["category"], r["category_level"], top, scores))
print("大类与原文严重不符:", len(bad))
for b in bad:
    print("  ", b[0], "|", b[1], "|", b[2], "->", b[3], b[4])
