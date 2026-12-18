# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])
for r in core.rows('SELECT source_level, COUNT(*) n FROM weapon_models GROUP BY 1'):
    print('   src', r['source_level'], r['n'])
print('high sample:')
for r in core.rows('SELECT name, category, country FROM weapon_models WHERE source_level=? LIMIT 6', ('high',)):
    print('   ', r['name'], '|', r['category'], '|', r['country'])