# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
old = """    news = core.rows('SELECT id, title, url, source, published_at, summary FROM weapon_news '
                     'WHERE title LIKE ? OR summary LIKE ? ORDER BY published_at DESC LIMIT 8',
                     ('%' + (row['alias'] or row['name']).split(' ')[0] + '%',) * 2)"""
new = """    keywords = [k for k in {row['alias'] or '', row['name'].split(' ')[-1] if row['name'] else ''} if len(k) >= 2]
    intel = []
    for key in keywords:
        intel += core.rows(
            "SELECT d.id, d.title, COALESCE(json_extract(v.metadata,'$.original_url'), d.url) url, "
            "json_extract(v.metadata,'$.source') source, json_extract(v.metadata,'$.published_at') published_at, "
            "substr(COALESCE(json_extract(v.metadata,'$.summary'), v.content), 1, 160) summary "
            "FROM documents d JOIN document_versions v ON v.id=d.current_version_id "
            "WHERE d.kind='intel' AND d.title LIKE ? ORDER BY d.created_at DESC LIMIT 6", ('%' + key + '%',))
    seen, news = set(), []
    for item in intel:
        if item['id'] in seen:
            continue
        seen.add(item['id'])
        news.append(item)
    news = news[:8]"""
if old in s:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('detail.news -> documents')
else:
    print('anchor miss')
