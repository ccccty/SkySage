# -*- coding: utf-8 -*-
import sqlite3, json, sys, re, collections, pathlib
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\work\天穹谋断")
CACHE = ROOT / "破甲" / "_data" / "catalog_cache"
c = sqlite3.connect(str(ROOT / "runtime" / "platform.sqlite3")); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("select * from weapon_models")]

def meta(r):
    try: return json.loads(r["meta"] or "{}")
    except Exception: return {}

scope = [r for r in rows if meta(r).get("source") != "catalog_scraper"]
print("非 scraper 行:", len(scope))
print("source 分布:", collections.Counter(meta(r).get("source") for r in scope))
cjk = lambda s: bool(re.search(r"[\u4e00-\u9fff]", s or ""))
print("summary 含中文:", sum(1 for r in scope if cjk(r["summary"])),
      " 纯英文:", sum(1 for r in scope if r["summary"] and not cjk(r["summary"])),
      " 空:", sum(1 for r in scope if not (r["summary"] or "").strip()))
bad = [r for r in scope if r["summary"] and not (40 <= len(r["summary"]) <= 70)]
print("越界:", len(bad), " 其中英文:", sum(1 for r in bad if not cjk(r["summary"])),
      " 中文:", sum(1 for r in bad if cjk(r["summary"])))
print("越界长度分布:", collections.Counter(len(r["summary"]) for r in bad).most_common(8))

# 名字里带英文/中文
print("name 纯 CJK:", sum(1 for r in scope if cjk(r["name"]) and not re.search(r"[A-Za-z]", r["name"])))
# 空 country
nc = [r for r in scope if not (r["country"] or "").strip()]
print("无 country:", len(nc))
print("  其中有 source_url:", sum(1 for r in nc if r["source_url"]))
# 缓存提取索引
ext = {}
for p in CACHE.glob("page_*.json"):
    try: d = json.loads(p.read_text(encoding="utf-8"))
    except Exception: continue
    q = d.get("query", {})
    pages = q.get("pages")
    it = pages.values() if isinstance(pages, dict) else (pages or [])
    for pg in it:
        t = pg.get("title")
        if t: ext[t] = pg
print("缓存 en 页面数:", len(ext))
have = sum(1 for r in scope if meta(r).get("title_en") in ext)
print("scope 中能命中缓存 extract 的:", have, "/", len(scope))
# 11 条 source_level 空
print("source_level 空:", [r["name"] for r in scope if r["source_level"] is None or not str(r["source_level"]).strip()])
# 待删概念页候选
import importlib.util
print("--- 名字像概念/系统 的候选 ---")
kw = re.compile(r"system|warfare|doctrine|concept|tactic|phases|lock-on|guidance|theory", re.I)
cand = [r for r in scope if kw.search(r["name"]) or kw.search(r.get("alias") or "")]
for r in cand:
    print("  ", r["name"], "|", r["alias"], "|", r["category"], "|", r["source_level"])
print("候选数:", len(cand))
