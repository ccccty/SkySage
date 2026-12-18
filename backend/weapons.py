"""武器型号知识库：型号、技术环节、参数、文献、动态。数据来自七部快速飞行器数据库。"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from . import core

router = APIRouter(prefix='/api/v1/weapons', tags=['武器型号'])

# 外部三维模型（Sketchfab 署名清单随库保存），只在平台进程内按型号 id 读取。
MODEL_DIR = Path(core.ROOT) / 'data' / 'weapon-models' / 'opt'


def _model_info(meta):
    info = (meta or {}).get('model3d') or {}
    return info if isinstance(info, dict) and info.get('file') else {}


@router.get('/{model_id}/model')
def model_file(model_id: str):
    row = core.one('SELECT meta FROM weapon_models WHERE id=?', (model_id,))
    if not row:
        raise HTTPException(404, '型号不存在')
    meta = core.decode(row, ('meta',))['meta'] or {}
    info = _model_info(meta)
    name = str(info.get('file') or '')
    path = (MODEL_DIR / name).resolve()
    if not name or not path.is_file() or not path.is_relative_to(MODEL_DIR.resolve()):
        raise HTTPException(404, '该型号暂无三维模型')
    return FileResponse(path, media_type='model/gltf-binary', filename=name)


def _count(sql, args=()):
    row = core.one(sql, args)
    return int(row['n']) if row else 0


@router.get('/stats')
def stats():
    return {
        'models': _count('SELECT COUNT(*) n FROM weapon_models'),
        'docs': _count('SELECT COUNT(*) n FROM weapon_docs'),
        'pages': _count("SELECT COUNT(*) n FROM weapon_pages"),
        'news': _count('SELECT COUNT(*) n FROM weapon_news'),
        'params': _count('SELECT COUNT(*) n FROM weapon_params'),
        'taxonomy': _count('SELECT COUNT(*) n FROM weapon_taxonomy'),
    }


@router.get('/taxonomy')
def taxonomy():
    rows = core.rows('SELECT code, name, level, parent, path, docs_count FROM weapon_taxonomy ORDER BY code')
    tree = []
    by_code = {r['code']: {**r, 'children': []} for r in rows}
    for r in rows:
        node = by_code[r['code']]
        parent = r['parent']
        if parent and parent in by_code:
            by_code[parent]['children'].append(node)
        else:
            tree.append(node)
    return tree


@router.get('')
def listing(q: str = '', category: str = '', country: str = '', level: str = '', has_model: str = '',
            limit: int = Query(60, ge=1, le=200), offset: int = Query(0, ge=0)):
    where, args = [], []
    if q:
        where.append('(name LIKE ? OR alias LIKE ?)')
        args += ['%' + q + '%', '%' + q + '%']
    if category:
        where.append('category = ?')
        args.append(category)
    if country:
        where.append('country = ?')
        args.append(country)
    if level:
        where.append('category_level = ?')
        args.append(level)
    if has_model:
        where.append("COALESCE(model_key,'') <> ''")
    clause = (' WHERE ' + ' AND '.join(where)) if where else ''
    total = _count('SELECT COUNT(*) n FROM weapon_models' + clause, tuple(args))
    if has_model:
        # 型号建模目录：按 国别 → 类别 → 名称 编目，便于成建制浏览三维模型
        order = ' ORDER BY country, category, name'
    else:
        order = (' ORDER BY CASE COALESCE(source_level,"") WHEN "high" THEN 0 WHEN "medium" THEN 1 '
                 'WHEN "low" THEN 2 ELSE 3 END, docs_count DESC, name')
    rows = core.rows('SELECT id, name, alias, category, country, docs_count, parts_count, meta, model_key, category_level, source_level, source_url, service_year, origin, summary FROM weapon_models'
                     + clause + order + ' LIMIT ? OFFSET ?', tuple(args) + (limit, offset))
    items = []
    for r in rows:
        meta = core.decode(r, ('meta',))['meta'] or {}
        top = sorted(meta.get('l3') or [], key=lambda x: -x[1])[:4]
        named = []
        for code, n in top:
            node = core.one('SELECT name FROM weapon_taxonomy WHERE code=?', (code,)) or {}
            named.append({'code': code, 'name': node.get('name') or code, 'docs': n})
        items.append({**{k: r[k] for k in ('id', 'name', 'alias', 'category', 'country', 'docs_count', 'parts_count', 'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary', 'model_key')},
                      'top_parts': named})
    facets = {
        'category': [{'name': r['category'], 'count': r['n']} for r in core.rows(
            "SELECT category, COUNT(*) n FROM weapon_models WHERE category IS NOT NULL AND category<>'' GROUP BY 1 ORDER BY n DESC")],
        'country': [{'name': r['country'], 'count': r['n']} for r in core.rows(
            "SELECT country, COUNT(*) n FROM weapon_models WHERE country IS NOT NULL AND country<>'' GROUP BY 1 ORDER BY n DESC LIMIT 14")],
        'level': [{'name': r['category_level'] or 'other', 'count': r['n']} for r in core.rows(
            'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],
        'modeled': _count("SELECT COUNT(*) n FROM weapon_models WHERE COALESCE(model_key,'') <> ''"),
    }
    return {'items': items, 'total': total, 'limit': limit, 'offset': offset, 'facets': facets}


VIEWER_KEYS = (
    ('THAAD', 'thaad'), ('Tomahawk', 'tomahawk'), ('S-400', 's400_48n6'), ('S-300', 's400_48n6'),
    ('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首导弹', 'iskander'), ('伊斯坎德尔', 'iskander'),
    ('Arleigh Burke', 'ab_flight3'), ('伯克', 'ab_flight3'),
    ('F-35', 'f35a'), ('F35', 'f35a'),
    ('M1A2', 'm1a2'), ('Abrams', 'm1a2'), ('艾布拉姆斯', 'm1a2'),
    ('T-90', 't90m'), ('T90', 't90m'),
    ('B-21', 'b21'), ('B21', 'b21'), ('突袭者', 'b21'),
    ('Ford', 'ford_cvn'), ('福特级', 'ford_cvn'), ('Gerald R. Ford', 'ford_cvn'),
)

def _viewer_key(name: str) -> str:
    for token, key in VIEWER_KEYS:
        if token in (name or ''):
            return key
    return ''

@router.get('/model3d')
def model3d_credits():
    """全部三维模型的署名清单：作者、许可、来源与文件，供界面与合规核对。"""
    rows = core.rows("SELECT id, name, alias, country, category, meta, model_key FROM weapon_models "
                     "WHERE COALESCE(model_key,'')<>'' ORDER BY name")
    items = []
    for row in rows:
        meta = core.decode(row, ('meta',))['meta'] or {}
        info = _model_info(meta)
        if not info:
            continue
        params = core.rows(
            "SELECT name, value, unit, source_doc, confidence FROM weapon_params WHERE model_id=? "
            "ORDER BY CASE WHEN name IN ('类型','研制国','制造商','设计单位','使用方','单价','生产时间',"
            "'服役时间','产量','状态','主要用户','其他用户') THEN 1 ELSE 0 END, rowid LIMIT 8",
            (row['id'],))
        items.append({'id': row['id'], 'name': row['name'], 'alias': row['alias'],
                      'country': row['country'], 'category': row['category'],
                      'file': info.get('file'), 'author': info.get('author'),
                      'license': info.get('license'), 'source_url': info.get('source_url'),
                      'title': info.get('title'), 'faces': info.get('faces'),
                      'params': [{'name': item['name'], 'value': item['value'],
                                  'unit': item['unit'], 'source': item['source_doc'],
                                  'confidence': item['confidence']} for item in params],
                      'model_url': '/api/v1/weapons/%s/model' % row['id']})
    return {'items': items, 'total': len(items)}


@router.get('/{model_id}')
def detail(model_id: str):
    row = core.one('SELECT * FROM weapon_models WHERE id=?', (model_id,))
    if not row:
        return {'error': 'not_found'}
    meta = core.decode(row, ('meta',))['meta'] or {}
    parts = core.rows('SELECT code, name, level1, level2, docs_count FROM weapon_parts '
                      'WHERE model_id=? ORDER BY docs_count DESC', (model_id,))
    for p in parts:
        chain = core.one('SELECT path FROM weapon_taxonomy WHERE code=?', (p['code'],))
        p['path'] = (chain or {}).get('path') or ''
    params = core.rows('SELECT name, value, unit, source_doc, confidence, meta FROM weapon_params '
                       'WHERE model_id=? ORDER BY rowid', (model_id,))
    if not params:
        try:
            params = core.rows(
                "SELECT name, value, unit, source_type AS source_doc, confidence FROM weapon_part_params "
                "WHERE model_id=? AND part_key='__model__' ORDER BY rowid", (model_id,))
            for item in params:
                item['source_kind'] = 'param_table'
                item['source_title'] = '型号参数库（公开资料）'
        except Exception:
            params = []
    for p in params:
        src = p.get('source_doc') or ''
        if src.startswith('http'):
            p['source_kind'] = 'page'
            title = core.one('SELECT title FROM weapon_pages WHERE url=?', (src,))
        else:
            p['source_kind'] = 'doc'
            title = core.one('SELECT title FROM weapon_docs WHERE id=?', (src,))
        p['source_title'] = (title or {}).get('title') or ''
    keywords = [k for k in {row['alias'] or '', row['name'].split(' ')[-1] if row['name'] else ''} if len(k) >= 2]
    intel = []
    for key in keywords:
        intel += core.rows(
            "SELECT d.id, d.title, COALESCE(json_extract(v.metadata,'$.original_url'), d.url) url, "
            "json_extract(v.metadata,'$.source') source, json_extract(v.metadata,'$.published_at') published_at, "
            "substr(COALESCE(json_extract(v.metadata,'$.summary'), v.content), 1, 160) summary "
            "FROM documents d JOIN document_versions v ON v.id=d.current_version_id "
            "WHERE d.kind='intel' AND d.title LIKE ? ORDER BY d.created_at DESC LIMIT 6", ('%' + key + '%',))
    seen, news = set(), []
    for item in intel:
        if item['id'] in seen:
            continue
        seen.add(item['id'])
        news.append(item)
    news = news[:8]
    docs = core.rows('SELECT d.id, d.title, d.year, d.outlet, d.doi, d.lang, d.abstract '
                     'FROM weapon_docs d JOIN weapon_doc_models m ON m.doc_id=d.id '
                     'WHERE m.model_id=? ORDER BY d.year DESC LIMIT 12', (model_id,))
    part_params = []
    try:
        rows_pp = core.rows(
            "SELECT part_key, name, value, unit, source_type, confidence FROM weapon_part_params "
            "WHERE model_id=? AND part_key<>'__model__' ORDER BY rowid", (model_id,))
        grouped = {}
        for item in rows_pp:
            grouped.setdefault(item['part_key'], []).append(
                {'name': item['name'], 'value': item['value'], 'unit': item['unit'],
                 'source_type': item['source_type'], 'confidence': item['confidence']})
        labels = {'seeker': '导引头', 'nose_cone': '头锥', 'body': '弹体主段', 'control_section': '舵机舱',
                  'fin_set': '尾翼组', 'motor': '发动机', 'nozzle': '喷管', 'warhead': '战斗部',
                  'wing_set': '折叠翼', 'intake': '进气口', 'guidance_section': '制导舱',
                  'booster': '助推器', 'interstage': '级间段', 'control_section_': '姿控舱'}
        part_params = [{'key': k, 'name': labels.get(k, k), 'params': v} for k, v in grouped.items()]
    except Exception:
        part_params = []

    model3d = _model_info(meta)
    return {
        'part_params': part_params,
        'model_url': ('/api/v1/weapons/%s/model' % row['id']) if model3d else '',
        'model3d': {key: model3d.get(key) for key in
                    ('file', 'author', 'license', 'source_url', 'title', 'faces', 'country', 'type')} if model3d else None,
        'id': row['id'], 'name': row['name'], 'alias': row['alias'], 'category': row['category'],
        'country': row['country'], 'docs_count': row['docs_count'], 'parts_count': row['parts_count'],
        'eqs': meta.get('eqs') or [], 'parts': parts, 'params': params, 'news': news, 'docs': docs,
        'model_key': row.get('model_key') or _viewer_key(row['name']), 'category_level': row.get('category_level'), 'source_level': row.get('source_level'), 'source_url': row.get('source_url'), 'summary': row.get('summary'), 'origin': row.get('origin'), 'service_year': row.get('service_year'),
    }


@router.get('/{model_id}/docs')
def model_docs(model_id: str, part: str = '', q: str = '',
               page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100)):
    where, args = [], []
    if q:
        where.append('(d.title LIKE ? OR d.abstract LIKE ?)')
        args += ['%' + q + '%', '%' + q + '%']
    if part:
        where.append('d.category LIKE ?')
        args.append(part + '%')
    base = ('FROM weapon_docs d JOIN weapon_doc_models m ON m.doc_id=d.id WHERE m.model_id=?')
    args = [model_id] + args
    if where:
        base += ' AND ' + ' AND '.join(where)
    total = _count('SELECT COUNT(*) n ' + base, tuple(args))
    rows = core.rows('SELECT d.id, d.title, d.year, d.outlet, d.doi, d.lang, d.abstract, d.category '
                     + base + ' ORDER BY d.year DESC LIMIT ? OFFSET ?',
                     tuple(args) + (size, (page - 1) * size))
    return {'items': rows, 'total': total, 'page': page, 'size': size}
