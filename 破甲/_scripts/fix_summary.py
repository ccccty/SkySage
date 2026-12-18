# -*- coding: utf-8 -*-
import sys, os, re, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

def clean(text):
    rows = []
    for line in (text or '').splitlines():
        s = line.strip()
        if not s or s.startswith('#') or s.startswith('|') or set(s) <= set('-|: '):
            continue
        s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', s)
        s = re.sub(r'[#*>]', '', s).strip()
        if s:
            rows.append(s)
    return ' '.join(rows)

fixed = 0
for row in core.rows("SELECT m.id, m.content, e.summary FROM manuscripts m JOIN portal_report_editions e ON e.manuscript_id=m.id AND e.is_current=1 WHERE m.kind='proposal'"):
    summary = clean(row['content'])[:400]
    if summary and summary != (row['summary'] or ''):
        core.execute("UPDATE portal_report_editions SET summary=? WHERE manuscript_id=? AND is_current=1", (summary, row['id']))
        fixed += 1
print(json.dumps({'fixed': fixed}, ensure_ascii=False))
