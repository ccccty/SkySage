import sys, os, json, sqlite3
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core
rows=core.rows("SELECT d.id, d.current_version_id vid, v.content, v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE json_extract(v.metadata,'$.platform')='tianwang'")
import collections
scopes=collections.Counter(); lens=[]
fix=0
for r in rows:
    m=json.loads(r['metadata'])
    scopes[m.get('content_scope')]+=1
    n=len(r['content'] or '')
    lens.append(n)
print('scope dist', json.dumps(scopes, ensure_ascii=False))
print('content len min/median/max', min(lens), sorted(lens)[len(lens)//2], max(lens))
# 把 lead 改为 feed_excerpt（有正文就不该判为线索）
for r in rows:
    m=json.loads(r['metadata'])
    if m.get('content_scope')=='lead' and len(r['content'] or '')>=60:
        m['content_scope']='feed_excerpt' if len(r['content'])<500 else 'web_article'
        core.execute('UPDATE document_versions SET metadata=? WHERE id=?', (core.dump(m), r['vid']))
        fix+=1
print('fixed lead ->', fix)