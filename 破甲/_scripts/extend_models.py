# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
cols = {r['name'] for r in core.rows('PRAGMA table_info(weapon_models)')}
add = [
    ('category_level', 'TEXT'),
    ('source_level', 'TEXT'),
    ('source_url', 'TEXT'),
    ('service_year', 'INTEGER'),
    ('origin', 'TEXT'),
    ('summary', 'TEXT'),
]
with core.connect() as conn:
    for name, typ in add:
        if name not in cols:
            conn.execute('ALTER TABLE weapon_models ADD COLUMN %s %s' % (name, typ))
            print('added', name)
cols2 = [r['name'] for r in core.rows('PRAGMA table_info(weapon_models)')]
print('columns:', cols2)
# 给现有 16 条回填类别
core.execute("UPDATE weapon_models SET category_level='missile' WHERE category_level IS NULL")
print('backfilled missiles:', core.one("SELECT COUNT(*) n FROM weapon_models WHERE category_level='missile'")['n'])
for r in core.rows("SELECT name, category, country FROM weapon_models ORDER BY docs_count DESC LIMIT 6"):
    print('  ', r['name'], '|', r['category'], '|', r['country'])