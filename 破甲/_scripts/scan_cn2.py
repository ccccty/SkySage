import sys, os, json, re, collections
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core
CJK=re.compile(r'[\u4e00-\u9fff]'); KANA=re.compile(r'[\u3040-\u30ff]'); HANGUL=re.compile(r'[\uac00-\ud7af]'); LAT=re.compile(r'[A-Za-z]')
def classify(text):
    t=(text or '').strip()
    if not t: return 'empty'
    n=len(t); cjk=len(CJK.findall(t)); kana=len(KANA.findall(t)); hang=len(HANGUL.findall(t)); lat=len(LAT.findall(t))
    if kana>=20 and kana/n>0.06: return 'ja'
    if hang>=20 and hang/n>0.06: return 'ko'
    if cjk/n>=0.25: return 'zh'
    if lat/n>0.45: return 'en'
    if cjk>0: return 'mixed'
    return 'other'
docs=core.rows("SELECT d.id,d.title,v.content FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE json_extract(v.metadata,'$.platform')='tianwang'")
c1=collections.Counter(); t1=collections.Counter()
for r in docs:
    c1[classify(r['content'])]+=1; t1[classify(r['title'])]+=1
print('DOCS content:', dict(c1))
print('DOCS title  :', dict(t1))
ms=core.rows("SELECT m.id,m.title,m.content FROM manuscripts m WHERE m.kind='intelligence'")
c2=collections.Counter(); t2=collections.Counter()
for r in ms:
    c2[classify(r['content'])]+=1; t2[classify(r['title'])]+=1
print('MS content:', dict(c2))
print('MS title  :', dict(t2))
sample=[r['title'][:30]+' | '+classify(r['content']) for r in ms if classify(r['content']) in ('ja','en','ko','mixed')][:8]
print('MS samples:', sample)
need=[r for r in ms if classify(r['content'])!='zh' or classify(r['title'])!='zh']
print('MS need total chars:', sum(len(r['content'] or '') for r in need), 'count', len(need))

needd=[r for r in docs if classify(r['content'])!='zh' or classify(r['title'])!='zh']
print('DOCS need count:', len(needd), 'chars', sum(len(r['content'] or '') for r in needd))