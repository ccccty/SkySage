# -*- coding: utf-8 -*-
import sys, os, re, json, collections
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]')
LAT = re.compile(r'[A-Za-z]')

def classify(text):
    t = (text or '').strip()
    if not t: return 'empty'
    n = len(t); cjk=len(CJK.findall(t)); kana=len(KANA.findall(t)); hang=len(HANGUL.findall(t)); lat=len(LAT.findall(t))
    if kana >= 20 and kana/n > 0.06: return 'ja'
    if hang >= 20 and hang/n > 0.06: return 'ko'
    if cjk >= 6 and lat/n < 0.55: return 'zh'      # 含型号/品牌的双语标题仍算中文
    if cjk/n >= 0.25: return 'zh'
    if lat/n > 0.45: return 'en'
    return 'mixed' if cjk else 'other'

docs = core.rows("SELECT d.title, v.content FROM documents d JOIN document_versions v ON v.id=d.current_version_id "
                 "WHERE json_extract(v.metadata,'$.platform')='tianwang'")
ms = core.rows("SELECT title, content FROM manuscripts WHERE kind='intelligence'")
prop = core.rows("SELECT title, content FROM manuscripts WHERE kind='proposal'")
def dist(rows):
    c = collections.Counter(); t = collections.Counter()
    for r in rows:
        c[classify(r['content'])] += 1; t[classify(r['title'])] += 1
    return dict(c), dict(t)
print('docs', len(docs), dist(docs))
print('intel reports', len(ms), dist(ms))
print('proposals', len(prop), dist(prop))
print('documents total intel:', core.one("SELECT COUNT(*) n FROM documents WHERE kind='intel'")['n'])
print('reports published:', core.one('SELECT COUNT(*) n FROM portal_report_editions WHERE is_current=1')['n'])
print('translated markers:', core.one("SELECT COUNT(*) n FROM document_versions WHERE json_extract(metadata,'$.translated_by') IS NOT NULL")['n'])
