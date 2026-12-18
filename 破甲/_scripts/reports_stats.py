import sys, os, json, sqlite3, collections
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
con=sqlite3.connect(os.path.join(ROOT,'runtime','platform.sqlite3')); cur=con.cursor()
print('TOPIC 分布')
for r in cur.execute('select topic,count(*) from portal_report_editions where is_current=1 group by 1 order by 2 desc'): print('  ',r[0],r[1])
print('来源 分布')
src=collections.Counter()
for (m,) in cur.execute("select metadata from manuscript_versions where manuscript_id in (select id from manuscripts where kind='intelligence')"):
    try: d=json.loads(m)
    except Exception: continue
    src[d.get('source') or '未标注']+=1
for k,v in src.most_common(10): print('  ',k,v)
print('正文长度分位')
lens=[r[0] for r in cur.execute("select length(content) from manuscript_versions where manuscript_id in (select id from manuscripts where kind='intelligence') order by 1")]
import statistics
print('  n',len(lens),'min',lens[0],'p25',lens[len(lens)//4],'median',lens[len(lens)//2],'p75',lens[3*len(lens)//4],'max',lens[-1])
print('PDF 体积', round(cur.execute("select sum(size) from artifacts where kind='research_pdf'").fetchone()[0]/1048576,1),'MB')
con.close()