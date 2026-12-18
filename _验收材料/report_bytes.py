import sqlite3
con=sqlite3.connect(r"D:\work\天穹谋断\runtime\platform.sqlite3")
cur=con.cursor()
print("report bytes:", cur.execute("select count(*), sum(length(cast(m.content as blob))) from portal_report_editions e join manuscripts m on m.id=e.manuscript_id where e.is_current=1").fetchone())
print("report bytes all editions:", cur.execute("select count(*), sum(length(cast(m.content as blob))) from portal_report_editions e join manuscripts m on m.id=e.manuscript_id").fetchone())
