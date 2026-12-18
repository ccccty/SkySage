import sqlite3, os, json
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p)
cur = con.cursor()
cur.execute("select name, type from sqlite_master where type in ('table','view') order by name")
items = cur.fetchall()
print("TABLES:", len(items))
for name,typ in items:
    try:
        cur.execute(f'select count(*) from "{name}"')
        n = cur.fetchone()[0]
    except Exception as e:
        n = str(e)
    print(f"{name}\t{n}")
