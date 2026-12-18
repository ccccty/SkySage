# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, weapons
core.execute("UPDATE weapon_models SET model_key=NULL")
n = 0
for row in core.rows('SELECT id, name FROM weapon_models'):
    key = weapons._viewer_key(row['name'] or '')
    if key:
        core.execute('UPDATE weapon_models SET model_key=? WHERE id=?', (key, row['id']))
        n += 1
print('backfilled', n)
for r in core.rows('SELECT model_key, name FROM weapon_models WHERE model_key IS NOT NULL ORDER BY model_key, name'):
    print('  ', r['model_key'], '|', r['name'])