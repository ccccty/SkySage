# -*- coding: utf-8 -*-
import sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

BAD_WORDS = ['operations during', 'Coalition', 'countermeasure', 'Report', 'naval vessel',
 'Design and', 'Assembly ship', 'Air superiority', 'Anti-tank helicopter', 'Fleet carrier',
 'Carrier aircraft', 'Armed flight deck', 'flight deck', 'Arresting Gear', 'Launch System',
 'concept', 'History of', 'List of', 'Doctrine', 'Strategy', 'Defence of', 'Defense of',
 'Missile defense', 'Missile Defence', 'Arms control', 'Nuclear strategy', 'capability of']

rows = core.rows('SELECT id, name, summary FROM weapon_models WHERE source_level=?', ('medium',))
removed = 0
for r in rows:
    name = (r['name'] or '')
    summ = (r['summary'] or '')
    hit = any(w.lower() in name.lower() for w in BAD_WORDS)
    if hit or summ.startswith('This article') or summ.startswith('This is') or len(summ) < 12:
        core.execute('DELETE FROM weapon_models WHERE id=?', (r['id'],))
        removed += 1
print('removed', removed)
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])
print('== random sample ==')
for r in core.rows('SELECT name, category, country, summary FROM weapon_models WHERE source_level=? ORDER BY RANDOM() LIMIT 6', ('medium',)):
    print('  ', r['name'], '|', r['category'], '|', r['country'], '|', (r['summary'] or '')[:46])