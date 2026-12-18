# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
print('== documents 匹配率（按型号中文名）==')
for m in core.rows("SELECT name FROM weapon_models ORDER BY docs_count DESC LIMIT 16"):
    key = m['name'].split(' ')[-1]
    n = core.one("SELECT COUNT(*) n FROM documents WHERE title LIKE ?", ('%'+key+'%',))['n']
    print(' ', m['name'], '->', n)
print('== 抽样：含萨德的情报标题 ==')
for r in core.rows("SELECT title FROM documents WHERE title LIKE '%萨德%' LIMIT 3"):
    print('  -', r['title'][:60])
