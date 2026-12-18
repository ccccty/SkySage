# -*- coding: utf-8 -*-
import sys, pathlib, json, collections
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
scope = [r for r in rows if G.is_scope(r)]
print("无 source_url:", [r["name"] for r in rows if not (r["source_url"] or "").strip()])
print("country 空:", [r["name"] for r in scope if not (r["country"] or "").strip()])
print("category 空:", [r["name"] for r in rows if not (r["category"] or "").strip()])
print("source 分布:", dict(collections.Counter(G.meta_of(r).get("source") for r in scope)))
print("原始行 count:", sum(1 for r in scope if G.is_original(r)))
print("summary_src:", dict(collections.Counter(G.meta_of(r).get("summary_src") for r in scope)))
print("country_src:", dict(collections.Counter(G.meta_of(r).get("country_src") for r in scope)))
print("仍含繁体 name:", sum(1 for r in rows if any(ch in (r["name"] or "") for ch in "飛彈戰車艦艇潛導彈級機關")) )
# 繁体粗筛：含有 opencc 未转换特征字
trad = [r["name"] for r in rows if any(ch in (r["name"] or "") for ch in "飛彈戰艦潛導機艦級機關團營連")]
print("疑似繁体名条数:", len(trad), trad[:12])
print("service_year 有值:", sum(1 for r in rows if r["service_year"]))
