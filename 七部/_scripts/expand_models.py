# -*- coding: utf-8 -*-
"""扩充武器型号表：从 8289 条文献题名里提取型号代号，补进 weapon_models 并建立文献关联。"""
import sys, os, re, json, hashlib, collections
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

# 型号代号：全大写字母开头，可带数字/横线/斜杠，长度 3-14；排除常见缩写噪声
PAT = re.compile(r'\b([A-Z]{1,5}(?:[-/][A-Z0-9]{1,6}){1,3}|\b(?:DF|SM|SS|AGM|AIM|RIM|THAAD|PAC|ATACMS|JASSM|JSOW|HIMARS|TOMAHAWK|PATRIOT|IRON DOME|SARMAT|AVANGARD|KINZHAL|ZIRCON|ISKANDER|CALIBER|BRIMSTONE|STORM SHADOW|NASAMS|ASTER|SPEAR|METEOR|EXOCET|HARPOON|HELLFIRE|JAVELIN|TRIDENT|MINUTEMAN|PERSHING|SCUD)\b)\b')
NOISE = {'HTTP','HTTPS','DOI','PDF','IEEE','AIAA','USA','USSR','NATO','UAV','UAS','C4ISR','C2','C3','GPS','INS','SAR','IR','RF','MDO','CFD','MDA','CRS','RAND','CSIS','IISS','SIPRI','AI','ML','GPU','CPU','API','JSON','XML','HTML','CSS','SQL','U','S','A','I','II','III','IV','V','VI'}

titles = core.rows('SELECT id, title, year, category FROM weapon_docs WHERE title IS NOT NULL')
counter = collections.Counter()
hits = collections.defaultdict(list)
for t in titles:
    seen = set()
    for m in PAT.finditer(t['title'] or ''):
        code = m.group(1).strip().upper()
        if code in NOISE or len(code) < 3:
            continue
        if code in seen:
            continue
        seen.add(code)
        counter[code] += 1
        hits[code].append(t)

# 已有型号名与别名，避免重复
existing = set()
for m in core.rows('SELECT name, alias FROM weapon_models'):
    for v in (m['name'], m['alias']):
        if v:
            existing.add(v.upper())

candidates = [(code, n) for code, n in counter.most_common(400) if n >= 3 and code not in existing]
print('候选型号', len(candidates), 'top:', candidates[:15])

now = core.now()
added = 0
links = 0
for code, n in candidates[:120]:
    mid = 'wm_' + hashlib.md5(('X:' + code).encode('utf-8')).hexdigest()[:12]
    if core.one('SELECT id FROM weapon_models WHERE id=?', (mid,)):
        continue
    l3 = collections.Counter()
    for t in hits[code]:
        l3[t['category']] += 1
    meta = {'l3': [[c, n2] for c, n2 in l3.most_common(8)], 'eqs': [], 'kw': code, 'source': 'extracted'}
    core.execute("INSERT OR REPLACE INTO weapon_models VALUES(?,?,?,?,?,?,?,?,?)",
                 (mid, code, code, '', '', n, len(l3), core.dump(meta), now))
    added += 1
    for t in hits[code][:30]:
        core.execute("INSERT OR IGNORE INTO weapon_doc_models VALUES(?,?)", (t['id'], mid))
        links += 1
    for c, n2 in l3.most_common(8):
        path = core.one('SELECT path, name FROM weapon_taxonomy WHERE code=?', (c,)) or {}
        chain = (path.get('path') or '').split(' / ')
        core.execute("INSERT OR REPLACE INTO weapon_parts VALUES(?,?,?,?,?,?,?)",
                     ('wp_%s_%s' % (mid[3:], c.replace('.', '')), mid, c, path.get('name') or c,
                      chain[0] if chain else '', chain[1] if len(chain) > 1 else '', int(n2)))
print(json.dumps({'added_models': added, 'doc_links': links,
                  'models_total': core.one('SELECT COUNT(*) n FROM weapon_models')['n']}, ensure_ascii=False))
