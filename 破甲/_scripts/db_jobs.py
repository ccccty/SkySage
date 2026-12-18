import sqlite3, json
p=r'D:\work\天穹谋断\runtime\platform.sqlite3'
con=sqlite3.connect(p); con.row_factory=sqlite3.Row; cur=con.cursor()
print('== jobs schema ==')
for r in cur.execute('PRAGMA table_info(jobs)'): print('  ',r[1],r[2])
print('== jobs kinds ==')
for r in cur.execute('select kind,status,count(*) from jobs group by 1,2'): print('  ',tuple(r))
print('== sample job ==')
r=cur.execute("select * from jobs where status='SUCCEEDED' limit 1").fetchone()
if r: 
    d=dict(r)
    for k,v in d.items(): print('  ',k,'=',str(v)[:120])
print('== artifacts schema ==')
for r in cur.execute('PRAGMA table_info(artifacts)'): print('  ',r[1],r[2])
con.close()