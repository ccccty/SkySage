# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\fix_summary2.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("WHERE m.kind IN ('intelligence','proposal')", "WHERE m.kind='intelligence'")
s = s.replace("rows = core.rows(\"SELECT m.id, m.content, m.title FROM manuscripts m WHERE m.kind IN ('intelligence','proposal')\")",
              "rows = core.rows(\"SELECT m.id, m.content, m.title FROM manuscripts m WHERE m.kind='intelligence'\")")
io.open(p, 'w', encoding='utf-8').write(s)
print('scoped to intelligence only')
