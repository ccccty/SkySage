# -*- coding: utf-8 -*-
import json
d = json.load(open(r'D:\work\天穹谋断\七部\_fvdb.json', encoding='utf-8'))
print('== nodes 前 6 ==')
for k in list(d['nodes'])[:6]:
    print(' ', k, json.dumps(d['nodes'][k], ensure_ascii=False)[:220])
print('\n== paths 样本 ==')
k = list(d['paths'])[2]
print(' ', k, json.dumps(d['paths'][k], ensure_ascii=False)[:200])
print('\n== models 全部 14 ==')
for m in d['models']:
    print(' ', m['n'], '|', m.get('eq'), '|', m.get('ctry'), '| docs', m.get('c'))
print('\n== item 的 l3 与 model 关联示例 ==')
m = d['models'][0]
ids = set(m['ids'])
hit = [it for it in d['items'] if it['i'] in ids][:2]
for it in hit:
    print(' ', it['i'], '|', it['c'], '|', it['t'][:60])
print('\n== news 样本 ==')
print(json.dumps(d['news'][0], ensure_ascii=False)[:300])
print('\n== cp 样本 ==')
print(json.dumps(d['cp'][0], ensure_ascii=False)[:300])
