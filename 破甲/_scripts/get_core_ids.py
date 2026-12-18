# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
for pat in ('%F-35A%','%M1A2%','%伯克%','%T-90M%','%B-21%','%福特级%'):
    rows = core.rows('SELECT id, name FROM weapon_models WHERE name LIKE ? LIMIT 2', (pat,))
    print(pat, '->', [(x['id'], x['name']) for x in rows])