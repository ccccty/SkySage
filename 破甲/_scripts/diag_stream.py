# -*- coding: utf-8 -*-
import zstandard as zstd, json
from collections import Counter
SRC = r'C:\Users\50357\.dsh\sessions\--D-work-~5929~7A79~8C0B~65AD--\session-2cae7884-eb01-4956-9a63-9050813aece4\session.v4.jsonl.zstd'
dctx = zstd.ZstdDecompressor(); chunks=[]
with open(SRC,'rb') as f, dctx.stream_reader(f) as r:
    while True:
        b = r.read(1<<20)
        if not b: break
        chunks.append(b)
lines = b''.join(chunks).decode('utf-8','replace').splitlines()
objs, bad = [], 0
for l in lines:
    if not l.strip():
        continue
    try:
        objs.append(json.loads(l))
    except Exception:
        bad += 1
print('parsed', len(objs), 'bad', bad)

st = Counter()
for o in objs:
    if o.get('type') != 'assistant/message': continue
    for ev in (o['data'].get('stream') or []):
        st[str(ev.get('type'))[:40]] += 1
print('stream event types:', dict(st.most_common(12)))

shown = 0
for o in objs:
    if o.get('type') != 'assistant/message': continue
    for ev in (o['data'].get('stream') or []):
        t = str(ev.get('type'))
        if 'text' in t and shown < 2:
            print('---', t, 'keys', list(ev.keys()))
            print(json.dumps(ev, ensure_ascii=False)[:500])
            shown += 1
