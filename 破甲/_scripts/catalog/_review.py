# -*- coding: utf-8 -*-
import json, sys, pathlib, sqlite3
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\work\天穹谋断")
p = json.loads((ROOT/"破甲"/"_data"/"catalog_governance_plan.json").read_text(encoding="utf-8"))
c = sqlite3.connect(str(ROOT/"runtime"/"platform.sqlite3")); c.row_factory = sqlite3.Row
cur = {r["name"]: r["summary"] for r in c.execute("select name, summary from weapon_models")}
out = []
out.append("## 删除 %d 条" % len(p["concepts"]))
out.append(" / ".join(n for n, w in p["concepts"]))
out.append("\n## 去重 %d 组" % len(p["dedupe"]))
for k, keep, drop in p["dedupe"]:
    out.append("  key=%s  keep=%s  drop=%s" % (k, keep, drop))
out.append("\n## 摘要重写 %d（旧 -> 新）" % len(p["summary"]))
for i, (n, oldlen, new, h) in enumerate(p["summary"]):
    old = (cur.get(n) or "").replace("\n", " ")
    out.append("%3d. %s [%s %d->%d]" % (i + 1, n, h, oldlen, len(new)))
    out.append("     旧: %s" % old[:110])
    out.append("     新: %s" % new)
(ROOT/"破甲"/"_data"/"gov_review.md").write_text("\n".join(out), encoding="utf-8")
print("wrote")
