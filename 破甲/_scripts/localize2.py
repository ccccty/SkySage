# -*- coding: utf-8 -*-
"""全库中文化 v2：覆盖情报中心全部 intel 条目（不只天网），并补翻摘要。"""
import sys, os, re, json, hashlib, threading, time, argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, model_gateway

STATE = os.path.join(ROOT, 'runtime', 'localize_state2.json')
CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]'); KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]'); LAT = re.compile(r'[A-Za-z]')
SENT_SPLIT = re.compile(r'(?<=[。！？；!?;\.])\s*')
LOCK = threading.Lock()
SYSTEM = ('你是防务情报译者。把用户给出的内容译为简体中文，保留型号、编号、机构名、人名与专有名词的通行译法；'
          '保持原有段落结构；只输出译文，不要解释、不要加注原文、不要代码围栏。')

def classify(text):
    t = (text or '').strip()
    if not t: return 'empty'
    n = len(t); cjk=len(CJK.findall(t)); kana=len(KANA.findall(t)); hang=len(HANGUL.findall(t)); lat=len(LAT.findall(t))
    if kana >= 20 and kana/n > 0.06: return 'ja'
    if hang >= 20 and hang/n > 0.06: return 'ko'
    if cjk/n >= 0.25: return 'zh'
    if lat/n > 0.45: return 'en'
    return 'mixed' if cjk else 'other'

def is_zh(t): return classify(t) == 'zh'

def chunks_of(text, size=1600):
    parts = [p.strip() for p in re.split(r'\n{2,}', text) if p.strip()]
    out, buf = [], ''
    for p in parts:
        if len(p) > size:
            for s in [x for x in SENT_SPLIT.split(p) if x.strip()]:
                if len(buf) + len(s) > size and buf: out.append(buf); buf = ''
                buf += s
                if len(buf) >= size: out.append(buf); buf = ''
            continue
        if len(buf) + len(p) > size and buf: out.append(buf); buf = ''
        buf += ('\n\n' if buf else '') + p
    if buf: out.append(buf)
    return out or [text]

def ask(text, tries=2):
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': text}]
    for attempt in range(tries):
        try:
            out, _ = model_gateway.chat(messages, max_tokens=min(8000, max(1200, int(len(text) * 1.6))))
            out = (out or '').strip()
            if out: return out
        except Exception:
            if attempt == tries - 1: raise
            time.sleep(3)
    return ''

def translate(text):
    if not text or is_zh(text): return text
    return '\n\n'.join(x for x in (ask(b) for b in chunks_of(text)) if x) or text

def load_state():
    try: return json.load(open(STATE, encoding='utf-8'))
    except Exception: return {}

def save_state(s):
    with LOCK: json.dump(s, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False)

def scan():
    rows = core.rows("SELECT d.id, d.title, v.id vid, v.content, v.metadata FROM documents d "
                     "JOIN document_versions v ON v.id=d.current_version_id WHERE d.kind='intel'")
    need = []
    for r in rows:
        meta = json.loads(r['metadata'] or '{}')
        if is_zh(r['title']) and is_zh(r['content']) and is_zh(meta.get('summary') or '已处理'):
            continue
        need.append(r)
    return need

def run_doc(row):
    meta = json.loads(row['metadata'] or '{}')
    title = row['title'] if is_zh(row['title']) else translate(row['title'])
    content = row['content'] if is_zh(row['content']) else translate(row['content'] or '')
    summary = meta.get('summary') or ''
    if not is_zh(summary):
        localized = meta.get('desc_zh') or ''
        summary = localized if is_zh(localized) else translate(summary or content[:300])
    meta.setdefault('original_title', row['title'])
    meta['title_zh'] = title
    meta['summary'] = summary
    meta['summary_language'] = 'zh'
    meta['translated_at'] = core.now()
    meta['translated_by'] = 'deepseek'
    with core.connect() as conn:
        conn.execute('UPDATE documents SET title=? WHERE id=?', (title, row['id']))
        conn.execute('UPDATE document_versions SET content=?, hash=?, metadata=? WHERE id=?',
                     (content, hashlib.sha256(content.encode()).hexdigest(), core.dump(meta), row['vid']))
    return {'id': row['id'], 'title': title[:36], 'chars': len(content)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--limit', type=int, default=0)
    args = ap.parse_args()
    state = load_state()
    tasks = [r for r in scan() if not state.get(r['id'], {}).get('done')]
    if args.limit: tasks = tasks[:args.limit]
    print(json.dumps({'pending': len(tasks), 'workers': args.workers}, ensure_ascii=False), flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_doc, row): row for row in tasks}
        for fut in as_completed(futures):
            row = futures[fut]
            try:
                info = fut.result(); state[row['id']] = {'done': True}; done += 1
                print(json.dumps({'ok': info, 'progress': done}, ensure_ascii=False), flush=True)
            except Exception as exc:
                state[row['id']] = {'done': False, 'error': str(exc)[:160]}
                print(json.dumps({'fail': row['id'], 'error': str(exc)[:160]}, ensure_ascii=False), flush=True)
            save_state(state)
    print(json.dumps({'finished': done, 'total': len(tasks)}, ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
