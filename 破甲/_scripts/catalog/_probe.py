# -*- coding: utf-8 -*-
import sqlite3, json, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
c = sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3")
c.row_factory = sqlite3.Row
print("== columns ==")
print([r[1] + ":" + r[2] for r in c.execute("PRAGMA table_info(weapon_models)")])
rows = [dict(r) for r in c.execute("select * from weapon_models")]
def src(r):
    try:
        m = json.loads(r["meta"] or "{}")
    except Exception:
        m = {}
    return m.get("source")
by = collections.Counter(src(r) for r in rows)
print("== meta.source 分布 ==", dict(by))
wiki = [r for r in rows if src(r) == "wikipedia"]
manual = [r for r in rows if src(r) in (None, "manual-core")]
print("wikipedia:", len(wiki), " manual-core/None:", len(manual))
print("== wikipedia 样例 6 条 ==")
for r in wiki[:6]:
    print(json.dumps(r, ensure_ascii=False, indent=1))
print("== manual-core / None 全部 ==")
for r in manual:
    print(json.dumps(r, ensure_ascii=False))
