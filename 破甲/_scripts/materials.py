# -*- coding: utf-8 -*-
"""从 _fvdb.json 与 platform.sqlite3 抽取真实素材片段，按专题打包为提示词材料。"""
import json
import os
import re
import sqlite3

ROOT = r'D:\work\天穹谋断'
FVDB = os.path.join(ROOT, '七部', '_fvdb.json')
DB = os.path.join(ROOT, 'runtime', 'platform.sqlite3')

_cache = {}


def _db():
    if 'db' not in _cache:
        conn = sqlite3.connect(DB)
        conn.row_factory = sqlite3.Row
        _cache['db'] = conn
    return _cache['db']


def fvdb():
    if 'fv' not in _cache:
        _cache['fv'] = json.load(open(FVDB, encoding='utf-8'))
    return _cache['fv']


def nodes():
    return fvdb()['nodes']


def items():
    return fvdb()['items']


def news():
    return fvdb()['news']


def models():
    return fvdb()['models']


def intel_docs():
    """情报库 kind='intel' 的条目：标题、摘要、正文前 600 字、时间、topic。"""
    if 'intel' in _cache:
        return _cache['intel']
    conn = _db()
    rows = conn.execute("""
        select d.id, d.title, v.content, v.metadata
        from documents d join document_versions v on v.id = d.current_version_id
        where d.kind = 'intel'
    """).fetchall()
    out = []
    for r in rows:
        try:
            meta = json.loads(r['metadata'] or '{}')
        except Exception:
            meta = {}
        title = meta.get('title_zh') or meta.get('title') or r['title'] or ''
        body = (r['content'] or '').replace('\n', ' ')
        summary = meta.get('summary') or meta.get('desc_zh') or ''
        out.append({
            'id': r['id'],
            'title': title,
            'summary': summary,
            'body': body[:600],
            'published_at': (meta.get('published_at') or '')[:10],
            'topic': meta.get('topic') or '',
            'countries': meta.get('countries') or [],
            'source': meta.get('source') or '',
            'text': (title + ' ' + summary + ' ' + body),
        })
    _cache['intel'] = out
    return out


def _hit(text, kws):
    t = (text or '').lower()
    return any(k.lower() in t for k in kws if k)


def item_by_id():
    if 'byid' not in _cache:
        _cache['byid'] = {it['i']: it for it in items()}
    return _cache['byid']


def model_by_name(name):
    for m in models():
        if m['n'] == name or m.get('kw') == name:
            return m
    return None


def node_name(code):
    return nodes().get(code, code)


def _fmt_item(it, abstract_len=520):
    parts = []
    head = '[%s] %s' % (it['i'], it.get('t') or '')
    if it.get('yr'):
        head += '（%s）' % it['yr']
    if it.get('oc'):
        head += '，%s' % it['oc']
    parts.append(head)
    code = it.get('c')
    if code:
        parts.append('  节点：%s %s' % (code, node_name(code)))
    tags = []
    if it.get('e'):
        tags.append('装备：' + '/'.join(it['e']))
    if it.get('p'):
        tags.append('平台：' + '/'.join(it['p']))
    if it.get('y'):
        tags.append('国别：' + '/'.join(it['y']))
    if it.get('r'):
        tags.append('射程属类：' + '/'.join(it['r']))
    if tags:
        parts.append('  ' + '；'.join(tags))
    if it.get('n'):
        parts.append('  摘要：' + it['n'][:abstract_len])
    return '\n'.join(parts)


