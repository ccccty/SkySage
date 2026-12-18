import sqlite3, json, os, collections
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p); cur = con.cursor()
# non-space versions by section
rows = cur.execute("select d.project_id, d.kind, v.content, v.metadata from document_versions v join documents d on d.id=v.document_id").fetchall()
stat = collections.defaultdict(lambda: [0,0])
for proj, kind, content, meta in rows:
    if proj != 'prj_default': continue
    try: d = json.loads(meta)
    except: d = {}
    if d.get('space_domain'): continue
    sec = d.get('section') or '未分'
    stat[sec][0]+=1; stat[sec][1]+=len(content.encode('utf-8'))
print("nonspace by section:")
tot=[0,0]
for k,v in sorted(stat.items(), key=lambda x:-x[1][0]):
    print(k, v); tot[0]+=v[0]; tot[1]+=v[1]
print("TOTAL", tot)
# space versions detail
stat2 = collections.defaultdict(lambda:[0,0])
for proj, kind, content, meta in rows:
    if proj != 'prj_default': continue
    try: d=json.loads(meta)
    except: continue
    if not d.get('space_domain'): continue
    dom=d['space_domain']; stat2[dom][0]+=1; stat2[dom][1]+=len(content.encode('utf-8'))
print("space by domain:", dict(stat2))
# manuscripts / versions
print("manuscript_versions:", cur.execute("select count(*), sum(length(cast(content as blob))) from manuscript_versions").fetchone())
print("manuscripts intelligence sizes:", cur.execute("select count(*), sum(length(cast(content as blob))) from manuscripts where kind='intelligence'").fetchone())
print("portal editions by topic:", cur.execute("select topic, count(*) from portal_report_editions where is_current=1 group by topic order by 2 desc").fetchall())
print("portal editions current:", cur.execute("select count(*) from portal_report_editions where is_current=1").fetchone())
# weapon tables bytes
for t, cols in [("weapon_docs",["title","doi","category","equip","platform","country","abstract","outlet","meta"]),("weapon_models",["name","alias","category","country","meta","summary","params"]),("weapon_params",["name","value","unit","source_doc","meta"]),("weapon_parts",[]),("weapon_part_params",[]),("weapon_taxonomy",["name","path"]),("weapon_news",["title","url","source","summary","meta"]),("weapon_pages",["url","title","excerpt","meta"])]:
    cur.execute(f"PRAGMA table_info({t})")
    allcols=[r[1] for r in cur.fetchall()]
    use = cols or allcols
    expr = "+".join([f"coalesce(length(cast(\"{c}\" as blob)),0)" for c in use if c in allcols])
    q=f"select count(*), sum({expr}) from {t}"
    print(t, cur.execute(q).fetchone())
# simulation dir
for jid in ['job_eb8001a04b764994','job_fd3d7917bc474955']:
    base = rf"D:\work\天穹谋断\runtime\files\{jid}"
    n=0; b=0
    for root,dirs,files in os.walk(base):
        for f in files:
            try: n+=1; b+=os.path.getsize(os.path.join(root,f))
            except: pass
    print("jobdir", jid, n, b)
# models with 3d meta
models = cur.execute("select meta from weapon_models").fetchall()
c3=0
for (m,) in models:
    try:
        d=json.loads(m)
        if isinstance(d,dict) and d.get('model3d'): c3+=1
    except: pass
print("models with model3d meta:", c3)
# weapon docs lang
print("weapon docs lang:", cur.execute("select lang, count(*) from weapon_docs group by lang").fetchall())
print("weapon docs years top:", cur.execute("select year, count(*) from weapon_docs group by year order by 2 desc limit 5").fetchall())
# evidence and artifacts ext
print("artifacts kinds:", cur.execute("select kind, count(*), sum(size) from artifacts group by kind order by 2 desc").fetchall()[:10])
