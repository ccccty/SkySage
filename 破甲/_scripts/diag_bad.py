# -*- coding: utf-8 -*-
import sys, os, re, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]'); LAT = re.compile(r'[A-Za-z]')
def is_zh(t):
    t = (t or '').strip()
    if not t: return True
    return len(CJK.findall(t)) / len(t) >= 0.25
state = json.load(open(os.path.join(ROOT, 'runtime', 'localize_state2.json'), encoding='utf-8'))
rows = core.rows("SELECT d.id,d.title,v.content,v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE d.kind='intel'")
bad = [r for r in rows if not is_zh(r['content']) or not is_zh(r['title'])]
print('still bad', len(bad))
for r in bad[:6]:
    st = state.get(r['id'], {})
    print('---', r['id'], 'state', st.get('done'), st.get('error', ''))
    print('  title:', (r['title'] or '')[:70])
    print('  content:', (r['content'] or '')[:130].replace('\n', ' '))
print('done-in-state:', sum(1 for v in state.values() if v.get('done')), 'failed:', sum(1 for v in state.values() if not v.get('done')))
