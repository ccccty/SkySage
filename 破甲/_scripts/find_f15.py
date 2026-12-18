# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
for pat in ('%F-15%', '%F-16%', '%F-22%', '%Su-27%', '%T-90%'):
    rows = core.rows('SELECT id, name, category FROM weapon_models WHERE name LIKE ? LIMIT 3', (pat,))
    print(pat, '->', [(x['id'], x['name']) for x in rows])