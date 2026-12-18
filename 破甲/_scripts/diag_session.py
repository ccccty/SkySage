# -*- coding: utf-8 -*-
import zstandard as zstd, json
SRC = r'C:\Users\50357\.dsh\sessions\--D-work-~5929~7A79~8C0B~65AD--\session-2cae7884-eb01-4956-9a63-9050813aece4\session.v4.jsonl.zstd'
dctx = zstd.ZstdDecompressor(); chunks = []
with open(SRC,'rb') as f, dctx.stream_reader(f) as r:
    while True:
        b = r.read(1<<20)
        if not b: break
        chunks.append(b)
lines = b''.join(chunks).decode('utf-8','replace').splitlines()
objs = []
for ln in lines:
    try: objs.append(json.loads(ln))
    except Exception: pass

# 统计 assistant/message 的 content 类型
from collections import Counter
c = Counter(); lens = Counter()
sample = None
for o in objs:
    if o.get('type') != 'assistant/message': continue
    msg = o['data'].get('message') or {}
    content = msg.get('content')
    if not isinstance(content, list):
        c['non-list'] += 1; continue
    for blk in content:
        bt = blk.get('type'); c[bt] += 1
        if bt == 'text':
            lens[o['data'].get('turn')] += len(blk.get('text') or '')
            if sample is None and len(blk.get('text') or '') > 400:
                sample = (o['data'].get('turn'), blk['text'][:300])
print('content block types:', dict(c))
print('text length per turn:', dict(list(lens.items())[:12]))
print('sample:', sample)

# 用户消息 kind 分布
uk = Counter()
for o in objs:
    if o.get('type') != 'user/message': continue
    uk[(o['data'].get('source') or {}).get('kind')] += 1
print('user source kinds:', dict(uk))
