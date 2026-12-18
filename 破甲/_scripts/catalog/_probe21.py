# -*- coding: utf-8 -*-
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
cjk = re.compile(r"[\u4e00-\u9fff]")
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
eng = [r for r in rows if G.is_scope(r) and r["summary"] and len(cjk.findall(r["summary"])) < 3]
print("非 scraper 中英文摘要:", len(eng))
for r in eng:
    print("  %-30s %2d %s" % (r["name"], len(r["summary"]), r["summary"][:70]))
