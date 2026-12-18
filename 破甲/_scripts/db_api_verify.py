import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import intel_hub
res=intel_hub.intel_library(hours=8760, section='', category='', topic='', source='', keyword='', kind='', limit=5, offset=0, project_id='')
print('total', res['total'])
print('stats', json.dumps(res['stats'], ensure_ascii=False))
print('facets keys', list(res['facets'].keys()))
for it in res['items'][:3]:
    print('---')
    print(' title', it.get('title'))
    print(' section/category/topic', it.get('section'), it.get('category'), it.get('topic'))
    print(' source', it.get('source'), '| time', it.get('time') or it.get('published_at'))
    print(' summary', (it.get('summary') or '')[:100])
print()
sec=res['facets'].get('section') or []
print('section facet', json.dumps(sec[:12], ensure_ascii=False))