# -*- coding: utf-8 -*-
import json, sys, pathlib, sqlite3, re, collections
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
print("== 名字含 萨德/THAAD/战斧/Tomahawk/飞毛腿/Scud/爱国者 ==")
for r in rows:
    b = (r["name"] or "") + " " + (r["alias"] or "")
    if re.search(r"萨德|薩德|THAAD|战斧|戰斧|Tomahawk|飞毛腿|飛毛腿|Scud|爱国者|愛國者|Patriot", b, re.I):
        print("  ", r["name"], "|", r["alias"], "|", r["category_level"], "|", G.meta_of(r).get("source"), "|", (r["summary"] or "")[:30])
TOK = re.compile(r"[a-z0-9][a-z0-9\-]{3,}")
STOP = {"missile","missiles","class","system","family","series","aircraft","tank","ship","helicopter",
        "fighter","bomber","destroyer","frigate","submarine","carrier","weapon","weapons","vehicle",
        "type","anti","surface","launch","launched","attack","naval","guided","defense"}
def toks(r):
    s = ((r["alias"] or "") + " " + (G.meta_of(r).get("title_en") or "")).lower()
    out = set()
    for t in TOK.findall(s):
        for part in t.split("-"):
            if part not in STOP and not part.isdigit() and len(part) >= 4:
                out.add(part)
    return out
scr = [r for r in rows if G.meta_of(r).get("source") == "catalog_scraper"]
scope = [r for r in rows if G.is_scope(r)]
idx = collections.defaultdict(list)
for r in scr:
    for t in toks(r):
        idx[t].append(r)
seen = set()
print("\n== scope×scraper 高重合候选 ==")
for r in scope:
    ts = toks(r)
    hit = collections.Counter()
    for t in ts:
        for o in idx.get(t, []):
            hit[o["id"]] += 1
    for oid, n in hit.most_common(3):
        if n >= 1:
            o = next(x for x in scr if x["id"] == oid)
            shared = sorted(ts & toks(o))
            if len(shared) >= 1 and (sum(len(s) for s in shared) >= 6):
                key = (r["id"], oid)
                if key in seen: continue
                seen.add(key)
                print("  %-38s | %-34s <-> %-34s | %-30s | shared=%s" % (r["name"], r["alias"], o["name"], o["alias"], shared))
