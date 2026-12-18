# -*- coding: utf-8 -*-
"""增量收录：把 data/intel 下新切片得到的条目补详情，再交给导入脚本入库。

原先采集（intel_pull*.mjs）只写 jsonl，导入（tianwang_import.py）只读 details 目录，
中间缺一环，导致新采的条目永远进不了库。此脚本补上这一环。
"""
import sys, os, re, json, time
import urllib.request

ROOT = r'D:\work\天穹谋断'
BREAK = os.path.join(ROOT, '破甲')
DATA = os.path.join(BREAK, 'data', 'intel')
DET = os.path.join(DATA, 'details')
BASE = 'https://i.utenet.cn'
STATE = os.path.join(ROOT, 'runtime', 'ingest_state.json')

def load_jsonl_items():
    seen = {}
    for name in os.listdir(DATA):
        if not name.endswith('.jsonl'):
            continue
        path = os.path.join(DATA, name)
        for line in open(path, encoding='utf-8'):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            aid = row.get('articleId')
            if aid and aid not in seen:
                seen[aid] = row
    return seen

def main():
    items = load_jsonl_items()
    have = {f[:-5] for f in os.listdir(DET) if f.endswith('.json')}
    missing = {k: v for k, v in items.items() if k not in have and v.get('articleAddress')}
    print(json.dumps({'collected': len(items), 'details': len(have), 'missing': len(missing)}, ensure_ascii=False))
    if not missing:
        return
    saved = failed = 0
    for aid, row in missing.items():
        try:
            body = json.dumps({'articleId': aid}).encode()
            req = urllib.request.Request(BASE + '/server-api/api/search/rest/qb-search/intelligence/detail?secretName='
                                         + urllib.parse.quote(row['articleAddress']) + '&type=' + str(row.get('articleType') or 'C01'),
                                         headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode('utf-8'))
            obj = payload.get('object')
            if isinstance(obj, str):
                import base64, zlib
                obj = json.loads(zlib.decompress(base64.b64decode(obj)).decode('utf-8'))
            if obj:
                json.dump(obj, open(os.path.join(DET, aid + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
                saved += 1
            else:
                failed += 1
        except Exception as exc:
            failed += 1
            print('ERR', aid, str(exc)[:80], flush=True)
        time.sleep(1.2)
    print(json.dumps({'detail_saved': saved, 'failed': failed}, ensure_ascii=False))

if __name__ == '__main__':
    import urllib.parse
    main()
