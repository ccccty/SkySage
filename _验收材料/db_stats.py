import sqlite3, json, os
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p); con.row_factory = sqlite3.Row
cur = con.cursor()
def q(sql):
    cur.execute(sql)
    return [dict(r) for r in cur.fetchall()]
print("KIND documents:", q("select kind, count(*) n from documents group by kind order by n desc"))
print("KIND versions:", q("select count(*) n from document_versions"))
print("projects:", q("select project_id, count(*) n from documents group by project_id"))
print("sources kind:", q("select kind, count(*) n from sources group by kind"))
print("sources sample:", q("select name,url,kind from sources limit 30"))
print("weapon docs by level1:", q("select substr(tax_path,1,80) p, count(*) n from weapon_docs group by substr(tax_path,1,80) order by n desc limit 10") if False else "")
# schema of document_versions, weapon_docs, weapon_models, weapon_news, weapon_pages
for t in ["document_versions","weapon_docs","weapon_models","weapon_news","weapon_pages","weapon_params","translations","manuscript_versions"]:
    print("="*70); print(t)
    cur.execute(f"PRAGMA table_info({t})")
    print("COLS:", [r[1] for r in cur.fetchall()])
    cur.execute(f"select * from {t} limit 2")
    for r in cur.fetchall():
        print(json.dumps(dict(r), ensure_ascii=False)[:800])
