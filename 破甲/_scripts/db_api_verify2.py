import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import intel_hub
res=intel_hub.intel_library(hours=87600, section='', category='', topic='', source='', keyword='', kind='intel', limit=3, offset=0, project_id='')
print('total(all time)', res['total'])
f=res['facets']
for k,v in f.items():
    print(k, type(v).__name__, json.dumps(v if not isinstance(v,list) else v[:8], ensure_ascii=False)[:400])
print()
# 天网条目的详情
for it in res['items'][:2]:
    print(json.dumps({k:it.get(k) for k in ('id','title','section','category','topic','source','time','summary','url')}, ensure_ascii=False)[:500])