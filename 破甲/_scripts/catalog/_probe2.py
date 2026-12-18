# -*- coding: utf-8 -*-
import json, sys, collections, pathlib, io
sys.stdout.reconfigure(encoding="utf-8")
CACHE = pathlib.Path(r"D:\work\天穹谋断\破甲\_data\catalog_cache")
pref = collections.Counter()
for p in CACHE.glob("*.json"):
    pref[p.name.split("_")[0]] += 1
print("cache key prefixes:", dict(pref))
# 看一个 extract 缓存的内部结构
for p in sorted(CACHE.glob("ext_*.json"))[:1] + sorted(CACHE.glob("zh_*.json"))[:1] + sorted(CACHE.glob("cat_*.json"))[:1]:
    print("==", p.name)
    d = json.loads(p.read_text(encoding="utf-8"))
    print(json.dumps(d, ensure_ascii=False)[:1500])
