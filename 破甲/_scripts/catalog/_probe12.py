# -*- coding: utf-8 -*-
import sys, pathlib, re, collections, urllib.parse
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
def urlkey(u):
    if not u: return ""
    u = urllib.parse.unquote(u).lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"[?#].*$", "", u)
    u = u.rstrip("/")
    m = re.match(r"([a-z.]+)/wiki/(.+)$", u)
    if m:
        return m.group(1) + "/" + m.group(2).replace("_", " ").replace("-", " ")
    return u
by = collections.defaultdict(list)
for r in rows:
    k = urlkey(r["source_url"])
    if k: by[k].append(r)
print("== source_url 相同但不同 name 的组 ==")
n = 0
for k, v in by.items():
    names = {x["name"] for x in v}
    if len(names) > 1:
        n += 1
        print("  ", k)
        for x in v:
            print("      -", x["name"], "|", x["alias"], "|", G.meta_of(x).get("source"), "|", x["category_level"])
print("组数:", n)
