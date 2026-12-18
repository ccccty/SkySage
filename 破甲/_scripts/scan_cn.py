import sys, os, json, re
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core
CJK = re.compile(r'[\u4e00-\u9fff]')
def ratio(t):
    t = t or ''
    if not t.strip(): return 1.0
    return len(CJK.findall(t)) / max(1, len(t))
rows = core.rows("SELECT d.id, d.title, v.content, v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE json_extract(v.metadata,'$.platform')='tianwang'")
need = [r for r in rows if ratio(r['title']) < 0.25 or (r['content'] and ratio(r['content']) < 0.2)]
print('documents tianwang:', len(rows), 'need cn:', len(need))
ms = core.rows("SELECT m.id, m.title, m.content FROM manuscripts m WHERE m.kind='intelligence'")
ms_need = [m for m in ms if ratio(m['title']) < 0.25 or ratio(m['content']) < 0.2]
print('manuscripts intelligence:', len(ms), 'need cn:', len(ms_need))
print('total chars needing translation (manuscripts):', sum(len(m['content'] or '') for m in ms_need))
print('total chars needing translation (documents):', sum(len(r['content'] or '') for r in need))
print('samples:', [m['title'][:44] for m in ms_need[:6]])