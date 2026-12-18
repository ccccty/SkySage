# -*- coding: utf-8 -*-
import json, sys, pathlib, sqlite3, re
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
CONF = [
    (r"air-to-air|\bAAM\b|air to air", "空空导弹", "missile"),
    (r"anti-ship|anti ship|anti-shipping|\bAShM\b|\bASCM\b", "反舰导弹", "missile"),
    (r"anti-tank|anti tank|anti-armou?r", "反坦克导弹", "missile"),
    (r"anti-radiation|anti radiation", "反辐射导弹", "missile"),
    (r"man-portable|man portable|shoulder-launched|shoulder launched", "便携式防空导弹", "missile"),
    (r"air-to-surface|air to surface|air-launched cruise|\bALCM\b", "空地导弹", "missile"),
    (r"intercontinental", "洲际弹道导弹", "missile"),
    (r"cruise missile", "巡航导弹", "missile"),
    (r"ballistic missile", "弹道导弹", "missile"),
    (r"surface-to-air|surface to air|\bSAM\b", "防空导弹", "missile"),
    (r"interceptor|fighter", "战斗机", "aircraft"),
    (r"bomber", "轰炸机", "aircraft"),
    (r"helicopter|rotorcraft", "军用直升机", "aircraft"),
    (r"destroyer", "导弹驱逐舰", "ship"),
    (r"frigate", "护卫舰", "ship"),
    (r"submarine", "常规潜艇", "ship"),
    (r"aircraft carrier", "航空母舰", "ship"),
    (r"main battle tank", "主战坦克", "tank"),
    (r"infantry fighting vehicle|\bIFV\b", "步兵战车", "tank"),
    (r"self-propelled", "自行火炮", "tank"),
]
corpus = G.Corpus(); corpus.cats_cache = {}
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
scope = [r for r in rows if G.is_scope(r)]
bad = []
for r in scope:
    m = G.meta_of(r)
    txt = (corpus.get_en(m.get("title_en") or "") or corpus.get_zh(m.get("zh_name") or ""))[:600].lower()
    if not txt: continue
    lv = r["category_level"]
    for pat, cat, need in CONF:
        if need != lv: continue
        if re.search(pat, txt) and r["category"] != cat:
            bad.append((r["name"], r["category"], cat, lv, pat))
            break
print("品类与原文冲突:", len(bad))
for x in bad[:60]:
    print("  ", x)
