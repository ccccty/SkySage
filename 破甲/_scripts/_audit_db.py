# -*- coding: utf-8 -*-
import json, sqlite3, sys
sys.stdout.reconfigure(encoding='utf-8')
c = sqlite3.connect(r'D:\work\天穹谋断\runtime\platform.sqlite3')
c.row_factory = sqlite3.Row
drafts = {d['title']: d for d in json.load(open(r'D:\work\天穹谋断\破甲\_data\drafts.json', encoding='utf-8'))}
rows = c.execute("""select m.id, m.title, m.content, m.metadata, m.revision,
  (select content from manuscript_versions v where v.manuscript_id=m.id and v.revision=m.revision) vc,
  (select summary from portal_report_editions p where p.manuscript_id=m.id and p.is_current=1) sm,
  (select topic from portal_report_editions p where p.manuscript_id=m.id and p.is_current=1) tp
  from manuscripts m where m.kind='intelligence' and m.metadata like '%"research"%'""").fetchall()
print('rows', len(rows))
bad = []
for r in rows:
    d = drafts.get(r['title'])
    if not d:
        bad.append((r['title'], 'title not in drafts')); continue
    issues = []
    if r['content'].strip() != d['body'].strip():
        issues.append('content差异 %d/%d' % (len(r['content']), len(d['body'])))
    if (r['vc'] or '').strip() != r['content'].strip():
        issues.append('版本不同步')
    flat = ' '.join(r['content'].split())
    if flat[:300] not in (r['sm'] or ''):
        issues.append('summary不匹配(%d字)' % len(r['sm'] or ''))
    if r['title'] in (r['sm'] or '')[:60]:
        issues.append('summary含标题')
    meta = json.loads(r['metadata'])
    if meta.get('platform') != 'research' or meta.get('source') != '专题研判' or meta.get('status') != 'published':
        issues.append('metadata字段:%s' % meta)
    if not r['tp']:
        issues.append('缺topic')
    if issues:
        bad.append((r['title'], ';'.join(issues)))
print('异常', len(bad))
for t, i in bad[:45]:
    print(' -', t, '|', i)
print('editions current', c.execute('select count(*) from portal_report_editions where is_current=1').fetchone()[0])
print('editions total', c.execute('select count(*) from portal_report_editions').fetchone()[0])
