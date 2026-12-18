import sqlite3, os, json, collections
p = r"D:\work\天穹谋断\runtime\platform.sqlite3"
con = sqlite3.connect(p); cur = con.cursor()
print("intel versions:", cur.execute("select count(*), sum(length(cast(content as blob))) from document_versions v join documents d on d.id=v.document_id where d.kind='intel'").fetchone())
print("rss versions:", cur.execute("select count(*), sum(length(cast(content as blob))) from document_versions v join documents d on d.id=v.document_id where d.kind='rss'").fetchone())
print("space versions:", cur.execute("select count(*), sum(length(cast(content as blob))) from document_versions where json_valid(metadata) and json_extract(metadata,'$.space_domain') is not null and json_extract(metadata,'$.space_domain')!=''").fetchone())
print("non space versions:", cur.execute("select count(*) from document_versions where not (json_valid(metadata) and json_extract(metadata,'$.space_domain') is not null and json_extract(metadata,'$.space_domain')!='')").fetchone())
print("file_path not null:", cur.execute("select count(*) from document_versions where file_path is not null").fetchone())
print("file_path sample:", cur.execute("select file_path from document_versions where file_path is not null limit 3").fetchall())
def dsize(path):
    n=0; b=0
    for root,dirs,files in os.walk(path):
        for f in files:
            try: b+=os.path.getsize(os.path.join(root,f)); n+=1
            except: pass
    return n,b
for sub in [r"D:\work\天穹谋断\破甲", r"D:\work\天穹谋断\data\weapon-models\opt", r"D:\work\天穹谋断\runtime\files", r"D:\work\天穹谋断\成果库", r"D:\work\天穹谋断\七部"]:
    try: print("DIR", sub, dsize(sub))
    except Exception as e: print("DIRERR", sub, e)
print("glb in opt:", cur.execute("select 1").fetchone() and len([f for f in os.listdir(r"D:\work\天穹谋断\data\weapon-models\opt") if f.endswith('.glb')]))
print("weapon docs abstract bytes:", cur.execute("select sum(length(cast(abstract as blob))) from weapon_docs").fetchone())
print("weapon pages excerpt bytes:", cur.execute("select sum(length(cast(excerpt as blob))) from weapon_pages").fetchone())
print("weapon models meta bytes:", cur.execute("select sum(length(cast(meta as blob))) from weapon_models").fetchone())
print("weapon pages by kind:", cur.execute("select kind, count(*) from weapon_pages group by kind").fetchall()[:10])
print("weapon news sources:", cur.execute("select count(distinct source) from weapon_news").fetchone())
print("translations count:", cur.execute("select count(*) from translations").fetchone())
print("intel docs by source section: n/a")
print("documents with lang:", cur.execute("select json_extract(metadata,'$.source_section') ss, count(*) from document_versions group by ss order by 2 desc limit 15").fetchall())
print("dup contents:", cur.execute("select count(*) from (select content, count(*) c from document_versions group by content having c>1)").fetchone())
print("zero-byte content:", cur.execute("select count(*) from document_versions where length(content)=0").fetchone())
print("docs with file_path:", cur.execute("select count(*) from documents d where exists (select 1 from document_versions v where v.document_id=d.id and v.file_path is not null)").fetchone())
# earliest latest created
print("versions by month:", cur.execute("select substr(created_at,1,7) m, count(*) from document_versions group by m order by m").fetchall())
# sources by top-level domain
cur.execute("select url from sources")
import urllib.parse
doms=collections.Counter(urllib.parse.urlparse(u).netloc for (u,) in cur.fetchall())
print("source domains top:", doms.most_common(15))
