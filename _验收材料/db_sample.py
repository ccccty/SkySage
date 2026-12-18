import sqlite3, json
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p); con.row_factory=sqlite3.Row
cur = con.cursor()
for t in ["projects","datasets","sources","intel_imports","items","documents","manuscripts","artifacts","workflow_outputs","jobs","runs","weapon_taxonomy","portal_report_editions","research_events","evidence"]:
    print("="*80); print("TABLE", t)
    cur.execute(f"PRAGMA table_info({t})")
    cols = [r[1] for r in cur.fetchall()]
    print("COLS:", ", ".join(cols))
    cur.execute(f"select * from {t} limit 3")
    for r in cur.fetchall():
        d = dict(r)
        s = json.dumps(d, ensure_ascii=False)
        print(s[:1200])
