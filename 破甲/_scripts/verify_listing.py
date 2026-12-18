# -*- coding: utf-8 -*-
import sys, os, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import weapons as w
r = w.listing(q='', category='', country='', level='', limit=3, offset=0)
print('total', r['total'])
print('facets level', r['facets'].get('level'))
print('sample', json.dumps(r['items'][0], ensure_ascii=False)[:400])