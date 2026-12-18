# -*- coding: utf-8 -*-
"""最终校验：剔除链接与纯 ASCII 片段后再判语种，避免长 URL 拉低中文占比造成误判。"""
import sys, os, re, json, collections
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]'); KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]'); LAT = re.compile(r'[A-Za-z]')
URL = re.compile(r'https?://\S+')

def body(text):
    t = URL.sub(' ', text or '')
    return re.sub(r'\s+', ' ', t).strip()

def classify(text):
    t = body(text)
    if not t: return 'zh'
    n = len(t); cjk=len(CJK.findall(t)); kana=len(KANA.findall(t)); hang=len(HANGUL.findall(t)); lat=len(LAT.findall(t))
    if kana >= 12 and kana/n > 0.08: return 'ja'
    if hang >= 12 and hang/n > 0.08: return 'ko'
    if cjk/n >= 0.2 or cjk >= 6: return 'zh'
    if lat/n > 0.5: return 'en'
    return 'mixed' if cjk else 'other'

def report(rows, label):
    c = collections.Counter(); t = collections.Counter(); bad = []
    for r in rows:
        kc = classify(r['content']); kt = classify(r['title'])
        c[kc] += 1; t[kt] += 1
        if kc != 'zh' or kt != 'zh':
            bad.append((kt, kc, (r['title'] or '')[:60]))
    print(label, len(rows), '正文', dict(c), '标题', dict(t), '残留', len(bad))
    for b in bad[:5]: print('   ', b)
    return bad

docs = core.rows("SELECT d.title, v.content FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE d.kind='intel'")
ms = core.rows("SELECT title, content FROM manuscripts WHERE kind='intelligence'")
prop = core.rows("SELECT title, content FROM manuscripts WHERE kind='proposal'")
b1 = report(docs, '情报中心')
b2 = report(ms, '研报中心')
b3 = report(prop, '项目书')
print('总计', len(docs) + len(ms) + len(prop), '条；非中文残留', len(b1) + len(b2) + len(b3))
