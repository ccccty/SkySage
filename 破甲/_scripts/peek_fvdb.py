# -*- coding: utf-8 -*-
import json
d = json.load(open(r'D:\work\天穹谋断\七部\_fvdb.json', encoding='utf-8'))
print('== tree 一级类目 ==')
for t in d['tree']:
    print(' ', t.get('c'), t.get('n'), '| children', len(t.get('ch') or []), '|', str(t.get('d'))[:60])
print('\n== models 样本 ==')
for m in d['models'][:5]:
    print(json.dumps(m, ensure_ascii=False)[:500])
print('\n== items 样本 ==')
for it in d['items'][:2]:
    print(json.dumps(it, ensure_ascii=False)[:700])
print('\n== voc ==')
for k, v in d['voc'].items():
    print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else ''), str(v)[:120])
print('\n== nodes 样本 ==')
k = list(d['nodes'])[0]
print(' ', k, json.dumps(d['nodes'][k], ensure_ascii=False)[:300])
print('\n== news 样本 ==')
print(json.dumps(d['news'][0], ensure_ascii=False)[:400])
