import sqlite3, json
p=r'D:\work\天穹谋断\runtime\platform.sqlite3'
con=sqlite3.connect(p); cur=con.cursor()
print('=== document + version 样本 ===')
rows=cur.execute('select d.id,d.title,d.url,d.kind,d.created_at,v.content,v.metadata from documents d join document_versions v on v.id=d.current_version_id where d.kind=\'intel\' limit 2').fetchall()
for r in rows:
    print('id',r[0]); print('title',r[1]); print('url',r[2]); print('created',r[4])
    print('content[:400]',repr(r[5][:400]))
    try: print('metadata',json.dumps(json.loads(r[6]),ensure_ascii=False)[:600])
    except Exception: print('metadata raw',r[6][:300])
    print('---')
print('=== intel_imports 样本 payload ===')
for r in cur.execute('select payload from intel_imports limit 2'):
    print(r[0][:500])
print('=== distinct metadata keys ===')
keys={}
for (m,) in cur.execute('select metadata from document_versions limit 300'):
    try: d=json.loads(m)
    except Exception: continue
    for k in d: keys[k]=keys.get(k,0)+1
print(json.dumps(keys,ensure_ascii=False))
con.close()