# -*- coding: utf-8 -*-
"""把情报中心与研报中心的非中文条目统一清洗为简体中文。

流程：扫描 → 分段翻译（并发）→ 写回 documents / manuscripts → 记录断点。
用法： python localize.py [--workers 4] [--scope all|docs|ms] [--limit 0]
"""
import sys, os, re, json, hashlib, argparse, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, model_gateway

STATE = os.path.join(ROOT, 'runtime', 'localize_state.json')
CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]')
LAT = re.compile(r'[A-Za-z]')
SENT_SPLIT = re.compile(r'(?<=[。！？；!?;\.])\s*')
LOCK = threading.Lock()

SYSTEM = ('你是防务情报译者。把用户给出的内容译为简体中文，保留型号、编号、机构名、人名与专有名词的通行译法；'
          '保持原有段落与条目结构；只输出译文，不要解释、不要加注原文、不要代码围栏。')

def classify(text):
    t = (text or '').strip()
    if not t:
        return 'empty'
    n = len(t)
    cjk = len(CJK.findall(t)); kana = len(KANA.findall(t)); hang = len(HANGUL.findall(t)); lat = len(LAT.findall(t))
    if kana >= 20 and kana / n > 0.06:
        return 'ja'
    if hang >= 20 and hang / n > 0.06:
        return 'ko'
    if cjk / n >= 0.25:
        return 'zh'
    if lat / n > 0.45:
        return 'en'
    return 'mixed' if cjk else 'other'

def is_zh(text):
    return classify(text) == 'zh'

def chunks_of(text, size=1600):
    """按段落聚合成 <=size 字的块，避免把句子切断。"""
    parts = [p.strip() for p in re.split(r'\n{2,}', text) if p.strip()]
    out, buf = [], ''
    for p in parts:
        if len(p) > size:
            sents = [s for s in SENT_SPLIT.split(p) if s.strip()]
            for s in sents:
                if len(buf) + len(s) > size and buf:
                    out.append(buf); buf = ''
                buf += s
                if len(buf) >= size:
                    out.append(buf); buf = ''
            continue
        if len(buf) + len(p) > size and buf:
            out.append(buf); buf = ''
        buf += ('\n\n' if buf else '') + p
    if buf:
        out.append(buf)
    return out or [text]

def ask(text, tries=2):
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': text}]
    for attempt in range(tries):
        try:
            out, meta = model_gateway.chat(messages, max_tokens=min(8000, max(1500, int(len(text) * 1.6))))
            out = (out or '').strip()
            if out:
                return out
        except Exception as exc:
            if attempt == tries - 1:
                raise
            time.sleep(3)
    return ''

def translate(text, label=''):
    """整段翻译：先切块逐块译，再拼回。"""
    if not text or is_zh(text):
        return text, False
    blocks = chunks_of(text)
    outs = []
    for block in blocks:
        outs.append(ask(block))
    joined = '\n\n'.join(x for x in outs if x)
    return joined or text, bool(joined)

def load_state():
    try:
        return json.load(open(STATE, encoding='utf-8'))
    except Exception:
        return {}

def save_state(state):
    with LOCK:
        json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False)

def scan_docs():
    rows = core.rows("SELECT d.id, d.title, v.id vid, v.content, v.metadata FROM documents d "
                     "JOIN document_versions v ON v.id=d.current_version_id "
                     "WHERE json_extract(v.metadata,'$.platform')='tianwang'")
    return [r for r in rows if not is_zh(r['title']) or (r['content'] and not is_zh(r['content']))]

def scan_ms():
    rows = core.rows("SELECT id, title, content FROM manuscripts WHERE kind IN ('intelligence','proposal')")
    return [r for r in rows if not is_zh(r['title']) or not is_zh(r['content'])]

def localize_doc(row, state):
    did = row['id']
    title, t_done = translate(row['title'], did)
    content, c_done = translate(row['content'] or '', did)
    meta = json.loads(row['metadata'] or '{}')
    meta.setdefault('original_title', row['title'])
    meta['title_zh'] = title
    meta['summary_language'] = 'zh'
    meta['summary'] = (content or '')[:200].strip()
    meta['translated_at'] = core.now()
    meta['translated_by'] = 'deepseek'
    with core.connect() as conn:
        conn.execute('UPDATE documents SET title=? WHERE id=?', (title, did))
        conn.execute('UPDATE document_versions SET content=?, hash=?, metadata=? WHERE id=?',
                     (content, hashlib.sha256(content.encode()).hexdigest(), core.dump(meta), row['vid']))
    return {'kind': 'doc', 'id': did, 'title': title[:40], 'chars': len(content)}

def localize_ms(row, state):
    mid = row['id']
    title, _ = translate(row['title'], mid)
    content, ok = translate(row['content'] or '', mid)
    meta = json.loads((core.one('SELECT metadata FROM manuscripts WHERE id=?', (mid,)) or {}).get('metadata') or '{}')
    meta.setdefault('original_title', row['title'])
    meta['title_zh'] = title
    meta['translated_at'] = core.now()
    meta['translated_by'] = 'deepseek'
    meta['summary_language'] = 'zh'
    with core.connect() as conn:
        conn.execute('UPDATE manuscripts SET title=?, content=?, metadata=?, updated_at=? WHERE id=?',
                     (title, content, core.dump(meta), core.now(), mid))
        conn.execute('UPDATE manuscript_versions SET content=?, metadata=? WHERE manuscript_id=? AND revision=(SELECT revision FROM manuscripts WHERE id=?)',
                     (content, core.dump(meta), mid, mid))
        conn.execute('UPDATE portal_report_editions SET summary=? WHERE manuscript_id=? AND is_current=1',
                     ((content or '')[:400].strip(), mid))
    return {'kind': 'ms', 'id': mid, 'title': title[:40], 'chars': len(content)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--scope', default='all', choices=['all', 'docs', 'ms'])
    ap.add_argument('--limit', type=int, default=0)
    args = ap.parse_args()

    state = load_state()
    tasks = []
    if args.scope in ('all', 'ms'):
        for row in scan_ms():
            if state.get('ms:' + row['id'], {}).get('done'):
                continue
            tasks.append(('ms', row))
    if args.scope in ('all', 'docs'):
        for row in scan_docs():
            if state.get('doc:' + row['id'], {}).get('done'):
                continue
            tasks.append(('doc', row))
    if args.limit:
        tasks = tasks[:args.limit]
    print(json.dumps({'pending': len(tasks), 'workers': args.workers}, ensure_ascii=False), flush=True)

    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {}
        for kind, row in tasks:
            fn = localize_ms if kind == 'ms' else localize_doc
            futures[pool.submit(fn, row, state)] = (kind, row)
        for fut in as_completed(futures):
            kind, row = futures[fut]
            key = ('ms:' if kind == 'ms' else 'doc:') + row['id']
            try:
                info = fut.result()
                state[key] = {'done': True, 'at': core.now()}
                done += 1
                print(json.dumps({'ok': info, 'progress': done}, ensure_ascii=False), flush=True)
            except Exception as exc:
                state[key] = {'done': False, 'error': str(exc)[:200]}
                print(json.dumps({'fail': row['id'], 'error': str(exc)[:200]}, ensure_ascii=False), flush=True)
            save_state(state)
    print(json.dumps({'finished': done, 'total': len(tasks)}, ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
