import sqlite3
c=sqlite3.connect(r'D:\work\天穹谋断\runtime\platform.sqlite3')
print('intelligence manuscripts:', c.execute("select count(*) from manuscripts where kind='intelligence'").fetchone()[0])
print('editions current:', c.execute('select count(*) from portal_report_editions where is_current=1').fetchone()[0])
print('research-sourced:', c.execute("select count(*) from manuscripts where kind='intelligence' and json_extract(metadata,'$.source')='专题研判'").fetchone()[0])