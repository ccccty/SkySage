"""按当天情报自动写研报（intelligence 稿件），可直接在研报中心上架。

材料只取本项目近期入库的情报：先按型号/国家/主题聚类选题，再把选定材料交给模型成稿。
正文不写来源链接与核对标记；出处以 metadata.source_document_ids 留存，供研报详情追溯。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from . import core, intel_geo, model_gateway

SYSTEM = ('你是防务情报研报作者。只依据给定材料写中文研判，不引入材料之外的事实与数字；'
          '正文不出现媒体名称、记者名与网址，需要交代出处时统一写“公开报道”；'
          '不写“待核实”“据XX网”这类标注；语言为书面陈述，不用口号式短句。')

GENERIC_TOPICS = {'其他', '综合情报', '装备与武器系统', '作战概念', '军事领域', '地区局势', '实时态势'}

STRUCTURE = ('结构：开篇 2-3 句给出判断；随后四节，标题分别为「事实」「分析」「影响」「观察点」。'
             '事实一节只复述材料中的事件、装备、数量与时间；分析一节给机理与约束；'
             '影响一节写对作战运用、采办或地区态势的影响；观察点列 3-5 条后续需要跟踪的指标。'
             '全文 900-1400 字，段落连贯，不用项目符号堆砌。')


def _now():
    return core.now()


def _today():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d')


def recent_documents(project_id, hours=24, limit=80):
    rows = core.rows(
        "SELECT d.id, d.title, d.url, v.metadata, v.content FROM documents d "
        "JOIN document_versions v ON v.id=d.current_version_id "
        "WHERE d.project_id=? AND d.kind IN ('intel','rss') AND d.created_at >= datetime('now', ?) "
        "ORDER BY d.created_at DESC LIMIT ?",
        (project_id, '-%d hours' % max(1, int(hours)), max(1, int(limit))),
    )
    items = []
    for row in rows:
        meta = core.decode(dict(row), ('metadata',))['metadata'] or {}
        items.append({'id': row['id'], 'title': row['title'], 'url': row['url'],
                      'source': meta.get('source') or '', 'topic': meta.get('topic') or '',
                      'published': meta.get('published_at') or '',
                      'summary': meta.get('summary') or '',
                      'text': (row['content'] or '')[:1200]})
    return items


def weapon_terms():
    terms = {}
    for row in core.rows('SELECT name, alias FROM weapon_models '
                         'WHERE COALESCE(name,"")<>"" ORDER BY docs_count DESC LIMIT 900'):
        for value in (row['name'], row['alias']):
            name = re.sub(r'\s+', ' ', str(value or '')).strip()
            if len(name) < 3:
                continue
            terms.setdefault(name.casefold(), name)
    return terms


def candidates(documents, terms):
    """按标题里的型号名 > 国家 > 上游主题聚成候选主题。"""
    buckets = {}
    for doc in documents:
        title = doc['title'] or ''
        folded = title.casefold()
        hits = [original for key, original in terms.items() if key in folded]
        countries = intel_geo.countries(title)
        if hits:
            topic, key = hits[0], 'weapon:' + hits[0].casefold()
        elif countries:
            topic, key = countries[0], 'country:' + countries[0]
        elif doc['topic'] and doc['topic'] not in GENERIC_TOPICS:
            topic, key = doc['topic'], 'meta:' + doc['topic']
        else:
            continue
        bucket = buckets.setdefault(key, {'topic': topic, 'documents': []})
        bucket['documents'].append(doc)
    ranked = sorted(buckets.values(), key=lambda item: (-len(item['documents']),
                                                       -len(item['documents'][0]['title'])))
    return ranked


def _history():
    state = core.settings(True).get('auto_reports') or {}
    return state if isinstance(state, dict) else {}


def _remember(project_id, record):
    state = _history()
    rows = [row for row in (state.get(project_id) or []) if isinstance(row, dict)]
    rows.append(record)
    core.save_settings({'auto_reports': {**state, project_id: rows[-240:]}})


def _ask(topic, documents):
    materials = []
    for index, doc in enumerate(documents[:12], 1):
        materials.append('%d. %s（%s）\n要点：%s\n材料：%s'
                         % (index, doc['title'], doc['published'][:10] or '—',
                            doc['summary'] or '—', doc['text'] or '—'))
    messages = [
        {'role': 'system', 'content': SYSTEM},
        {'role': 'user', 'content': '主题：' + topic + '\n材料：\n' + '\n\n'.join(materials)
         + '\n\n' + STRUCTURE + '\n只输出研报正文 Markdown，不要标题重复，不要附注。'},
    ]
    text, meta = model_gateway.chat(messages, max_tokens=6000)
    return str(text).strip(), str((meta or {}).get('model') or '')


def _summary(body):
    text = re.sub(r'[#>*\x60\-]+', ' ', body)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:240]


def _store(project_id, topic, body, documents, model, publish=True):
    ident = core.uid('ms')
    title = '%s：%s 情报研判' % (topic, _today())
    meta = {'status': 'draft', 'evidence_ids': [],
            'generated_by': 'auto_report', 'generated_at': _now(), 'model': model,
            'topic': topic, 'auto': True,
            'source_document_ids': [doc['id'] for doc in documents[:12]],
            'source_names': list(dict.fromkeys([doc['source'] for doc in documents if doc['source']]))[:12]}
    with core.connect() as connection:
        connection.execute('BEGIN IMMEDIATE')
        connection.execute('INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)',
                           (ident, project_id, 'intelligence', title, body, 1, core.dump(meta),
                            _now(), _now()))
        connection.execute('INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)',
                           (core.uid('mv'), ident, 1, body, core.dump(meta), _now()))
        if publish:
            connection.execute(
                'INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)',
                (ident, 1, topic, _summary(body), _now()))
    return ident, title


def generate(project_id='prj_default', hours=24, max_reports=1, publish=True, min_documents=3):
    """选题并成稿。返回统计，不抛异常。"""
    stats = {'documents': 0, 'topics': 0, 'created': 0, 'reports': [], 'error': ''}
    documents = recent_documents(project_id, hours=hours)
    stats['documents'] = len(documents)
    if not documents:
        return stats
    history = {row.get('topic') for row in (_history().get(project_id) or [])
               if isinstance(row, dict) and row.get('date') == _today()}
    buckets = candidates(documents, weapon_terms())
    stats['topics'] = len(buckets)
    used = 0
    for bucket in buckets:
        if used >= max(1, int(max_reports)):
            break
        topic = bucket['topic']
        if topic in history:
            continue
        material = bucket['documents']
        if len(material) < min_documents:
            continue
        try:
            body, model = _ask(topic, material)
        except Exception as exc:
            stats['error'] = str(exc)[:300]
            continue
        if len(body) < 400:
            stats['error'] = '模型返回正文过短，已丢弃'
            continue
        ident, title = _store(project_id, topic, body, material, model, publish=publish)
        _remember(project_id, {'topic': topic, 'date': _today(), 'manuscript_id': ident,
                               'title': title, 'documents': len(material), 'created_at': _now()})
        stats['created'] += 1
        stats['reports'].append({'manuscript_id': ident, 'title': title, 'documents': len(material)})
        used += 1
    return stats