def collect_items(kws=None, l3=None, ids=None, limit=12):
    kws = kws or []
    l3 = l3 or []
    picked = []
    seen = set()
    byid = item_by_id()
    for i in (ids or []):
        it = byid.get(i)
        if it and i not in seen:
            picked.append(it)
            seen.add(i)
    pool = items()
    if l3:
        cand = [it for it in pool if it.get('c') in l3 and it.get('n')]
        cand.sort(key=lambda x: (len(x.get('n') or ''), x.get('yr') or 0), reverse=True)
        for it in cand:
            if it['i'] in seen:
                continue
            picked.append(it)
            seen.add(it['i'])
            if len(picked) >= limit:
                break
    if kws:
        cand = [it for it in pool if it.get('n') and _hit((it.get('t') or '') + ' ' + (it.get('n') or ''), kws)]
        cand.sort(key=lambda x: (x.get('yr') or 0, len(x.get('n') or '')), reverse=True)
        for it in cand:
            if it['i'] in seen:
                continue
            picked.append(it)
            seen.add(it['i'])
            if len(picked) >= limit:
                break
    return picked[:limit]


def _score(text, kws):
    t = (text or '').lower()
    return sum(1 for k in kws if k and k.lower() in t)


def collect_news(kws=None, topic=None, limit=8):
    kws = kws or []
    scored = []
    for nw in news():
        txt = (nw.get('t') or '') + ' ' + (nw.get('ab') or '') + ' ' + ' '.join(nw.get('kw') or [])
        sc = _score(txt, kws)
        if not sc:
            continue
        if (nw.get('lg') or '') == 'zh':
            sc += 1
        scored.append((sc, nw.get('ts') or 0, nw))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [n for _, _, n in scored[:limit]]


def collect_intel(kws=None, limit=8, min_len=60):
    kws = kws or []
    scored = []
    for d in intel_docs():
        if len(d['body']) < min_len:
            continue
        head = _score(d['title'], kws) * 3 + _score(d['summary'], kws) * 2 + _score(d['body'], kws)
        if head:
            scored.append((head, d['published_at'], d))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [d for _, _, d in scored[:limit]]


def _fmt_news(nw):
    line = '[%s] %s' % (nw.get('ds', ''), nw.get('t') or '')
    if nw.get('ab'):
        line += '\n  摘要：' + nw['ab'][:420]
    if nw.get('kw'):
        line += '\n  关键词：' + '/'.join(nw['kw'])
    return line


def _fmt_intel(d):
    line = '[%s] %s' % (d['published_at'], d['title'][:120])
    if d['topic']:
        line += '（topic=%s）' % d['topic']
    body = (d['summary'] or '') + ' ' + d['body']
    body = re.sub(r'\s+', ' ', body).strip()
    if body:
        line += '\n  摘录：' + body[:300]
    return line


def pack(brief):
    """brief: {kw, l3, ids, model, news_kw, news_topic, intel_kw}"""
    blocks = []
    mnames = brief.get('model')
    if mnames:
        for name in ([mnames] if isinstance(mnames, str) else mnames):
            m = model_by_name(name)
            if not m:
                continue
            l3dist = '、'.join('%s %s（%d 条）' % (c, node_name(c), n) for c, n in (m.get('l3') or [])[:6])
            blocks.append(
                '型号库记录\n名称：%s\n英文关键词：%s\n装备类型：%s\n国别：%s\n关联文献数：%d\n'
                '三级节点分布：%s\n文献编号：%s' % (
                    m['n'], m.get('kw'), m.get('eq'), m.get('ctry'), m.get('c', 0), l3dist,
                    '、'.join((m.get('ids') or [])[:10])))
    ints = collect_intel(brief.get('intel_kw') or brief.get('kw'), brief.get('intel_limit', 8))
    if ints:
        blocks.append('情报库条目（共 %d 条样本）\n' % len(ints) + '\n\n'.join(_fmt_intel(d) for d in ints))
    its = collect_items(brief.get('kw'), brief.get('l3'), brief.get('ids'), brief.get('item_limit', 12))
    if its:
        blocks.append('文献题录与摘要（共 %d 条样本）\n' % len(its) + '\n\n'.join(_fmt_item(it) for it in its))
    nws = collect_news(brief.get('news_kw') or brief.get('kw'), brief.get('news_topic'), brief.get('news_limit', 8))
    if nws:
        blocks.append('动态条目（共 %d 条样本）\n' % len(nws) + '\n\n'.join(_fmt_news(nw) for nw in nws))
    return '\n\n====\n\n'.join(blocks)
