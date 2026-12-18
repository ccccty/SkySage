# -*- coding: utf-8 -*-
"""翻译后重算研报摘要：跳过目录/图表清单等噪音行，取正文实质段落。"""
import sys, os, re, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

NOISE = re.compile(r'^(内容|目录|图\s*\d|表\s*\d|表格|图片|跳转至|资料来源|来源：|注：|备注|第\s*\d+\s*页|附录)')
def pick_summary(text, limit=320):
    lines = [re.sub(r'\s+', ' ', x).strip() for x in (text or '').splitlines()]
    keep = []
    for line in lines:
        if len(line) < 18:
            continue
        if NOISE.match(line):
            continue
        if re.fullmatch(r'[0-9A-Za-z .\-—()（）]+', line):
            continue
        keep.append(line)
        if sum(len(x) for x in keep) >= limit:
            break
    body = ' '.join(keep)[:limit]
    return body or (text or '')[:limit]

rows = core.rows("SELECT m.id, m.content, m.title FROM manuscripts m WHERE m.kind='intelligence'")
fixed = 0
for row in rows:
    summary = pick_summary(row['content'])
    current = core.one('SELECT summary FROM portal_report_editions WHERE manuscript_id=? AND is_current=1', (row['id'],))
    if current and (current['summary'] or '')[:40] == summary[:40]:
        continue
    core.execute('UPDATE portal_report_editions SET summary=? WHERE manuscript_id=? AND is_current=1', (summary, row['id']))
    fixed += 1
print(json.dumps({'reports': len(rows), 'summary_updated': fixed}, ensure_ascii=False))
sample = core.rows("SELECT m.title, e.summary FROM manuscripts m JOIN portal_report_editions e ON e.manuscript_id=m.id AND e.is_current=1 ORDER BY e.published_at DESC LIMIT 3")
for s in sample:
    print(' -', (s['title'] or '')[:30], '=>', (s['summary'] or '')[:100])
