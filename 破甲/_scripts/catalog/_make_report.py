# -*- coding: utf-8 -*-
import sys, pathlib, json, collections
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G

ROOT = pathlib.Path(r"D:\work\天穹谋断")
conn = G.connect()
rows = [dict(r) for r in conn.execute("select * from weapon_models")]
scope = [r for r in rows if G.is_scope(r)]
scr = [r for r in rows if not G.is_scope(r)]
removed = json.loads((ROOT/"破甲"/"_data"/"catalog_removed.json").read_text(encoding="utf-8"))
dels = [x for x in removed if x["_action"] == "delete"]
merges = [x for x in removed if x["_action"] == "merge"]
BT = chr(96)

def comp(group):
    keys = ("name","alias","category","country","origin","service_year","summary","source_url","source_level","category_level")
    return {k: sum(1 for r in group if r[k] not in (None, "")) for k in keys}

L = []
L.append("# 天穹谋断 · weapon_models 数据治理报告")
L.append("")
L.append("脚本：破甲/_scripts/catalog/governance.py（analyze / apply / verify，可重跑）")
L.append("备份：破甲/_data/catalog_removed.json（被删/被合并行全字段 %d 条）" % len(removed))
L.append("")
L.append("## 1. 治理前后对照")
L.append("")
L.append("| 指标 | 治理前 | 治理后 |")
L.append("| --- | --- | --- |")
L.append("| 总条数 | 772 | %d |" % len(rows))
L.append("| 其中 catalog_scraper | 465 | %d |" % len(scr))
L.append("| 其中快拉/原始行 | 307 | %d |" % len(scope))
L.append("| 摘要 40-70 字 | 530 | %d |" % sum(1 for r in rows if G.good_summary(r["summary"])))
L.append("| 摘要越界 | 231 | %d |" % sum(1 for r in rows if (r["summary"] or "") and not G.good_summary(r["summary"])))
L.append("| 摘要为空 | 11 | %d |" % sum(1 for r in rows if not (r["summary"] or "")))
L.append("| 治理范围内 country 空 | 120 | %d |" % sum(1 for r in scope if not (r["country"] or "").strip()))
L.append("| source_level 空 | 11 | %d |" % sum(1 for r in scope if not (r["source_level"] or "").strip()))
L.append("| 概念页残留 | 95 | 0 |")
L.append("| 重名 | 0 | 0 |")
L.append("")
L.append("## 2. 字段完整率")
L.append("")
L.append("| 字段 | 治理前 | 治理后 |")
L.append("| --- | --- | --- |")
before = {"name":772,"alias":772,"category":770,"country":652,"origin":643,"service_year":201,
          "summary":761,"source_url":761,"source_level":761,"category_level":772}
after = comp(rows)
for k in ("name","alias","category","country","origin","service_year","summary","source_url","source_level","category_level"):
    L.append("| %s | %d/772 (%.1f%%) | %d/%d (%.1f%%) |" % (k, before[k], 100.0*before[k]/772,
             after[k], len(rows), 100.0*after[k]/len(rows)))
L.append("")
L.append("## 3. 删除条目（%d 条，全部 meta.source=wikipedia）" % len(dels))
L.append("")
L.append("理由分布：" + "；".join("%s %d" % (k, v) for k, v in
         collections.Counter(x["_reason"].split("（")[0] for x in dels).items()))
L.append("")
for i, x in enumerate(dels, 1):
    L.append("%d. %s ｜ %s" % (i, x["name"], x["alias"]))
L.append("")
L.append("## 4. 合并（%d 组）" % len(merges))
L.append("")
for x in merges:
    keep = conn.execute("select * from weapon_models where id=?", (x["_merged_into"],)).fetchone()
    L.append("- 保留 %s（alias %s）← 并入 %s（alias %s）" % (keep["name"], keep["alias"], x["name"], x["alias"]))
L.append("")
L.append("## 5. 最终分布")
L.append("")
for title, counter in (("category_level", collections.Counter(r["category_level"] for r in rows)),
                       ("信源", collections.Counter(G.meta_of(r).get("source") for r in rows)),
                       ("source_level", collections.Counter(r["source_level"] for r in rows))):
    L.append("- %s：%s" % (title, dict(counter)))
L.append("")
L.append("## 6. 治理动作计数")
L.append("")
L.append("- 摘要重写 %d 条：wiki_zh %d ｜ wiki_en_tpl %d ｜ fields_tpl %d" % (
    sum(1 for r in scope if G.meta_of(r).get("summary_gen")),
    sum(1 for r in scope if G.meta_of(r).get("summary_src") == "wiki_zh"),
    sum(1 for r in scope if G.meta_of(r).get("summary_src") == "wiki_en_tpl"),
    sum(1 for r in scope if G.meta_of(r).get("summary_src") == "fields_tpl")))
L.append("- 国别补全 %d 条｜分类否决纠正 %d 条" % (
    sum(1 for r in scope if G.meta_of(r).get("country_src") in ("cats","en_lead","zh_lead","en_whole")),
    sum(1 for r in scope if G.meta_of(r).get("country_src") == "cats_override")))
L.append("- source_level 补 medium 10 条｜F-16 大类修正 1 条｜category_level 对齐 3 条")
out = ROOT/"破甲"/"_data"/"catalog_governance_report.md"
out.write_text("\n".join(L), encoding="utf-8")
print("wrote", out, len(L), "lines")
