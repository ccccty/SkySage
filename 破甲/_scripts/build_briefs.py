# -*- coding: utf-8 -*-
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
import materials
from _spec import CATS

OUT = r'D:\work\天穹谋断\破甲\_data\briefs.json'
os.makedirs(os.path.dirname(OUT), exist_ok=True)


def normalize(b):
    """为型号类专题补齐节点码与精确检索词，避免摘要池被泛词污染。"""
    b = dict(b)
    name = b.get('model')
    if name:
        m = materials.model_by_name(name)
        if m:
            codes = [c for c, _ in (m.get('l3') or [])][:2]
            b.setdefault('ids', (m.get('ids') or [])[:10])
            b['l3'] = sorted(set((b.get('l3') or []) + codes))
            kw = [m.get('kw') or '']
            cn = re.sub(r'[A-Za-z0-9\-\s]', '', m['n'])
            if cn:
                kw.append(cn)
            b['intel_kw'] = [k for k in kw if k]
            b['news_kw'] = [k for k in [m.get('kw'), cn] if k]
            b['item_limit'] = 14
    if not name:
        b.setdefault('intel_limit', 14)
        b.setdefault('news_limit', 10)
        b.setdefault('item_limit', 6)
    b.setdefault('item_limit', 12)
    return b


briefs = []
seq = 0
for cat, lst in CATS:
    for idx, raw in enumerate(lst, 1):
        seq += 1
        b = normalize(raw)
        m = materials.pack(b)
        briefs.append(dict(seq=seq, cat=cat, catno=idx, title=b['title'], topic=b['topic'],
                           materials=m, chars=len(m)))
        print('%02d %s %02d %-30s topic=%-8s 素材%d字' % (seq, cat, idx, b['title'], b['topic'], len(m)))

json.dump(briefs, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('total', len(briefs), 'min/max', min(b['chars'] for b in briefs), max(b['chars'] for b in briefs))
# 标题字数与查重
import sqlite3
conn = sqlite3.connect(materials.DB)
old = [r[0] for r in conn.execute("select title from manuscripts where kind='intelligence'")]
for b in briefs:
    t = b['title']
    print('%02d len=%d dup=%s' % (b['seq'], len(t), t in old))
