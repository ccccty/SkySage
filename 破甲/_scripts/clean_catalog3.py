# -*- coding: utf-8 -*-
import sys, os, re
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
PAT = re.compile(r'\b(by country|by type|systems?\b|in fiction|in popular culture|list of|category)', re.I)
rows = core.rows('SELECT id, name, summary, docs_count FROM weapon_models')
removed = []
for r in rows:
    name = r['name'] or ''
    if r['docs_count'] and r['docs_count'] > 0:
        continue
    if PAT.search(name):
        resp = core.rows('SELECT COUNT(*) n FROM weapon_doc_models WHERE model_id=?', (r['id'],))
        if resp and resp[0]['n']:
            continue
        core.execute('DELETE FROM weapon_models WHERE id=?', (r['id'],))
        removed.append(name)
print('removed', len(removed), removed[:12])
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])