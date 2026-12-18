# -*- coding: utf-8 -*-
import json, sys, pathlib, sqlite3, re, collections
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\work\天穹谋断")
c = sqlite3.connect(str(ROOT/"runtime"/"platform.sqlite3")); c.row_factory = sqlite3.Row
rows = [dict(r) for r in c.execute("select * from weapon_models order by name")]
def meta(r):
    try: return json.loads(r["meta"] or "{}")
    except Exception: return {}
scope = [r for r in rows if meta(r).get("source") != "catalog_scraper"]
out = []
for r in scope:
    m = meta(r)
    out.append(f'{r["name"]}\t{r["alias"]}\t{r["category"]}\t{r["category_level"]}\t{r["country"]}\t{r["source_level"]}\t{r["service_year"]}\tlen={len(r["summary"] or "")}\t{m.get("source")}\t{len(r["params"] or "")}')
p = ROOT/"破甲"/"_data"/"catalog_scope_dump.tsv"
p.write_text("\n".join(out), encoding="utf-8")
print("wrote", p, len(out))
# 重复候选：按 alias 归一化
def norm(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\b(the|class|type)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()
byn = collections.defaultdict(list)
for r in scope:
    for key in {norm(r["alias"]), norm(meta(r).get("title_en"))}:
        if key: byn[key].append(r)
print("--- scope 内部同 key 组 ---")
for k, v in byn.items():
    if len(v) > 1:
        print("  ", k, "->", [x["name"] for x in v])
print("--- scope 与 scraper 行同 key（跨源重复）---")
scr = [r for r in rows if meta(r).get("source") == "catalog_scraper"]
sm = collections.defaultdict(list)
for r in scr:
    sm[norm(r["alias"])].append(r)
    sm[norm(meta(r).get("kw"))].append(r)
hits = 0
for r in scope:
    for key in {norm(r["alias"]), norm(meta(r).get("title_en"))}:
        if key and key in sm:
            hits += 1
            print("  ", r["name"], "|", r["alias"], " <-> ", sm[key][0]["name"], "|", sm[key][0]["alias"])
            break
print("跨源重复命中:", hits)
