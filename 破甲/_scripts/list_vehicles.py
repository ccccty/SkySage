# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
for lvl in ('tank','ship','aircraft'):
    print('==', lvl)
    for r in core.rows('SELECT id, name, category, country FROM weapon_models WHERE category_level=? ORDER BY name LIMIT 8', (lvl,)):
        print('  ', r['id'], '|', r['name'], '|', r['category'], '|', r['country'])
pats = ['%F-35%', '%Abrams%', '%Burke%', '%T-90%', '%Raider%']
for pat in pats:
    rows = core.rows('SELECT id, name FROM weapon_models WHERE name LIKE ? OR alias LIKE ? LIMIT 2', (pat, pat))
    print(' ', pat, '->', [(x['id'], x['name']) for x in rows])