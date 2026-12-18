# -*- coding: utf-8 -*-
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
CO = ("美国","俄罗斯","苏联","中国","英国","法国","德国","日本","韩国","以色列","伊朗","土耳其",
      "印度","瑞典","波兰","加拿大","南非","越南","台湾","澳大利亚","西班牙","瑞士","荷兰","巴西")
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
n = 0
for r in rows:
    if not G.is_scope(r):
        continue
    s = r["summary"] or ""
    m = re.match(r"^([^，]{2,6})，(.*)$", s)
    if m and m.group(1) in CO and r["name"][:3] in m.group(2):
        n += 1
        if n <= 10:
            print("  ", r["name"], "|", s[:52])
print("总数:", n)
