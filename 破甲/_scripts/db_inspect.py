import sqlite3, os, json
p=r'D:\work\天穹谋断\runtime\platform.sqlite3'
con=sqlite3.connect(p)
cur=con.cursor()
cur.execute("select name from sqlite_master where type='table' order by name")
tables=[r[0] for r in cur.fetchall()]
print('TABLES', len(tables))
for t in tables:
    try:
        n=cur.execute(f'select count(*) from \"{t}\"').fetchone()[0]
    except Exception as e:
        n='?'
    print(f'  {t:32s} {n}')
print('--- schema of key tables ---')
for t in tables:
    if any(k in t.lower() for k in ['intel','article','item','source','content','doc']):
        print()
        print('##',t)
        for row in cur.execute(f'PRAGMA table_info(\"{t}\")'):
            print('   ',row[1],row[2],'notnull' if row[3] else '')
con.close()