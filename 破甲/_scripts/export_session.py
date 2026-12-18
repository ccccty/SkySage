# -*- coding: utf-8 -*-
"""把 DSH 会话导出为 Markdown（用户消息 + 助手完整文本 + 工具调用统计）。"""
import zstandard as zstd, json, os, datetime

SRC = r'C:\Users\50357\.dsh\sessions\--D-work-~5929~7A79~8C0B~65AD--\session-2cae7884-eb01-4956-9a63-9050813aece4\session.v4.jsonl.zstd'
OUT = r'D:\work\天穹谋断\docs\对话导出_天穹谋断_20261125.md'

dctx = zstd.ZstdDecompressor(); chunks = []
with open(SRC, 'rb') as f, dctx.stream_reader(f) as r:
    while True:
        b = r.read(1 << 20)
        if not b:
            break
        chunks.append(b)
lines = b''.join(chunks).decode('utf-8', 'replace').splitlines()
objs = []
for l in lines:
    if not l.strip():
        continue
    try:
        objs.append(json.loads(l))
    except Exception:
        pass

meta = next((o for o in objs if o.get('type') == 'session'), {})
turns = {}
order = []
def ensure(t):
    if t not in turns:
        turns[t] = {'user': [], 'assistant': [], 'tools': 0, 'ts': None}
        order.append(t)
    return turns[t]

cur = None
for o in objs:
    ty = o.get('type'); d = o.get('data') or {}
    if ty == 'turn/start':
        cur = d.get('turn'); ensure(cur)
        if o.get('time'):
            turns[cur]['ts'] = o['time']
    elif ty == 'user/message':
        kind = (d.get('source') or {}).get('kind')
        if kind != 'user':
            continue
        text = '\n'.join((b.get('text') or '') for b in (d.get('content') or []) if b.get('type') == 'text').strip()
        if not text or text.startswith('<'):
            continue
        t = cur if cur is not None else (min(order) if order else 1)
        ensure(t)['user'].append(text)
    elif ty == 'tool/call':
        t = d.get('turn')
        if isinstance(t, int):
            ensure(t)['tools'] += 1
    elif ty == 'assistant/message':
        t = d.get('turn')
        rec = ensure(t)
        for ev in (d.get('stream') or []):
            if ev.get('type') == 'text-chunks':
                txt = ''.join(ev.get('texts') or [])
                if txt.strip():
                    rec['assistant'].append(txt)
            elif ev.get('type') == 'tool-call-chunks':
                rec['chunks'] = rec.get('chunks', 0) + 1

nums = sorted(t for t in order if isinstance(t, int))
# 合并同一 turn 内的多段文本（保留换行）
def join_text(parts):
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if out and not out[-1].endswith('\n'):
            out.append('\n\n')
        out.append(p)
    return ''.join(out)

def ts(v):
    if not v:
        return ''
    try:
        return datetime.datetime.fromtimestamp(v / 1000).strftime('%Y-%m-%d %H:%M')
    except Exception:
        return ''

lines_out = []
lines_out.append('# 天穹谋断 · 对话导出\n')
lines_out.append('| 项 | 值 |')
lines_out.append('|---|---|')
lines_out.append('| 会话 ID | %s |' % (meta.get('id', '')))
lines_out.append('| 工作目录 | %s |' % (meta.get('cwd', '')))
lines_out.append('| 会话创建 | %s |' % ts(meta.get('createdAt')))
lines_out.append('| 导出时间 | %s |' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
lines_out.append('| 轮次 | %d |' % len(nums))
total_user = sum(len(turns[t]['user']) for t in nums)
total_tools = sum(turns[t]['tools'] for t in nums)
lines_out.append('| 用户消息 | %d 条 |' % total_user)
lines_out.append('| 工具调用 | %d 次 |' % total_tools)
lines_out.append('')
lines_out.append('---\n')

for i, t in enumerate(nums, 1):
    rec = turns[t]
    head = '## 第 %d 轮' % i
    if rec['ts']:
        head += ' · ' + ts(rec['ts'])
    if rec['tools']:
        head += ' · 工具调用 %d 次' % rec['tools']
    lines_out.append(head + '\n')
    if rec['user']:
        for u in rec['user']:
            lines_out.append('**用户**\n')
            for ln in u.splitlines():
                lines_out.append(('> ' + ln) if ln.strip() else '>')
            lines_out.append('')
    body = join_text(rec['assistant'])
    if body:
        lines_out.append('**助手**\n')
        lines_out.append(body)
        lines_out.append('')
    else:
        lines_out.append('*（本轮无文本输出，仅工具调用）*\n')
    lines_out.append('---\n')

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines_out))
size = os.path.getsize(OUT)
print('written', OUT, round(size / 1024, 1), 'KB')
print('turns', len(nums), 'user msgs', total_user, 'tool calls', total_tools)
print('assistant chars', sum(len(join_text(turns[t]['assistant'])) for t in nums))
