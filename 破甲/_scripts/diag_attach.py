import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core, portal
mid='ms_c4c0684204794021'
rows=core.rows("SELECT id,name,kind,size,metadata FROM artifacts WHERE project_id='prj_default' AND kind IN ('research_pdf','proposal_doc','proposal_pdf')")
print('artifacts matching kinds:', len(rows))
hit=[r for r in rows if mid in (r['metadata'] or '')]
print('for this ms:', len(hit), hit[0]['name'] if hit else '-')
if hit:
    d=core.decode(hit[0])
    print('decoded meta keys:', list(d['metadata'].keys()))
    print('manuscript_id in meta:', d['metadata'].get('manuscript_id'))
print('direct call attachments:', portal._research_pdf_attachments('prj_default', mid, 1))
det=portal.report_detail(mid, project_id='prj_default', revision=None)
print('report_detail attachments:', len(det['attachments']))