import sqlite3, json, collections
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p); cur = con.cursor()
keys = collections.Counter()
rows = cur.execute("select metadata from document_versions limit 5000").fetchall()
for (m,) in rows:
    try:
        d=json.loads(m)
        for k in d: keys[k]+=1
    except: pass
print(keys.most_common(40))
print(cur.execute("select metadata from document_versions where document_id in (select id from documents where kind='intel') limit 3").fetchall())
# section distribution
sec = collections.Counter()
for (m,) in cur.execute("select metadata from document_versions").fetchall():
    try:
        d=json.loads(m)
        if 'section' in d: sec[d['section']]+=1
        elif 'space_domain' in d: pass
    except: pass
print("section metadata:", sec.most_common(20))
# source_id distribution
sid = collections.Counter()
for (m,) in cur.execute("select metadata from document_versions").fetchall():
    try:
        d=json.loads(m); sid[d.get('source_id')]+=1
    except: pass
print("source_id distinct:", len(sid), sid.most_common(5))
# check sources table 665 vs config 698
import os
cfg = json.load(open(r"D:\work\天穹谋断\engines\sourcing\config\intel_feeds.json", encoding="utf-8"))
feeds = cfg.get("feeds", [])
print("feeds config:", len(feeds), collections.Counter(f.get("section") for f in feeds))
# documents by title zh? metadata has title_zh count
tz = 0
for (m,) in cur.execute("select metadata from document_versions").fetchall():
    try:
        d=json.loads(m)
        if d.get('title_zh'): tz+=1
    except: pass
print("with title_zh:", tz)
