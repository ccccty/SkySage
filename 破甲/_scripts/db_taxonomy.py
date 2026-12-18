import sqlite3, json, collections
p=r'D:\work\天穹谋断\runtime\platform.sqlite3'
con=sqlite3.connect(p); cur=con.cursor()
sec=collections.Counter(); cat=collections.Counter(); top=collections.Counter(); plat=collections.Counter(); scope=collections.Counter()
for (m,) in cur.execute('select metadata from document_versions'):
    try: d=json.loads(m)
    except Exception: continue
    if d.get('section'): sec[d['section']]+=1
    if d.get('category'): cat[d['category']]+=1
    if d.get('topic'): top[d['topic']]+=1
    if d.get('platform'): plat[d['platform']]+=1
    if d.get('content_scope'): scope[d['content_scope']]+=1
def show(name,c,n=14):
    print(name, json.dumps(c.most_common(n), ensure_ascii=False))
show('SECTION',sec); show('CATEGORY',cat); show('TOPIC',top); show('PLATFORM',plat,10); show('SCOPE',scope,6)
print('PROJECT exists:', cur.execute("select count(*) from projects where id='prj_default'").fetchone())
con.close()