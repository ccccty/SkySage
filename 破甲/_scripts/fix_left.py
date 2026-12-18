# -*- coding: utf-8 -*-
import sys, os, re, json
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
    if cjk/n >= 0.25: return 'zh'
    if lat/n > 0.45: return 'en'
    return 'mixed' if cjk else 'other'

# 1) 项目书摘要改回纯文本（去 markdown 标记）
def clean_md(text, limit=400):
    out = []
    for line in (text or '').splitlines():
        s = line.strip()
        if not s or s.startswith('#') or s.startswith('|') or set(s) <= set('-|: '):
            continue
        s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', s)
        s = re.sub(r'[#*>]', '', s).strip()
        if s: out.append(s)
    return ' '.join(out)[:limit]

rows = core.rows("SELECT m.id, m.kind, m.content FROM manuscripts m WHERE m.kind='proposal'")
fixed = 0
for r in rows:
    summary = clean_md(r['content'])
    if summary:
        core.execute('UPDATE portal_report_editions SET summary=? WHERE manuscript_id=? AND is_current=1', (summary, r['id']))
        fixed += 1
print(json.dumps({'proposal_summary_fixed': fixed}, ensure_ascii=False))

# 2) 剩余非中文情报条目
docs = core.rows("SELECT d.id, d.title, v.id vid, v.content, v.metadata FROM documents d "
                 "JOIN document_versions v ON v.id=d.current_version_id "
                 "WHERE json_extract(v.metadata,'$.platform')='tianwang'")
left = [d for d in docs if classify(d['title']) != 'zh' or (d['content'] and classify(d['content']) != 'zh')]
print(json.dumps({'docs_left': len(left)}, ensure_ascii=False))
for d in left[:14]:
    print(' -', classify(d['title']), classify(d['content'] or ''), '|', (d['title'] or '')[:70])
