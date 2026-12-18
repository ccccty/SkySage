# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
for pat in ['%M1A2%', '%F-35%', '%Burke%', '%T-90%', '%B-21%', '%Ford%', '%艾布拉姆斯%', '%伯克%']:
    rows = core.rows('SELECT id, name, category, country, category_level, source_level FROM weapon_models WHERE name LIKE ? LIMIT 2', (pat,))
    if rows:
        print(pat, '->', json.dumps(rows, ensure_ascii=False))
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])