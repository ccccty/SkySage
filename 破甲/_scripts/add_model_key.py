# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, weapons
cols = {r['name'] for r in core.rows('PRAGMA table_info(weapon_models)')}
if 'model_key' not in cols:
    with core.connect() as conn:
        conn.execute('ALTER TABLE weapon_models ADD COLUMN model_key TEXT')
    print('added model_key')
rows = core.rows('SELECT id, name FROM weapon_models')
n = 0
for r in rows:
    key = weapons._viewer_key(r['name'] or '')
    if key:
        core.execute('UPDATE weapon_models SET model_key=? WHERE id=?', (key, r['id']))
        n += 1
print('backfilled model_key', n)
for r in core.rows('SELECT name, model_key FROM weapon_models WHERE model_key IS NOT NULL ORDER BY model_key'):
    print('  ', r['model_key'], '|', r['name'])