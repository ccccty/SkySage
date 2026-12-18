# -*- coding: utf-8 -*-
import sys, pathlib, collections
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
scope = [r for r in rows if G.is_scope(r)]
def expect(cat):
    if "导弹" in cat or "拦截弹" in cat: return "missile"
    if "航空母舰" in cat or "舰" in cat or "潜艇" in cat: return "ship"
    if "坦克" in cat or "战车" in cat or "火炮" in cat or "火箭炮" in cat: return "tank"
    if "机" in cat or "无人机" in cat: return "aircraft"
    return ""
bad = [(r["name"], r["category"], r["category_level"]) for r in scope if r["category"] and expect(r["category"]) and expect(r["category"]) != r["category_level"]]
print("category 与 category_level 不自洽:", len(bad))
for x in bad: print("  ", x)
