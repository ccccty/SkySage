# -*- coding: utf-8 -*-
"""把七部的快速飞行器知识库并入平台：武器型号 / 技术环节 / 文献 / 动态。"""
import sys, os, json, sqlite3, hashlib
from datetime import datetime, timezone

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

SRC = os.path.join(ROOT, '七部', '_fvdb.json')
D = json.load(open(SRC, encoding='utf-8'))
now = core.now()

DDL = """
CREATE TABLE IF NOT EXISTS weapon_models(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, alias TEXT, category TEXT, country TEXT,
  docs_count INTEGER DEFAULT 0, parts_count INTEGER DEFAULT 0, meta TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS weapon_taxonomy(
  code TEXT PRIMARY KEY, name TEXT NOT NULL, level INTEGER NOT NULL, parent TEXT, path TEXT, docs_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS weapon_parts(
  id TEXT PRIMARY KEY, model_id TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL,
  level1 TEXT, level2 TEXT, docs_count INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_parts_model ON weapon_parts(model_id);
CREATE TABLE IF NOT EXISTS weapon_docs(
  id TEXT PRIMARY KEY, title TEXT, doi TEXT, category TEXT, equip TEXT, platform TEXT,
  country TEXT, year INTEGER, lang TEXT, abstract TEXT, chars INTEGER, outlet TEXT, meta TEXT);
CREATE INDEX IF NOT EXISTS ix_docs_cat ON weapon_docs(category);
CREATE TABLE IF NOT EXISTS weapon_doc_models(
  doc_id TEXT NOT NULL, model_id TEXT NOT NULL, PRIMARY KEY(doc_id, model_id));
CREATE INDEX IF NOT EXISTS ix_docmodel_model ON weapon_doc_models(model_id);
CREATE TABLE IF NOT EXISTS weapon_news(
  id TEXT PRIMARY KEY, title TEXT, url TEXT, source TEXT, published_at TEXT, summary TEXT,
  category TEXT, lang TEXT, meta TEXT);
CREATE TABLE IF NOT EXISTS weapon_params(
  id TEXT PRIMARY KEY, model_id TEXT NOT NULL, name TEXT NOT NULL, value TEXT, unit TEXT,
  source_doc TEXT, confidence REAL DEFAULT 0, meta TEXT);
CREATE INDEX IF NOT EXISTS ix_params_model ON weapon_params(model_id);
"""

with core.connect() as conn:
    conn.executescript(DDL)

def norm(s):
    return (s or '').strip()

# 1) 分类树
paths = D.get('paths') or {}
nodes = D.get('nodes') or {}
counts = D.get('counts') or {}
tax_rows = 0
with core.connect() as conn:
    for code, path in paths.items():
        lvl = code.count('.') + 1
        parent = code.rsplit('.', 1)[0] if '.' in code else None
        name = nodes.get(code) or (path[-1] if path else code)
        conn.execute("INSERT OR REPLACE INTO weapon_taxonomy VALUES(?,?,?,?,?,?)",
                     (code, name, lvl, parent, ' / '.join(path or []), int(counts.get(code, 0))))
        tax_rows += 1

# 2) 型号 + 部件分布
model_rows = 0
part_rows = 0
with core.connect() as conn:
    for m in D.get('models') or []:
        mid = 'wm_' + hashlib.md5((m.get('n') or '').encode('utf-8')).hexdigest()[:12]
        l3 = m.get('l3') or []
        meta = {'l3': l3, 'eqs': m.get('eqs') or [], 'kw': m.get('kw'), 'ids_count': len(m.get('ids') or [])}
        conn.execute("INSERT OR REPLACE INTO weapon_models VALUES(?,?,?,?,?,?,?,?,?)",
                     (mid, norm(m.get('n')), norm(m.get('kw')), norm(m.get('eq')), norm(m.get('ctry')),
                      int(m.get('c') or 0), len(l3), core.dump(meta), now))
        model_rows += 1
        for code, cnt in l3:
            path = paths.get(code) or []
            l1 = path[0] if len(path) > 0 else ''
            l2 = path[1] if len(path) > 1 else ''
            name = nodes.get(code) or (path[-1] if path else code)
            conn.execute("INSERT OR REPLACE INTO weapon_parts VALUES(?,?,?,?,?,?,?)",
                         ('wp_%s_%s' % (mid[3:], code.replace('.', '')), mid, code, name, l1, l2, int(cnt)))
            part_rows += 1

# 3) 文献
doc_rows = 0
doc_model_rows = 0
with core.connect() as conn:
    for it in D.get('items') or []:
        meta = {k: it.get(k) for k in ('st', 'sc', 'ys', 'rs', 'ss', 'vn', 'cc', 'fg', 'oc') if it.get(k) not in (None, '')}
        conn.execute("INSERT OR REPLACE INTO weapon_docs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (norm(it.get('i')), norm(it.get('t')), norm(it.get('s')), norm(it.get('c')),
                      ','.join(it.get('e') or []), ','.join(it.get('p') or []), ','.join(it.get('y') or []),
                      int(it.get('yr') or 0) or None, norm(it.get('lg')), norm(it.get('n')),
                      int(it.get('ch') or 0), norm(it.get('oc') or it.get('vn')), core.dump(meta)))
        doc_rows += 1
    for m in D.get('models') or []:
        mid = 'wm_' + hashlib.md5((m.get('n') or '').encode('utf-8')).hexdigest()[:12]
        for did in m.get('ids') or []:
            conn.execute("INSERT OR IGNORE INTO weapon_doc_models VALUES(?,?)", (norm(did), mid))
            doc_model_rows += 1

# 4) 动态
news_rows = 0
with core.connect() as conn:
    for n in D.get('news') or []:
        meta = {k: n.get(k) for k in ('dom', 'ch', 'ck', 'tp', 'e', 'y', 'kw', 'ts') if n.get(k) not in (None, '', [])}
        conn.execute("INSERT OR REPLACE INTO weapon_news VALUES(?,?,?,?,?,?,?,?,?)",
                     (norm(n.get('i')), norm(n.get('t')), norm(n.get('u')), norm(n.get('s')),
                      norm(n.get('ds')), norm(n.get('ab')), norm(n.get('c')), norm(n.get('lg')), core.dump(meta)))
        news_rows += 1

print(json.dumps({'taxonomy': tax_rows, 'models': model_rows, 'parts': part_rows,
                  'docs': doc_rows, 'doc_model_links': doc_model_rows, 'news': news_rows}, ensure_ascii=False))
for t in ('weapon_models', 'weapon_taxonomy', 'weapon_parts', 'weapon_docs', 'weapon_doc_models', 'weapon_news'):
    n = core.one('SELECT COUNT(*) n FROM ' + t)['n']
    print(' ', t, n)
