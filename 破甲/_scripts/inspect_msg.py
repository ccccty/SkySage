# -*- coding: utf-8 -*-
import zstandard as zstd, json

SRC = r'C:\Users\50357\.dsh\sessions\--D-work-~5929~7A79~8C0B~65AD--\session-2cae7884-eb01-4956-9a63-9050813aece4\session.v4.jsonl.zstd'
dctx = zstd.ZstdCompressor() if False else zstd.ZstdDecompressor()
chunks = []
with open(SRC, 'rb') as f, dctx.stream_reader(f) as r:
    while True:
        b = r.read(1 << 20)
        if not b:
            break
        chunks.append(b)
lines = b''.join(chunks).decode('utf-8', 'replace').splitlines()

def sample(t, n=2):
    got = 0
    for ln in lines:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if o.get('type') != t:
            continue
        print('=====', t, 'seq', o.get('seq'))
        d = o.get('data', {})
        print('  data keys:', list(d.keys())[:12])
        for k, v in d.items():
            sv = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            print('   ', k, '=', str(sv)[:260].replace('\n', ' '))
        got += 1
        if got >= n:
            break

sample('user/message', 2)
sample('assistant/message', 1)
sample('turn/start', 1)
