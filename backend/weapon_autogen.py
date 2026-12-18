"""从近期情报抽取武器型号，写入型号库（自动生成，逐条带来源）。

只做抽取，不做推演：型号名、类别、国家、一句话定位与材料中明确给出的数值才入库；
材料没写的字段留空，参数记录 source_doc 与 confidence，前端可按来源复核。
"""
from __future__ import annotations

import json
import re

from . import core, model_gateway

CATEGORIES = ('弹道导弹', '巡航导弹', '反舰导弹', '防空导弹', '拦截弹', '高超声速武器',
              '无人机', '无人艇', '战斗机', '轰炸机', '运输机', '教练机', '直升机', '预警机',
              '坦克', '装甲车', '火炮', '火箭炮', '舰船', '潜艇', '雷达', '电子战装备',
              '轻武器', '其他')

NOISE = re.compile(r'(限量版|套装|套件|配件|附件|服饰|背包|玩具|模型|赛事|招聘)', re.I)
HULL_PREFIX = re.compile(r'^(USS|HMCS|HMS|MV|USCGC|INS|JS|FS|RFS|ARA|ESPS)\b', re.I)

SYSTEM = ('你是防务装备情报分析员，任务是从给定情报条目中抽取武器装备型号。'
          '只使用材料中明确出现的信息，不补充材料以外的型号、参数或国家。'
          '只抽可复用的型号或舰级：单艘舰艇专名、商船、公司、机构、人名、地名不作为型号；'
          '舰船按舰级或批次记录（如 Arleigh Burke Flight III），教练机、运输机按型号记录。'
          '材料只提到型号名、没有实质信息时仍可收录，summary 写明材料给出的用途。'
          '严格输出 JSON 数组，不要任何解释文字。')

SCHEMA = ('[{"name":"型号名（材料中的写法，含编号）","alias":"常见英文/别名，没有则空串",'
          '"category":"类别（只能是：' + '、'.join(CATEGORIES) + '）",'
          '"country":"研制或使用国，材料未写则空串","summary":"60-140 字中文定位，只用材料信息",'
          '"service_year":null或整数年份,"params":[{"name":"参数名","value":"数值或原文片段",'
          '"unit":"单位，没有则空串","confidence":0.0-1.0}],'
          '"source_document_id":"材料中该条目的 document id"}]')


