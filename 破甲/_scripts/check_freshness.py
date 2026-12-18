# -*- coding: utf-8 -*-
import sys, os, json, sqlite3, datetime
ROOT = r'D:\work\天穹谋断'
con = sqlite3.connect(os.path.join(ROOT, 'runtime', 'platform.sqlite3'))
con.row_factory = sqlite3.Row
cur = con.cursor()
print('== items 最近采集（按平台）==')
try:
    for r in cur.execute("SELECT platform, COUNT(*) n, MAX(last_seen) last_seen, MAX(gmt_create) gmt FROM items GROUP BY platform ORDER BY n DESC LIMIT 12"):
        print(' ', r['platform'], r['n'], '| last_seen', r['last_seen'], '| gmt', r['gmt'])
except Exception as e:
    print(' items err', e)
print('== documents 最近入库 ==')
for r in cur.execute("SELECT json_extract(v.metadata,'$.platform') plat, COUNT(*) n, MAX(d.created_at) t FROM documents d JOIN document_versions v ON v.id=d.current_version_id GROUP BY 1 ORDER BY t DESC LIMIT 10"):
    print(' ', r['plat'], r['n'], r['t'])
print('== intel_syncs ==')
for r in cur.execute('SELECT id, status, created_at, updated_at FROM intel_syncs ORDER BY created_at DESC'):
    print(' ', r['id'], r['status'], r['created_at'], r['updated_at'])
print('== jobs kind=source.collect ==')
for r in cur.execute("SELECT id,status,created_at,updated_at,substr(payload,1,90) p FROM jobs WHERE kind='source.collect' ORDER BY created_at DESC LIMIT 5"):
    print(' ', r['id'], r['status'], r['created_at'], '|', r['p'])
con.close()
