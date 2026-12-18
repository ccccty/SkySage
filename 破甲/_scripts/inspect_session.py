# -*- coding: utf-8 -*-
import zstandard as zstd, json, io, os

SRC = r'C:\Users\50357\.dsh\sessions\--D-work-~5929~7A79~8C0B~65AD--\session-2cae7884-eb01-4956-9a63-9050813aece4\session.v4.jsonl.zstd'
dctx = zstd.ZstdDecompressor()
chunks = []
with open(SRC, 'rb') as f:
    with dctx.stream_reader(f) as r:
        while True:
            buf = r.read(1 << 20)
            if not buf:
                break
            chunks.append(buf)
text = b''.join(chunks).decode('utf-8', 'replace')
lines = text.splitlines()
print('text', len(text) // 1024, 'KB, lines', len(lines))
types = {}
for ln in lines:
    try:
        o = json.loads(ln)
    except Exception:
        continue
    types[o.get('type')] = types.get(o.get('type'), 0) + 1
print('types', types)
for i, ln in enumerate(lines[:6]):
    o = json.loads(ln)
    print('---', i, o.get('type'), list(o.keys())[:10])