def init():
    """型号库由既有导入流程建表；这里兜底，保证空库也能写入。"""
    with core.connect() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS weapon_models(
                id TEXT PRIMARY KEY, name TEXT NOT NULL, alias TEXT, category TEXT, country TEXT,
                docs_count INTEGER DEFAULT 0, parts_count INTEGER DEFAULT 0, meta TEXT NOT NULL,
                created_at TEXT NOT NULL, params TEXT, category_level TEXT, source_level TEXT,
                source_url TEXT, service_year INTEGER, origin TEXT, summary TEXT, model_key TEXT);
            CREATE TABLE IF NOT EXISTS weapon_params(
                id TEXT PRIMARY KEY, model_id TEXT NOT NULL, name TEXT NOT NULL, value TEXT,
                unit TEXT, source_doc TEXT, confidence REAL, meta TEXT);
        """)


def _now():
    return core.now()


def recent_documents(project_id, hours, limit):
    rows = core.rows(
        "SELECT d.id, d.title, d.url, v.metadata, v.content FROM documents d "
        "JOIN document_versions v ON v.id=d.current_version_id "
        "WHERE d.project_id=? AND d.kind IN ('intel','rss') "
        "AND d.created_at >= datetime('now', ?) "
        "ORDER BY d.created_at DESC LIMIT ?",
        (project_id, '-%d hours' % max(1, int(hours)), max(1, int(limit))),
    )
    items = []
    for row in rows:
        meta = core.decode(dict(row), ('metadata',))['metadata'] or {}
        text = (row['content'] or '')[:900]
        items.append({'id': row['id'], 'title': row['title'], 'url': row['url'],
                      'source': meta.get('source') or '', 'published': meta.get('published_at') or '',
                      'summary': meta.get('summary') or '', 'text': text})
    return items


def _ask(batch, max_tokens=3000):
    materials = []
    for index, item in enumerate(batch, 1):
        materials.append('%d. id=%s | %s | 来源 %s\n摘要：%s\n正文：%s'
                         % (index, item['id'], item['title'], item['source'] or '—',
                            item['summary'] or '—', item['text'] or '—'))
    messages = [
        {'role': 'system', 'content': SYSTEM},
        {'role': 'user', 'content': '材料：\n' + '\n\n'.join(materials)
         + '\n\n按此 JSON 结构输出条目数组：' + SCHEMA
         + '\n同一型号只输出一次；材料里没有明确型号的条目跳过。'},
    ]
    text, _meta = model_gateway.chat(messages, max_tokens=max_tokens)
    text = str(text)
    start, end = text.find('['), text.rfind(']')
    if start < 0 or end <= start:
        raise ValueError('模型未返回 JSON 数组')
    data = json.loads(text[start:end + 1])
    if not isinstance(data, list):
        raise ValueError('模型返回不是数组')
    return data


def _clean(value, limit=200):
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    return text[:limit]


def _normalise(entry, allowed_ids):
    name = _clean(entry.get('name'), 80)
    if len(name) < 2:
        return None
    category = _clean(entry.get('category'), 20)
    if category not in CATEGORIES:
        category = '其他'
    params = []
    for param in entry.get('params') or []:
        if not isinstance(param, dict):
            continue
        label = _clean(param.get('name'), 60)
        value = _clean(param.get('value'), 120)
        if not label or not value:
            continue
        try:
            confidence = float(param.get('confidence'))
        except (TypeError, ValueError):
            confidence = 0.4
        confidence = max(0.0, min(1.0, confidence))
        params.append({'name': label, 'value': value, 'unit': _clean(param.get('unit'), 20),
                       'confidence': confidence})
    try:
        year = int(entry.get('service_year'))
        year = year if 1900 <= year <= 2100 else None
    except (TypeError, ValueError):
        year = None
    source_id = _clean(entry.get('source_document_id'), 60)
    source_url = ''
    if source_id in allowed_ids:
        source_url = allowed_ids[source_id][1] or ''
    return {'name': name, 'alias': _clean(entry.get('alias'), 80), 'category': category,
            'country': _clean(entry.get('country'), 40), 'summary': _clean(entry.get('summary'), 300),
            'service_year': year, 'params': params[:10], 'source_document_id': source_id,
            'source_url': source_url}


def _key(value):
    return re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', _clean(value, 80).casefold())


def existing_index():
    """型号去重索引：归一化（去空格与连字符）后的 name/alias 集合。"""
    names = set()
    for row in core.rows('SELECT name, alias FROM weapon_models'):
        for value in (row['name'], row['alias']):
            key = _key(value)
            if len(key) >= 2:
                names.add(key)
    return names


def _single_hull(entry):
    """单艘舰艇专名不是型号：按舰级/批次才收。"""
    if entry['category'] not in {'舰船', '潜艇'}:
        return False
    name = entry['name']
    text = entry.get('summary') or ''
    if re.search(r'(级|class|Flight|批次)', name, re.I):
        return False
    if HULL_PREFIX.match(name) or '号' in name:
        return True
    return any(word in text for word in ('该舰', '首艘', '舷号', '本舰', '该船'))


def _noise(entry):
    text = entry['name'] + ' ' + (entry.get('summary') or '')[:80]
    return bool(NOISE.search(text))


def _duplicate(name, alias, known):
    for value in (name, alias):
        key = _key(value)
        if len(key) < 2:
            continue
        if key in known:
            return True
        for existing in known:
            if len(existing) >= 4 and (existing in key or key in existing):
                return True
    return False


def _remember(project_id, document_ids):
    key = 'auto_weapon_documents'
    state = core.settings(True).get(key) or {}
    seen = [str(x) for x in (state.get(project_id) or [])]
    merged = list(dict.fromkeys(seen + [str(x) for x in document_ids]))[-800:]
    core.save_settings({key: {**state, project_id: merged}})


def extract(project_id='prj_default', hours=24, limit=12, max_batches=2, max_tokens=3000):
    """抽取并入库。返回统计，不抛异常（调用方负责记录）。"""
    init()
    documents = recent_documents(project_id, hours, limit=max(4, limit * max_batches))
    seen = set(core.settings(True).get('auto_weapon_documents', {}).get(project_id) or [])
    documents = [doc for doc in documents if doc['id'] not in seen]
    stats = {'documents': len(documents), 'batches': 0, 'created': 0, 'skipped': 0,
             'params': 0, 'names': [], 'error': ''}
    if not documents:
        return stats
    known = existing_index()
    index = {doc['id']: (doc['title'], doc['url']) for doc in documents}
    processed = []
    for start in range(0, len(documents), max(1, limit)):
        if stats['batches'] >= max_batches:
            break
        batch = documents[start:start + limit]
        try:
            entries = _ask(batch, max_tokens=max_tokens)
        except Exception as exc:
            stats['error'] = str(exc)[:300]
            break
        stats['batches'] += 1
        processed += [doc['id'] for doc in batch]
        for raw in entries:
            if not isinstance(raw, dict):
                continue
            entry = _normalise(raw, index)
            if not entry:
                continue
            if _single_hull(entry) or _noise(entry):
                stats['skipped'] += 1
                continue
            if _duplicate(entry['name'], entry['alias'], known):
                stats['skipped'] += 1
                continue
            model_id = core.uid('wm')
            meta = {'generated_by': 'auto_weapon_extraction', 'source_document_id': entry['source_document_id'],
                    'source_title': index.get(entry['source_document_id'], ('', ''))[0],
                    'extracted_at': _now()}
            try:
                with core.connect() as connection:
                    connection.execute('BEGIN IMMEDIATE')
                    connection.execute(
                        'INSERT INTO weapon_models (id,name,alias,category,country,docs_count,parts_count,meta,'
                        'created_at,params,category_level,source_level,source_url,service_year,origin,summary,model_key) '
                        "VALUES (?,?,?,?,?,0,0,?,?,NULL,'other','low',?,?,?,?,NULL)",
                        (model_id, entry['name'], entry['alias'], entry['category'], entry['country'],
                         core.dump(meta), _now(), entry['source_url'] or None, entry['service_year'],
                         entry['country'], entry['summary']))
                    for param in entry['params']:
                        connection.execute(
                            'INSERT INTO weapon_params (id,model_id,name,value,unit,source_doc,confidence,meta) '
                            'VALUES (?,?,?,?,?,?,?,?)',
                            (core.uid('wp'), model_id, param['name'], param['value'], param['unit'],
                             entry['source_document_id'] or None, param['confidence'],
                             core.dump({'generated_by': 'auto_weapon_extraction'})))
                        stats['params'] += 1
            except Exception as exc:
                stats['error'] = str(exc)[:300]
                continue
            for value in (entry['name'], entry['alias']):
                key = _key(value)
                if len(key) >= 2:
                    known.add(key)
            stats['created'] += 1
            stats['names'].append(entry['name'])
    if processed:
        _remember(project_id, processed)
    return stats
