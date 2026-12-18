# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

drop = ['GPS/INS', 'SINS/CNS', 'AIR-TO-AIR', 'T-S']
for code in drop:
    row = core.one("SELECT id FROM weapon_models WHERE name=? AND json_extract(meta,'$.source')='extracted'", (code,))
    if row:
        core.execute('DELETE FROM weapon_doc_models WHERE model_id=?', (row['id'],))
        core.execute('DELETE FROM weapon_parts WHERE model_id=?', (row['id'],))
        core.execute('DELETE FROM weapon_models WHERE id=?', (row['id'],))
print('models now', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
print([r['name'] for r in core.rows('SELECT name FROM weapon_models ORDER BY docs_count DESC')])
# 新闻匹配：用中文尾词
for m in core.rows("SELECT id, name, alias FROM weapon_models WHERE docs_count >= 4"):
    key = m['name'].split(' ')[-1] if m['name'] else ''
    n = core.one("SELECT COUNT(*) n FROM weapon_news WHERE title LIKE ? OR summary LIKE ?", ('%'+key+'%', '%'+key+'%'))['n']
    print(' ', m['name'], '| 关键词', key, '| 匹配动态', n)
