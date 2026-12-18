import sqlite3, datetime, os
for p in [r'D:\work\天穹谋断\engines\sourcing\data\sourcing.db', r'D:\work\天穹谋断\runtime\verification\platform.sqlite3']:
    print('=====', p, os.path.getmtime(p))
    if not os.path.exists(p): print('  missing'); continue
    con=sqlite3.connect(p); cur=con.cursor()
    for (t,) in cur.execute("select name from sqlite_master where type='table' order by name"):
        try: n=cur.execute(f'select count(*) from \"{t}\"').fetchone()[0]
        except Exception: n='?'
        print(f'   {t:34s} {n}')
    con.close()