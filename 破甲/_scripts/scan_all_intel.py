# -*- coding: utf-8 -*-
import sys, os, re, json, collections
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]'); KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]'); LAT = re.compile(r'[A-Za-z]')
def classify(t):
    t=(t or '').strip()
    if not t: return 'empty'
    n=len(t); cjk=len(CJK.findall(t)); kana=len(KANA.findall(t)); hang=len(HANGUL.findall(t)); lat=len(LAT.findall(t))
    if kana>=20 and kana/n>0.06: return 'ja'
    if hang>=20 and hang/n>0.06: return 'ko'
    if cjk/n>=0.25: return 'zh'
    if lat/n>0.45: return 'en'
    return 'mixed' if cjk else 'other'
rows = core.rows("SELECT d.id,d.title,v.content,v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE d.kind='intel'")
c = collections.Counter(); t = collections.Counter(); plat = collections.Counter()
need = []
for r in rows:
    m = json.loads(r['metadata'] or '{}')
    if classify(r['content']) != 'zh' or classify(r['title']) != 'zh' or classify(m.get('summary')) != 'zh':
        need.append(r); plat[m.get('platform')] += 1
    c[classify(r['content'])] += 1; t[classify(r['title'])] += 1
print('intel docs', len(rows), 'content', dict(c), 'title', dict(t))
print('need cn', len(need), 'by platform', dict(plat))
print('chars', sum(len(r['content'] or '') for r in need))
