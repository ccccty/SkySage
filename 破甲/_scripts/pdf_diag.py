import csv, os, re, json
BREAK=r'D:\work\天穹谋断\破甲'
PDF_DIR=os.path.join(BREAK,'成果','研报PDF')
DET=os.path.join(BREAK,'data','intel','details')
ILLEGAL=re.compile(r'[\\/:*?"<>|]')
def safe_name(n):
    s=ILLEGAL.sub('_', n or '')[:120]
    return s if s.lower().endswith('.pdf') else s+'.pdf'
rows=list(csv.DictReader(open(os.path.join(BREAK,'成果','07_研报附件清单.csv'),encoding='utf-8-sig')))
files=set(os.listdir(PDF_DIR))
miss=[];short=[];ok=0
for r in rows:
    name=(r.get('附件名') or '').strip()
    fn=safe_name(name)
    if fn not in files: miss.append((name, r.get('articleId'))); continue
    aid=(r.get('articleId') or '').strip()
    try: d=json.load(open(os.path.join(DET,aid+'.json'),encoding='utf-8'))
    except Exception: d={}
    body=re.sub(r'<[^>]+>','',str(d.get('content') or ''))+re.sub(r'<[^>]+>','',str(d.get('summary') or ''))
    if len(body.strip())<40: short.append((name, aid, len(body.strip()), str(d.get('title'))[:30]))
    else: ok+=1
print('rows',len(rows),'ok',ok,'missing_file',len(miss),'short_content',len(short))
print('MISS SAMPLE', json.dumps(miss[:6], ensure_ascii=False))
print('SHORT SAMPLE', json.dumps(short[:6], ensure_ascii=False))