# -*- coding: utf-8 -*-
import io, sys, os
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
p = os.path.join(ROOT, 'backend', 'weapons.py')
s = io.open(p, encoding='utf-8').read()
s = s.replace("('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首', 'iskander'), ('伊斯坎德尔', 'iskander'),",
              "('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首导弹', 'iskander'), ('伊斯坎德尔', 'iskander'),")
# listing 增加 has_model 过滤
s = s.replace("def listing(q: str = '', category: str = '', country: str = '', level: str = '',",
              "def listing(q: str = '', category: str = '', country: str = '', level: str = '', has_model: str = '',")
s = s.replace("""    if level:
        where.append('category_level = ?')
        args.append(level)""",
"""    if level:
        where.append('category_level = ?')
        args.append(level)
    if has_model:
        where.append(\"COALESCE(model_key,'') <> ''\")
")
s = s.replace("'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary')},",
              "'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary', 'model_key')},")
s = s.replace("'SELECT id, name, alias, category, country, docs_count, parts_count, meta, '",
              "'SELECT id, name, alias, category, country, docs_count, parts_count, meta, model_key, '")
# 分面：有模型计数
s = s.replace("""        'level': [{'name': r['category_level'] or 'other', 'count': r['n']} for r in core.rows(
            'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],""",
"""        'level': [{'name': r['category_level'] or 'other', 'count': r['n']} for r in core.rows(
            'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],
        'modeled': _count(\"SELECT COUNT(*) n FROM weapon_models WHERE COALESCE(model_key,'') <> ''\"),""")
# detail 优先用列
s = s.replace("'model_key': _viewer_key(row['name']),", "'model_key': row.get('model_key') or _viewer_key(row['name']),")
io.open(p, 'w', encoding='utf-8').write(s)
print('has_model patched:', 'has_model' in s, 'modeled' in s)
# 重新回填
from backend import core
core.execute(\"UPDATE weapon_models SET model_key=NULL\")
import importlib
from backend import weapons as w2
importlib.reload(w2)
n = 0
for row in core.rows('SELECT id, name FROM weapon_models'):
    key = w2._viewer_key(row['name'] or '')
    if key:
        core.execute('UPDATE weapon_models SET model_key=? WHERE id=?', (key, row['id']))
        n += 1
print('re-backfilled', n)
for r in core.rows('SELECT model_key, name FROM weapon_models WHERE model_key IS NOT NULL ORDER BY model_key'):
    print('  ', r['model_key'], '|', r['name'])