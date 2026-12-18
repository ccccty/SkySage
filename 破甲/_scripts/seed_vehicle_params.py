# -*- coding: utf-8 -*-
import sys, os, json, hashlib
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

MAP = {
 'f35a': 'wm_736429a22afa',
 'm1a2': 'wm_4f8ab550fbf0',
 'ab_flight3': 'wm_ef220106b1de',
 't90m': 'wm_b56730c7894b',
 'b21': 'wm_14aace61c68e',
 'ford_cvn': 'wm_0132d0984bcd',
}
BASE = r'D:\work\天穹谋断\破甲\模型_装备'
saved = 0
for code, mid in MAP.items():
    d = os.path.join(BASE, code)
    if not os.path.isdir(d):
        print('missing', code); continue
    parts = json.load(open(os.path.join(d, 'parts.json'), encoding='utf-8'))
    model = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
    if isinstance(parts, dict):
        parts = parts.get('parts') or []
    model_params = model.get('params') or []
    n = 0
    for p in model_params:
        pid = 'wpar_' + hashlib.md5((mid + '__model__' + str(p.get('name'))).encode('utf-8')).hexdigest()[:14]
        core.execute('INSERT OR REPLACE INTO weapon_part_params VALUES(?,?,?,?,?,?,?,?,?,?)',
                     (pid, mid, '__model__', p.get('name'), str(p.get('value')), p.get('unit') or '',
                      p.get('source_type') or 'public', p.get('source_ref') or '', float(p.get('confidence') or 0.6),
                      core.dump({'key': p.get('key')})))
        n += 1
    for part in parts:
        for p in (part.get('params') or []):
            pid = 'wpar_' + hashlib.md5((mid + part['key'] + str(p.get('name'))).encode('utf-8')).hexdigest()[:14]
            core.execute('INSERT OR REPLACE INTO weapon_part_params VALUES(?,?,?,?,?,?,?,?,?,?)',
                         (pid, mid, part['key'], p.get('name'), str(p.get('value')), p.get('unit') or '',
                          p.get('source_type') or 'public', p.get('source_ref') or '', float(p.get('confidence') or 0.6),
                          core.dump({'part': part.get('name')})))
            n += 1
    core.execute('UPDATE weapon_models SET params=? WHERE id=?', (core.dump(model_params), mid))
    saved += n
    print(code, 'params', n)
print('saved', saved, 'total rows', core.one('SELECT COUNT(*) n FROM weapon_part_params')['n'])