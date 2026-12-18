# -*- coding: utf-8 -*-
"""导入采集页面（2804 条），并用 页面+文献+动态 三源文本重抽型号参数。"""
import sys, os, json, hashlib
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, model_gateway

D = json.load(open(os.path.join(ROOT, '七部', '_fvdb.json'), encoding='utf-8'))
now = core.now()

with core.connect() as conn:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS weapon_pages(
      url TEXT PRIMARY KEY, kind TEXT, title TEXT, genre TEXT, category TEXT,
      equip TEXT, range_band TEXT, platform TEXT, topic TEXT, region TEXT, body_kind TEXT,
      excerpt TEXT, fetched_ts INTEGER, meta TEXT);
    CREATE INDEX IF NOT EXISTS ix_pages_cat ON weapon_pages(category);
    """)
    n = 0
    for p in D.get('cp') or []:
        conn.execute("INSERT OR REPLACE INTO weapon_pages VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (p.get('u'), p.get('k'), p.get('t'), p.get('g'), p.get('c'),
                      ','.join(p.get('e') or []), p.get('r'), p.get('p'), p.get('s'),
                      ','.join(p.get('n') or []), p.get('b'), (p.get('d') or '')[:2000],
                      p.get('ts'), core.dump({k: p.get(k) for k in ('cf', 'ni', 'np', 'nv', 'tid') if p.get(k)})))
        n += 1
print(json.dumps({'pages': n, 'total': core.one('SELECT COUNT(*) n FROM weapon_pages')['n']}, ensure_ascii=False))

FIELDS = ['射程', '飞行速度', '弹长', '弹径', '发射重量', '弹头重量', '制导方式', '推进方式', '服役年份', '战斗部类型']
SYSTEM = ('你是装备参数抽取器。只从给定文本抽取明确写出的数值或事实，抽不到就返回空字符串，严禁推测、换算或编造。'
          '输出 JSON 对象，键固定为：' + '、'.join(FIELDS) + '，值为字符串（保留原文单位）。不要输出解释。')

def gather(model, alias):
    keys = [k for k in (alias, model.split(' ')[0], model.split(' ')[-1]) if k and len(k) > 2]
    docs, pages = [], []
    for k in keys:
        docs += core.rows("SELECT id, title, abstract FROM weapon_docs WHERE title LIKE ? OR abstract LIKE ? LIMIT 6",
                          ('%' + k + '%', '%' + k + '%'))
        pages += core.rows("SELECT url, title, excerpt FROM weapon_pages WHERE title LIKE ? OR excerpt LIKE ? OR topic LIKE ? LIMIT 6",
                           ('%' + k + '%', '%' + k + '%', '%' + k + '%'))
    return docs[:6], pages[:6]

def extract(name, docs, pages):
    chunks = []
    for d in docs:
        chunks.append('[文献 %s] %s\n%s' % (d['id'], d['title'] or '', (d['abstract'] or '')[:800]))
    for p in pages:
        chunks.append('[页面 %s] %s\n%s' % (p['url'], p['title'] or '', (p['excerpt'] or '')[:800]))
    if not chunks:
        return None, 'no-source'
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': '型号：%s\n\n' % name + '\n\n'.join(chunks)}]
    try:
        out, _ = model_gateway.chat(messages, max_tokens=1400)
    except Exception as exc:
        return None, str(exc)[:100]
    s, e = out.find('{'), out.rfind('}')
    if s < 0 or e <= s:
        return None, 'no-json'
    try:
        return json.loads(out[s:e + 1]), ''
    except ValueError:
        return None, 'bad-json'

saved = 0
report = []
for m in core.rows('SELECT id, name, alias FROM weapon_models ORDER BY docs_count DESC'):
    docs, pages = gather(m['name'], m['alias'] or '')
    data, err = extract(m['name'], docs, pages)
    if not data:
        report.append({'model': m['name'], 'status': err, 'docs': len(docs), 'pages': len(pages)})
        continue
    cnt = 0
    for key in FIELDS:
        val = (data.get(key) or '').strip()
        if not val or val in ('空', '无', '未知', 'N/A', '-', 'null'):
            continue
        pid = 'wpar_' + hashlib.md5((m['id'] + key).encode('utf-8')).hexdigest()[:14]
        core.execute("INSERT OR REPLACE INTO weapon_params VALUES(?,?,?,?,?,?,?,?)",
                     (pid, m['id'], key, val, '', (docs[0]['id'] if docs else (pages[0]['url'] if pages else '')), 0.7, core.dump({})))
        cnt += 1
    saved += cnt
    report.append({'model': m['name'], 'status': 'ok', 'params': cnt, 'docs': len(docs), 'pages': len(pages)})
print(json.dumps({'saved': saved, 'report': report}, ensure_ascii=False, indent=1))
