import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import portal
res=portal.list_reports(project_id='prj_default', kind='proposal', q='', page=1, limit=20)
print('proposal reports total:', res['total'])
for it in res['items']:
    print(' ', it['manuscript_id'], '|', it['title'][:34], '|', it['topic'], '|', it['published_at'][:10])
all_res=portal.list_reports(project_id='prj_default', kind='', q='', page=1, limit=3)
print('all reports total:', all_res['total'])
target=[x for x in res['items'] if '有源无源' in x['title']][0]
det=portal.report_detail(target['manuscript_id'], project_id='prj_default', revision=None)
print('detail title:', det['title'])
print('content head:', det['content'][:80])
print('attachments:', json.dumps(det['attachments'], ensure_ascii=False))