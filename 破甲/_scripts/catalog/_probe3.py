# -*- coding: utf-8 -*-
import json, sys, pathlib, collections
sys.stdout.reconfigure(encoding="utf-8")
CACHE = pathlib.Path(r"D:\work\天穹谋断\破甲\_data\catalog_cache")
ps = sorted(CACHE.glob("page_*.json"))
print("page files:", len(ps))
d = json.loads(ps[0].read_text(encoding="utf-8"))
print(json.dumps(d, ensure_ascii=False)[:2000])
print("=== 一个 page 里 page 的 keys 汇总 ===")
keys = collections.Counter()
for p in ps[:40]:
    try:
        dd = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        continue
    for pg in dd.get("query", {}).get("pages", {}).values() if isinstance(dd.get("query", {}).get("pages"), dict) else []:
        for k in pg:
            keys[k] += 1
print(dict(keys))
