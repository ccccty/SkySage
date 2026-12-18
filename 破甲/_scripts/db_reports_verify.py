import sys, os, json, sqlite3
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
con=sqlite3.connect(os.path.join(ROOT,'runtime','platform.sqlite3')); cur=con.cursor()
print('manuscripts intelligence:', cur.execute("select count(*) from manuscripts where kind='intelligence'").fetchone()[0])
print('editions current:', cur.execute('select count(*) from portal_report_editions where is_current=1').fetchone()[0])
print('research_pdf artifacts:', cur.execute("select count(*) from artifacts where kind='research_pdf'").fetchone()[0])
print('avg content len:', cur.execute("select round(avg(length(content))) from manuscript_versions").fetchone()[0])
print('short contents(<200):', cur.execute("select count(*) from manuscript_versions where length(content)<200").fetchone()[0])
con.close()
from backend import portal
res=portal.list_reports(project_id='prj_default', kind='', q='', page=1, limit=5)
print('reports total:', res.get('total'))
for it in res['items'][:3]:
    print(' ', it['manuscript_id'], '|', it['title'][:40], '|', it['topic'], '|', it['published_at'][:10])
det=portal.report_detail(res['items'][0]['manuscript_id'], project_id='prj_default', revision=None)
print('detail attachments:', json.dumps(det['attachments'], ensure_ascii=False)[:400])
print('detail content head:', det['content'][:120])