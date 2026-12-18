# -*- coding: utf-8 -*-
import json, sys, pathlib, collections
sys.stdout.reconfigure(encoding="utf-8")
CF = pathlib.Path(r"D:\work\天穹谋断\破甲\_data\catalog_fast")
stats = collections.Counter()
for p in CF.glob("*.json"):
    d = json.loads(p.read_text(encoding="utf-8"))
    q = d.get("query") or {}
    keys = tuple(sorted(q.keys()))
    stats[keys] += 1
print(dict(stats))
p = sorted(CF.glob("*.json"))[0]
d = json.loads(p.read_text(encoding="utf-8"))
print("==", p.name)
print(json.dumps(d, ensure_ascii=False)[:1200])
