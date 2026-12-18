# -*- coding: utf-8 -*-
import sys, json, importlib.util, collections
sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("cat", r"D:\work\天穹谋断\破甲\_scripts\catalog\catalog.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
recs = m.build_records(None, {k: 100000 for k in ("missile", "aircraft", "ship", "tank")})
by = collections.defaultdict(collections.Counter)
for r in recs:
    by[r["category_level"]][r["category"]] += 1
for lv in ("missile", "aircraft", "ship", "tank"):
    print(f"--- {lv} 候选池 {sum(by[lv].values())} ---")
    for k, v in by[lv].most_common():
        print(f"    {k:14s} {v}")
print("--- 缺中文名的候选数 ---")
print(sum(1 for r in recs if not any('\u4e00' <= ch <= '\u9fff' for ch in r["name"])), "/", len(recs))
