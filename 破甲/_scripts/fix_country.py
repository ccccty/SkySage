# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
FIX = [('Ka-20', '苏联'), ('WS-51', '英国'), ('天馬飛彈', '中国台湾')]
for pat, country in FIX:
    rows = core.rows('SELECT id, name, country FROM weapon_models WHERE name LIKE ?', ('%' + pat + '%',))
    for r in rows:
        core.execute('UPDATE weapon_models SET country=?, origin=? WHERE id=?', (country, country, r['id']))
        print('fixed', r['name'], r['country'], '->', country)
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])
for r in core.rows('SELECT source_level, COUNT(*) n FROM weapon_models GROUP BY 1'):
    print('   src', r['source_level'], r['n'])