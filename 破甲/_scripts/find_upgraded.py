# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
rows = core.rows("""SELECT m.id, m.title, json_extract(m.metadata,'$.source') src FROM manuscripts m
 WHERE m.kind='intelligence' AND m.title LIKE '%波罗的海%' LIMIT 3""")
print(json.dumps(rows, ensure_ascii=False))
rows2 = core.rows("""SELECT m.id, m.title FROM manuscripts m
 WHERE m.kind='intelligence' AND m.title LIKE '%滑翔体的产能%' LIMIT 2""")
print(json.dumps(rows2, ensure_ascii=False))
