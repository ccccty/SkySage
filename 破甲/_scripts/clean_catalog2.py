# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
cats = ['反坦克导弹','弹道导弹','巡航导弹','空空导弹','防空导弹','反舰导弹','战斗机','轰炸机','直升机','驱逐舰','航空母舰','主战坦克']
removed = 0
for c in cats:
    rows = core.rows('SELECT id FROM weapon_models WHERE name=? AND source_level=?', (c, 'medium'))
    for r in rows:
        core.execute('DELETE FROM weapon_models WHERE id=?', (r['id'],))
        removed += 1
print('removed category-name rows', removed)
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])
for r in core.rows('SELECT source_level, COUNT(*) n FROM weapon_models GROUP BY 1'):
    print('   src', r['source_level'], r['n'])