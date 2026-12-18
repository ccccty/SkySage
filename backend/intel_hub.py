"""防务情报流桥接：把本机 8700 爬虫 API 接进天穹。

只新建文件：lead 在 backend/main.py 里一行 intel_hub.install(app) 即可挂载；
本模块不依赖 core.init（intel_imports / intel_syncs 由 init() 懒建），不修改任何共享文件。
安全边界：只连本机 http://127.0.0.1 或 http://localhost（TQ_INTEL_HUB 可覆盖），不代理任意 URL。
"""
from __future__ import annotations
import csv
import hashlib
import io
import json
import os
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from . import core, crawler_service, intel_filter, intel_geo, intel_taxonomy, model_gateway, intelligence_content

router = APIRouter(prefix='/api/v1', tags=['情报流'])

DEFAULT_BASE = 'http://127.0.0.1:8700'
ALLOWED_HOSTS = {'127.0.0.1', 'localhost', '::1'}
READ_TIMEOUT = 15.0
LONG_TIMEOUT = 120.0
COLLECT_TIMEOUT = 1800.0
CATALOG = 'engines/sourcing/config/intel_feeds.json'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS intel_imports(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL,
  url TEXT, payload TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(project_id, kind, url));
CREATE TABLE IF NOT EXISTS intel_syncs(
  id TEXT PRIMARY KEY, status TEXT NOT NULL, report TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_intel_syncs_status ON intel_syncs(status, created_at);
'''

# ---------------------------------------------------------------- 基础设施

def init():
    """懒建表；每个端点先调用，避免依赖 core.init 的初始化顺序。"""
    with core.connect() as c:
        c.executescript(SCHEMA)

def base_url():
    """8700 基址：默认 127.0.0.1:8700，环境变量 TQ_INTEL_HUB 覆盖，只允许本机 http。"""
    raw = (os.environ.get('TQ_INTEL_HUB') or DEFAULT_BASE).strip().rstrip('/')
    parsed = urlparse(raw)
    if (parsed.scheme != 'http' or parsed.hostname not in ALLOWED_HOSTS or parsed.username
            or parsed.password or parsed.query or parsed.fragment or parsed.path):
        raise ValueError('情报流地址仅允许本机服务（http://127.0.0.1 或 http://localhost）')
    return raw

def _timeout(long=False):
    seconds = COLLECT_TIMEOUT if long == 'collect' else (LONG_TIMEOUT if long else READ_TIMEOUT)
    return httpx.Timeout(seconds, connect=min(seconds, 5.0))

def _clean(params):
    return {k: v for k, v in (params or {}).items() if v is not None and v != ''}

def _error(exc):
    try:
        return core.redact(exc)[:300]
    except Exception:
        return str(exc)[:300]

def _request(method, path, params=None, long=False, retry=True):
    """返回 (ok, json, error)；任何上游/解析异常都收敛为离线，不向调用方抛栈。

    刚拉起的 8700 首个 /intel/stats 常常要导入依赖与预热信源，5 秒超时会误判离线，
    因此 GET 在超时时重试一次；超时上限由 READ_TIMEOUT/LONG_TIMEOUT 控制。
    """
    url = base_url() + path
    attempts = 2 if retry and method == 'GET' else 1
    last = ''
    for attempt in range(attempts):
        try:
            with httpx.Client(timeout=_timeout(long), follow_redirects=False, trust_env=False,
                              headers={'User-Agent': 'TianqiongIntel/0.4'}) as client:
                response = client.request(method, url, params=_clean(params))
                response.raise_for_status()
                return True, response.json(), ''
        except httpx.TimeoutException as exc:
            last = _error(exc)
            if attempt + 1 < attempts:
                time.sleep(1.0)
                continue
            return False, None, last
        except (httpx.HTTPError, ValueError, OSError) as exc:
            return False, None, _error(exc)
    return False, None, last

def _text(value):
    return value.strip() if isinstance(value, str) else ''

def _number(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0

def _items(data):
    """兼容 8700 的平铺与分组结构：items/events/results/data/groups。"""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if not isinstance(data, dict):
        return []
    for key in ('items', 'events', 'results', 'data'):
        value = data.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
        if isinstance(value, dict):
            nested = _items(value)
            if nested:
                return nested
    groups = data.get('groups')
    if isinstance(groups, list):
        out = []
        for group in groups:
            out.extend(_items(group))
        return out
    return []

def _list(data, key='feeds'):
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict) and isinstance(data.get(key), list):
        return [x for x in data[key] if isinstance(x, dict)]
    return []

def catalog():
    """天穹已有的 650 条 RSS 目录；文件缺失时返回空列表而不是报错。"""
    try:
        data = json.loads((core.ROOT / CATALOG).read_text('utf-8-sig'))
    except (OSError, ValueError):
        return []
    entries = data.get('feeds', []) if isinstance(data, dict) else data
    return [x for x in entries if isinstance(x, dict)] if isinstance(entries, list) else []

def _count(sql, args=()):
    try:
        row = core.one(sql, args)
        return int(row['n']) if row else 0
    except Exception:
        return 0

def _safe_rows(sql, args=()):
    try:
        return core.rows(sql, args)
    except Exception:
        return []

def _last_sync():
    row = None
    try:
        row = core.one('SELECT * FROM intel_syncs ORDER BY rowid DESC LIMIT 1')
    except Exception:
        return None
    if not row:
        return None
    report = {}
    try:
        report = json.loads(row['report']) if row.get('report') else {}
    except ValueError:
        report = {}
    return {'id': row['id'], 'status': row['status'], 'created_at': row['created_at'],
            'updated_at': row['updated_at'], 'finished_at': report.get('finished_at')}

def _feed(hours, limit, category=None, topic=None, section=None, keyword=None, long=False, *, include_leads=False):
    return _request('GET', '/api/v1/intel/feed',
                    {'hours': hours, 'limit': limit, 'grouped': 0, 'include_leads': int(include_leads), 'category': category,
                     'topic': topic, 'section': section, 'keyword': keyword}, long=long)

# ---------------------------------------------------------------- 导入

def _fallback_url(title, published):
    """无原文链接时用「标题+时间」哈希做稳定去重键，二次导入仍能命中同一条。"""
    digest = hashlib.sha1((title + '|' + published).encode('utf-8')).hexdigest()[:20]
    return 'intel://' + digest

def _fields(item):
    title = _text(item.get('title_zh')) or _text(item.get('title')) or '情报条目'
    desc = _text(item.get('desc_zh')) or _text(item.get('desc')) or _text(item.get('summary'))
    original = _text(item.get('url'))
    published = _text(item.get('time')) or _text(item.get('published_at')) or _text(item.get('published'))
    return title, desc, original, published, original or _fallback_url(title, published)

def _metadata(item, title, original, published):
    return {'title': title, 'original_url': original or None, 'source': _text(item.get('source')),
            'platform': _text(item.get('platform')), 'crawler_item_id': _text(item.get('item_id')),
            'section': _text(item.get('section')),
            'category': _text(item.get('category')), 'topic': _text(item.get('topic')),
            'cluster_id': _text(item.get('cluster_id')) or None, 'published_at': published or None,
            'imported_at': core.now()}

def _space_fields(title, body):
    """入库时补写太空域标签：与既有 category/topic 并存，失败不影响导入。"""
    try:
        from . import space_taxonomy
        result = space_taxonomy.tag('%s\n%s' % (title or '', (body or '')[:2000]))
    except Exception:
        return {}
    return {key: result[key] for key in ('space_domain', 'space_nodes', 'space_hits')
            if key in result}

def _exists(project_id, url):
    try:
        return bool(core.one('SELECT id FROM documents WHERE project_id=? AND url=?', (project_id, url)))
    except Exception:
        return False

def _remember(project_id, url, record, title):
    """审计表 intel_imports：同一 (project, kind, url) 只保留一条，失败不影响主流程。"""
    try:
        core.execute('INSERT OR IGNORE INTO intel_imports VALUES(?,?,?,?,?,?)',
                     (core.uid('intl'), project_id, 'intel', url,
                      core.dump({'document_id': record['document_id'], 'version_id': record['version_id'], 'title': title}),
                      core.now()))
    except Exception:
        pass

def _import_items(project_id, items, sync_id=None):
    """Adopt original prose and source metadata. Keep unverified links in the crawler archive."""
    normalized = [item for item in items if isinstance(item, dict)]
    raw = intelligence_content.crawler_records(normalized)
    prepared = []
    seen = set()
    skipped = len(items) - len(normalized)
    duplicates = leads = imported = extracted = filtered = 0
    document_ids = []
    for item in normalized:
        title, _, original, published, url = _fields(item)
        source_title = _text(item.get("title")) or title
        if url in seen or _exists(project_id, url):
            skipped += 1
            duplicates += 1
            continue
        seen.add(url)
        gate = intel_filter.verdict(source_title, _text(item.get("desc")) or _text(item.get("summary")) or "",
                                    _text(item.get("source")), _text(item.get("section")),
                                    _tag_list(item.get("models")))
        if not gate["keep"]:
            filtered += 1
            skipped += 1
            continue
        platform = _text(item.get("platform"))
        archived = raw.get((platform, item.get("item_id")), {})
        source = archived.get("body") or _text(item.get("desc")) or _text(item.get("summary"))
        profile = intelligence_content.prepare(
            source_title, source, platform=platform, origin_title=title,
            provider=_text(item.get("source")), localized=_text(item.get("desc_zh")),
        )
        prepared.append((item, title, source_title, profile, original, published, url))

    requests = sorted(prepared, key=lambda entry: len(entry[3]["body"]))
    articles = intelligence_content.fetch_batch(
        ((original, source_title) for item, _, source_title, profile, original, _, _ in requests
         if _text(item.get("platform")) in intelligence_content.NETWORK_PLATFORMS and len(profile["body"]) < 500),
        16,
    )
    for item, title, source_title, profile, original, published, url in prepared:
        body, resolved = articles.get(original, ("", ""))
        if body and len(body) > len(profile["body"]):
            profile = intelligence_content.prepare(
                source_title, body, origin_title=title, localized=_text(item.get("desc_zh")), scope="web_article",
            )
            extracted += 1
        if not profile["body"] or not profile["summary"]:
            leads += 1
            skipped += 1
            continue
        metadata = _metadata(item, source_title, original, published)
        metadata.update(intelligence_content.metadata_fields(profile))
        metadata.update(original_title=source_title, title_zh=_text(item.get("title_zh")),
                        desc_zh=profile["summary"] if profile["summary_language"] else "",
                        countries=_tag_list(item.get("countries")), models=_tag_list(item.get("models")))
        source_row = raw.get((_text(item.get("platform")), item.get("item_id")), {})
        if source_row.get("first_seen"):
            metadata["original_collected_at"] = source_row["first_seen"]
        if resolved:
            metadata["reading_source_url"] = resolved
        metadata.update(_space_fields(source_title, profile["body"]))
        if sync_id:
            metadata["sync_id"] = sync_id
        record = core.store_document(project_id, source_title, profile["body"], url=url, kind="intel",
                                     metadata=metadata, keep_current=True)
        if record["duplicate"]:
            skipped += 1
            duplicates += 1
            continue
        imported += 1
        document_ids.append(record["document_id"])
        _remember(project_id, url, record, source_title)
    return {"imported": imported, "skipped": skipped, "duplicates": duplicates, "leads": leads,
            "filtered": filtered, "extracted_articles": extracted,
            "document_ids": document_ids, "item_count": len(items)}

class ImportInput(BaseModel):
    project_id: str = Field(default='prj_default', min_length=1, max_length=100)
    hours: int = Field(default=24, ge=1, le=720)
    limit: int = Field(default=200, ge=1, le=1000)
    category: str | None = None
    topic: str | None = None
    section: str | None = None
    keyword: str | None = None

# ---------------------------------------------------------------- 端点

@router.get('/intel-hub/service')
def intel_service():
    """本机 8700 爬虫的启动状态；前端据此决定是否显示「启动爬虫服务」。"""
    return crawler_service.status()

@router.post('/intel-hub/service/start')
def intel_service_start():
    """拉起本机 8700 爬虫（固定引擎与端口，不接受请求参数）。"""
    return crawler_service.start()

@router.post('/intel-hub/service/stop')
def intel_service_stop():
    """停止由本服务拉起的爬虫进程。"""
    return crawler_service.stop()

@router.get('/intel-hub/filter')
def filter_preview(title: str = '', summary: str = '', source: str = '', section: str = ''):
    """相关性判定预览：返回 keep / score / 命中词，便于排查误杀与漏放。"""
    return intel_filter.verdict(title, summary, source, section)


@router.get('/intel-hub/status')
def intel_status():
    init()
    base = base_url()
    ok, stats, error = _request('GET', '/api/v1/intel/stats', {'hours': 24})
    body = {'online': bool(ok), 'base_url': base, 'stats': stats if isinstance(stats, dict) else {},
            'documents': _count("SELECT COUNT(*) n FROM documents WHERE kind='intel'"),
            'sources': len(catalog()), 'last_sync': _last_sync()}
    if not ok:
        body['error'] = error or '情报流服务不可用'
    return body

@router.get('/intel-hub/feed')
def intel_feed(hours: int = Query(24, ge=1, le=720), limit: int = Query(60, ge=1, le=500),
               category: str = '', topic: str = '', section: str = '', keyword: str = '',
               grouped: int = 1):
    init()
    ok, data, error = _request('GET', '/api/v1/intel/feed',
                               {'hours': hours, 'limit': limit, 'grouped': 1 if grouped else 0,
                                'category': category, 'topic': topic, 'section': section, 'keyword': keyword})
    if not ok:
        return {'online': False, 'items': [], 'error': error or '情报流服务不可用'}
    if isinstance(data, dict):
        return {**data, 'online': True}
    return {'online': True, 'items': data if isinstance(data, list) else []}

@router.get('/intel-hub/feeds')
def intel_feeds():
    init()
    ok, data, _ = _request('GET', '/api/v1/intel/feeds')
    return _list(data) if ok else []

@router.get('/intel-hub/sources')
def intel_sources(project_id: str = 'prj_default'):
    """合并视图：8700 feeds + 天穹 650 目录 + 项目 sources 表；items>0 视为可达。"""
    init()
    ok, data, _ = _request('GET', '/api/v1/intel/feeds')
    merged = {}
    for entry in catalog():
        ident = _text(entry.get('id')) or _text(entry.get('url'))
        if not ident:
            continue
        merged[ident] = {'id': ident, 'name': _text(entry.get('name')) or ident,
                         'url': _text(entry.get('url')) or None, 'section': _text(entry.get('section')),
                         'platform': _text(entry.get('platform')) or ('rss' if _source_kind(entry) == 'rss' else 'webpage'),
                         'items': 0, 'in_project': False, 'reachable': False,
                         'importable': bool(_text(entry.get('url')))}
    for entry in (_list(data) if ok else []):
        ident = _text(entry.get('id')) or _text(entry.get('name'))
        if not ident:
            continue
        target = merged.get(ident)
        if target is None:
            target = {'id': ident, 'name': _text(entry.get('name')) or ident,
                      'url': _text(entry.get('url')) or None, 'section': _text(entry.get('section')),
                      'platform': _text(entry.get('platform')) or 'hub',
                      'items': 0, 'in_project': False, 'reachable': False,
                      'importable': bool(_text(entry.get('url')) or _text(entry.get('url') or ''))}
            merged[ident] = target
        target['items'] = _number(entry.get('items'))
        target['reachable'] = target['items'] > 0
        target['section'] = target['section'] or _text(entry.get('section'))
        target['platform'] = target['platform'] or _text(entry.get('platform')) or 'hub'
    existing = _safe_rows('SELECT name,url FROM sources WHERE project_id=?', (project_id,))
    names = {r['name'] for r in existing}
    urls = {r['url'] for r in existing if r.get('url')}
    for item in merged.values():
        item['in_project'] = item['name'] in names or bool(item['url'] and item['url'] in urls)
        item['importable'] = bool(item.get('url'))
    return sorted(merged.values(), key=lambda x: (-x['items'], x['name']))

def _source_kind(entry):
    mode = (_text(entry.get('mode')) or _text(entry.get('kind'))).lower()
    url = _text(entry.get('url')).lower()
    if mode == 'rss' or any(token in url for token in ('rss', 'feed', 'atom')) or url.endswith('.xml'):
        return 'rss'
    return 'webpage'

class SourcesImportInput(BaseModel):
    project_id: str = Field(default='prj_default', min_length=1, max_length=100)
    all: bool = True
    ids: list[str] = Field(default_factory=list, max_length=3000)
    sections: list[str] = Field(default_factory=list, max_length=100)

@router.post('/intel-hub/sources/import')
def intel_sources_import(p: SourcesImportInput):
    init()
    core.require_project(p.project_id)
    wanted = {str(x).strip() for x in p.ids if str(x).strip()}
    sections = {str(x).strip() for x in p.sections if str(x).strip()}
    selected = []
    for entry in catalog():
        ident, name, url = _text(entry.get('id')), _text(entry.get('name')), _text(entry.get('url'))
        if not p.all:
            if wanted and not ({ident, name, url} & wanted):
                continue
            if sections and _text(entry.get('section')) not in sections:
                continue
            if not wanted and not sections:
                continue
        selected.append(entry)
    if not selected:
        raise ValueError('请选择要导入的信源')
    existing = _safe_rows('SELECT name,url FROM sources WHERE project_id=?', (p.project_id,))
    names = {r['name'] for r in existing}
    urls = {r['url'] for r in existing if r.get('url')}
    imported = skipped = 0
    for entry in selected:
        name, url = _text(entry.get('name')), _text(entry.get('url'))
        if not name or not url or urlparse(url).scheme not in {'http', 'https'}:
            skipped += 1
            continue
        if name in names or url in urls:
            skipped += 1
            continue
        core.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)',
                     (core.uid('src'), p.project_id, name, url, _source_kind(entry), core.now()))
        names.add(name)
        urls.add(url)
        imported += 1
    return {'imported': imported, 'skipped': skipped, 'total': len(selected)}

@router.post('/intel-hub/import')
def intel_import(p: ImportInput):
    init()
    core.require_project(p.project_id)
    ok, data, error = _feed(p.hours, p.limit, p.category, p.topic, p.section, p.keyword, long=True)
    if not ok:
        return {'imported': 0, 'skipped': 0, 'document_ids': [], 'item_count': 0,
                'online': False, 'error': error or '情报流服务不可用'}
    result = _import_items(p.project_id, _items(data))
    result['online'] = True
    return result

COLLECT_SOURCES = ('crawler', 'dsh', 'kb')
SOURCE_LABELS = {'crawler': '爬虫', 'dsh': 'DSH 检索', 'kb': '知识库'}
WATCH_TERMS_LIMIT = 20


class CollectInput(BaseModel):
    project_id: str = Field(default='prj_default', min_length=1, max_length=100)
    per: int = Field(default=15, ge=1, le=40)
    import_after: bool = True
    hours: int = Field(default=24, ge=1, le=720)
    limit: int = Field(default=200, ge=1, le=1000)
    # 采集来源多选：爬虫（8700 信源聚合）/ DSH 检索（DeepSeek 官方检索）/ 知识库（外部知识库接口）
    sources: list[str] = Field(default_factory=lambda: ['crawler'])
    # 定向检索词：DSH 与知识库通道必填语义；留空则按库内热点自动组词
    queries: list[str] = Field(default_factory=list)
    kb_top_k: int = Field(default=10, ge=1, le=50)


def _wanted_sources(values):
    picked = {value for value in (values or []) if value in COLLECT_SOURCES}
    return [name for name in COLLECT_SOURCES if name in picked] or ['crawler']


def _clean_queries(values, limit=6):
    seen, out = set(), []
    for raw in values or []:
        if not isinstance(raw, str):
            continue
        for part in re.split(r'[;\n]+', raw):
            text = part.strip()[:120]
            if text and text.casefold() not in seen:
                seen.add(text.casefold())
                out.append(text)
            if len(out) >= limit:
                return out
    return out


def watch_terms():
    """常驻关注词表：定时采集与手动采集共用的默认检索词。"""
    try:
        values = core.settings().get('intel_watch_terms') or []
    except Exception:
        return []
    return _clean_queries(values, WATCH_TERMS_LIMIT)


def _save_watch_terms(values):
    stored = _clean_queries(values, WATCH_TERMS_LIMIT)
    core.save_settings({'intel_watch_terms': stored})
    return stored


def _hot_queries(project_id, limit=5):
    """没给检索词时按近 7 天库内热点组词：国家×型号、国家×主题。"""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec='seconds')
    rows_ = _safe_rows(
        'SELECT v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id '
        'WHERE d.project_id=? AND d.kind IN (?,?) AND d.created_at>=? LIMIT 600',
        (project_id, 'intel', 'rss', cutoff))
    countries, models, topics = Counter(), Counter(), Counter()
    for row in rows_:
        meta = _meta(row.get('metadata'))
        countries.update(_tag_list(meta.get('countries')))
        models.update(_tag_list(meta.get('models')))
        topic = _text(meta.get('topic')) or _text(meta.get('category'))
        if topic:
            topics[topic] += 1
    queries = []
    top_countries = [name for name, _ in countries.most_common(2)]
    top_models = [name for name, _ in models.most_common(2)]
    top_topics = [name for name, _ in topics.most_common(2)]
    for country in top_countries:
        for model in top_models:
            queries.append(country + ' ' + model)
    for country in top_countries:
        for topic in top_topics:
            queries.append(country + ' ' + topic)
    queries.extend(top_topics)
    return _clean_queries(queries, limit) or ['防务 装备', '导弹 防空']


def _search_item(hit, query, platform, label):
    """把检索通道结果归一成情报流条目结构，交给 _import_items 统一去重入库。"""
    return {'title': _text(hit.get('title')) or '检索线索',
            'url': _text(hit.get('url')),
            'desc': _text(hit.get('snippet')),
            'summary': _text(hit.get('snippet')),
            'time': _text(hit.get('published_at')),
            'source': label, 'platform': platform, 'section': '检索线索',
            'cluster_id': '', 'countries': [], 'models': [],
            'search_query': query,
            'external_id': _text(hit.get('external_id')) or _text(hit.get('document_id'))}


def _collect_crawler(payload):
    """8700 信源聚合：先触发一轮采集，再从情报流回捞条目。"""
    ok, data, error = _request('POST', '/api/v1/intel/collect', {'per': payload['per']}, long='collect')
    if not ok:
        return [], {'status': 'failed', 'error': error or '情报流服务不可用'}
    feed_ok, feed_data, feed_error = _feed(payload['hours'], payload['limit'], include_leads=True)
    if not feed_ok:
        return [], {'status': 'failed', 'error': feed_error or '情报流服务不可用',
                    'collect': data if isinstance(data, dict) else {}}
    items = [item for item in _items(feed_data) if isinstance(item, dict)]
    reported = data.get('items') if isinstance(data, dict) else None
    return items, {'status': 'done', 'fetched': len(items),
                   'collect': data if isinstance(data, dict) else {}, 'reported': reported}


def _collect_search(queries, provider, platform, label, top_k):
    """DSH 检索 / 外部知识库：逐词检索，任何单次失败都记账不中断。"""
    from . import retrieval
    items, errors = [], []
    for query in queries:
        try:
            hits = retrieval.remote_search(query, top_k) if provider == 'dsh' else retrieval.kb_search(query, top_k)
        except Exception as exc:
            errors.append({'query': query, 'error': _error(exc)})
            continue
        for hit in hits or []:
            if isinstance(hit, dict):
                items.append(_search_item(hit, query, platform, label))
    return items, errors

def run_search_sources(project_id, keys, queries, *, kb_top_k=10, do_import=True, sync_id=None):
    """DSH 检索 / 知识库通道：取数 → 去重入库，返回 {key: entry}（entry['_import'] 为入库明细）。

    手动采集与定时循环共用：定时任务只传需要的通道与词表，不重复实现一遍取数逻辑。
    """
    results = {}
    for key in [name for name in keys if name in ('dsh', 'kb')]:
        label = SOURCE_LABELS[key]
        entry = {'label': label, 'status': 'running', 'fetched': 0, 'queries': queries,
                 'imported': 0, 'skipped': 0}
        items, errors = _collect_search(
            queries, key, 'dsh_search' if key == 'dsh' else 'kb_external', label,
            20 if key == 'dsh' else kb_top_k)
        entry['fetched'] = len(items)
        entry['errors'] = errors[:4]
        if errors and not items:
            entry['status'] = 'failed'
            entry['error'] = errors[0]['error']
        else:
            if items and do_import:
                result = _import_items(project_id, items, sync_id)
                entry['_import'] = result
                entry.update({'imported': result['imported'], 'skipped': result['skipped'],
                              'duplicates': result['duplicates'], 'leads': result['leads'],
                              'filtered': result['filtered']})
            elif items:
                entry['skipped'] = len(items)
            entry['status'] = 'done'
        results[key] = entry
    return results

def _run_collect(sync_id, payload):
    """后台线程：按所选来源分别取数，统一去重入库，分段结果写 intel_syncs。"""
    report = {'started_at': core.now(), 'project_id': payload['project_id'], 'per': payload['per'],
              'sources': payload.get('sources') or ['crawler'], 'queries': payload.get('queries') or []}
    status = 'SUCCEEDED'
    from . import research_runs as trace
    run = {"id":sync_id,"attempt":1,"kind":"intel.sync"}
    totals = {'imported': 0, 'skipped': 0, 'duplicates': 0, 'leads': 0, 'filtered': 0,
              'extracted_articles': 0, 'document_ids': [], 'item_count': 0}
    per_source = {}
    imported_any = False
    try:
        queries = payload.get('queries') or watch_terms() or _hot_queries(payload['project_id'])
        report['queries'] = queries
        trace.record(run, "source", "done", "使用所选来源：" + "、".join(SOURCE_LABELS[name] for name in payload['sources']))
        for key in payload['sources']:
            label = SOURCE_LABELS[key]
            entry = {'label': label, 'status': 'running', 'fetched': 0, 'queries': [],
                     'imported': 0, 'skipped': 0}
            trace.record(run, "fetch", "running", label + "通道取数中")
            result = None
            if key == 'crawler':
                items, detail = _collect_crawler(payload)
                entry.update(detail)
                if entry.get('status') != 'failed':
                    entry['status'] = 'done'
                    if items and payload.get('import_after'):
                        imported_any = True
                        result = _import_items(payload['project_id'], items, sync_id)
                        entry.update({'imported': result['imported'], 'skipped': result['skipped'],
                                      'duplicates': result['duplicates'], 'leads': result['leads'],
                                      'filtered': result['filtered']})
                    elif items:
                        entry['skipped'] = len(items)
            else:
                chunk = run_search_sources(
                    payload['project_id'], [key], queries,
                    kb_top_k=payload.get('kb_top_k', 10),
                    do_import=bool(payload.get('import_after')), sync_id=sync_id)[key]
                result = chunk.pop('_import', None)
                entry.update(chunk)
            if result:
                for name in ('imported', 'skipped', 'duplicates', 'leads', 'filtered', 'extracted_articles'):
                    totals[name] += result.get(name, 0)
                totals['document_ids'].extend(result.get('document_ids') or [])
                totals['item_count'] += result.get('item_count', 0)
                trace.record(run, "store", "running", label + "去重与入库", metrics=result)
            if entry.get('status') == 'failed':
                per_source[key] = entry
                trace.record(run, "fetch", "failed", entry.get('error') or (label + "取数失败"))
            else:
                entry['status'] = 'done'
                per_source[key] = entry
                trace.record(run, "fetch", "done",
                             label + "取得 " + str(entry.get('fetched', 0)) + " 条候选",
                             metrics={"fetched": entry.get('fetched', 0)})
        report['by_source'] = per_source
        crawler_entry = per_source.get('crawler')
        if crawler_entry:
            # 兼容旧前端与既有测试：顶层保留爬虫通道的采集回执
            report['collect'] = crawler_entry.get('collect') or {
                'error': crawler_entry.get('error') or '情报流服务不可用'}
        if imported_any:
            report['import'] = totals
        if not any(entry.get('status') == 'done' for entry in per_source.values()):
            status = 'FAILED'
            report['error'] = '所选来源都没有返回可用情报'
        elif any(entry.get('status') == 'failed' for entry in per_source.values()):
            report['warning'] = '部分来源未返回结果'
    except Exception as exc:  # 后台线程不能把异常抛给任何人
        status = 'FAILED'
        report['error'] = _error(exc)
    finally:
        report['finished_at'] = core.now()
        report['status'] = status
        try:
            core.execute('UPDATE intel_syncs SET status=?,report=?,updated_at=? WHERE id=?',
                         (status, core.dump(report), core.now(), sync_id))
        except Exception:
            pass

@router.post('/intel-hub/collect')
def intel_collect(p: CollectInput):
    init()
    core.require_project(p.project_id)
    sync_id = core.uid('sync')
    payload = {'project_id': p.project_id, 'per': p.per, 'import_after': p.import_after,
               'hours': p.hours, 'limit': p.limit, 'sources': _wanted_sources(p.sources),
               'queries': _clean_queries(p.queries), 'kb_top_k': p.kb_top_k}
    core.execute('INSERT INTO intel_syncs VALUES(?,?,?,?,?)',
                 (sync_id, 'RUNNING', core.dump(payload), core.now(), core.now()))
    threading.Thread(target=_run_collect, args=(sync_id, payload), name='intel-collect-' + sync_id,
                     daemon=True).start()
    return {'sync_id': sync_id, 'status': 'RUNNING',
            'sources': payload['sources'], 'queries': payload['queries']}

class WatchTermsInput(BaseModel):
    terms: list[str] = Field(default_factory=list)

@router.get('/intel-hub/watch-terms')
def intel_watch_terms():
    init()
    return {'terms': watch_terms(), 'limit': WATCH_TERMS_LIMIT}

@router.put('/intel-hub/watch-terms')
def intel_watch_terms_save(p: WatchTermsInput):
    init()
    return {'terms': _save_watch_terms(p.terms), 'limit': WATCH_TERMS_LIMIT}

@router.get('/intel-hub/sync/{sync_id}')
def intel_sync(sync_id: str):
    init()
    row = core.one('SELECT * FROM intel_syncs WHERE id=?', (sync_id,))
    if not row:
        raise HTTPException(404, '同步任务不存在')
    report = {}
    try:
        report = json.loads(row['report']) if row.get('report') else {}
    except ValueError:
        report = {}
    if row['status'] == 'RUNNING':
        # 运行中 report 里存的是请求参数，不向前端暴露原始载荷。
        report = {}
    return {'id': row['id'], 'status': row['status'], 'report': report,
            'created_at': row['created_at'], 'updated_at': row['updated_at'],
            'finished_at': report.get('finished_at'), 'running': row['status'] == 'RUNNING'}

def _cell(value):
    text = str(value if value is not None else '')
    return "'" + text if text[:1] in {'=', '+', '-', '@'} else text

@router.get('/intel-hub/export')
def intel_export(hours: int = Query(24, ge=1, le=720), limit: int = Query(500, ge=1, le=2000)):
    """可选：把当前情报条目导出 CSV（UTF-8 BOM，Excel 直接打开不乱码）。"""
    init()
    ok, data, _ = _feed(hours, limit)
    items = _items(data) if ok else []
    buffer = io.StringIO()
    buffer.write('\ufeff')
    writer = csv.writer(buffer)
    writer.writerow(['时间', '标题', '来源', '平台', '板块', '分类', '主题', '事件簇', '条目数', '链接', '摘要'])
    for item in items:
        title, desc, original, published, _ = _fields(item)
        writer.writerow([_cell(x) for x in (published, title, _text(item.get('source')),
                                            _text(item.get('platform')), _text(item.get('section')),
                                            _text(item.get('category')), _text(item.get('topic')),
                                            _text(item.get('cluster_id')), _number(item.get('count')),
                                            original, desc)])
    return Response(content=buffer.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="intel-hub-%dh.csv"' % hours})

# ---------------------------------------------------------------- 资料库视图
# 只读聚合：documents(kind IN ('intel','rss')) + 当前版本正文/元数据。
# 性能约定：一条 SQL 取窗口候选行（本机量级几千行），窗口/过滤/分面/分页都在 Python 内
# 完成；rss 的 source_id → sources.name 一次性建 map，不做逐条 N+1 查询。

LIBRARY_KINDS = ('intel', 'rss')
RSS_SECTION = 'RSS 订阅'
SNIPPET_CHARS = 260
LINK_PREFIXES = ('原文链接：', '原文链接:', '来源：', '来源:')
MIN_TIME = datetime.min.replace(tzinfo=timezone.utc)
TRANSLATE_BATCH = 8          # 契约 1.3：每 8 条一批
TRANSLATE_TOKENS = 3000      # 契约 1.3：批翻译 max_tokens
TRANSLATE_DESC = 400         # 契约 1.3：desc 取正文前 400 字
TRANSLATE_SYSTEM = ('你是防务情报翻译。把用户给出的条目译为简体中文，保留型号、数字、机构名与专有名词。'
                    '只输出 JSON 数组，元素形如 {"id":"原 id","title_zh":"中文标题",'
                    '"desc_zh":"中文摘要"}；不要输出任何解释、Markdown 或代码围栏。')
TRANSLATE_RETRY = '上次输出无法解析。只输出 JSON 数组，不要解释、不要代码围栏。'
LIBRARY_SQL = (
    'SELECT d.id id,d.title title,d.url url,d.kind kind,d.created_at created_at,'
    'd.project_id project_id,COALESCE(d.current_version_id,v.id) version_id,'
    'v.content content,v.metadata metadata FROM documents d JOIN document_versions v '
    'ON v.id=COALESCE(d.current_version_id,(SELECT id FROM document_versions '
    'WHERE document_id=d.id ORDER BY rowid DESC LIMIT 1)) WHERE ')

def _to_time(value):
    """解析 ISO-8601（含 +08:00 / Z）或「YYYY-MM-DD HH:MM:SS」；无时区按 UTC 处理。"""
    text = _text(value)
    if not text:
        return None
    if text.endswith(('Z', 'z')):
        text_iso = text[:-1] + '+00:00'
    else:
        text_iso = text
    try:
        parsed = datetime.fromisoformat(text_iso)
    except ValueError:
        parsed = None
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d',
                    '%Y/%m/%d %H:%M:%S', '%Y/%m/%d'):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

def _snippet(content):
    """摘要：去掉「原文链接/来源」行后压成单行，最多 260 字。"""
    lines = [line.strip() for line in (content or '').splitlines() if line.strip()]
    return ' '.join(x for x in lines if not x.startswith(LINK_PREFIXES))[:SNIPPET_CHARS]

def _escape_like(value):
    """LIKE 通配符转义：% 与 _ 按字面量匹配（SQL 侧 ESCAPE '\'）。"""
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')

def _web_url(value):
    text = _text(value)
    return text if text.lower().startswith(('http://', 'https://')) else ''

def _meta(value):
    try:
        data = json.loads(value or '{}')
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}

def _tag_list(value):
    """metadata 里的国家/型号容错读取：列表原样清洗，字符串按常见分隔符拆开。"""
    if isinstance(value, str):
        parts = re.split(r'[,，、;；]', value)
    elif isinstance(value, (list, tuple)):
        parts = value
    else:
        return []
    out = []
    for part in parts:
        text = _text(part) if isinstance(part, str) else ''
        if text and text not in out:
            out.append(text)
    return out

def _pic_list(value):
    """图片地址不能按 / 拆分（会毁掉 URL），只接受列表或单个字符串。"""
    parts = value if isinstance(value, (list, tuple)) else ([value] if isinstance(value, str) else [])
    out = []
    for part in parts:
        text = _text(part)
        if text and text not in out:
            out.append(text)
    return out

CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]')
KANA = re.compile(r'[\u3040-\u30ff]')
HANGUL = re.compile(r'[\uac00-\ud7af]')

def _cjk_ratio(text):
    """中文占比：汉字数 / 去空白后的字符数。日文假名或韩文谚文占比超过 6% 时判为外文，
    因为日文条目里的汉字会被误当成中文，导致日文稿件长期跳过翻译。"""
    value = _text(text)
    compact = re.sub(r'\s+', '', value)
    if not compact:
        return 0.0
    total = len(compact)
    if len(KANA.findall(compact)) / total > 0.06 or len(HANGUL.findall(compact)) / total > 0.06:
        return 0.0
    return len(CJK.findall(compact)) / total

def _json_array(text):
    """先截取首个 [ 到末个 ] 再解析，兼容模型把数组包在解释或代码围栏里。"""
    raw = _text(text)
    start, end = raw.find('['), raw.rfind(']')
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, list) else None

def _update_metadata(version_id, updates):
    """把 updates 合并进指定版本 metadata（翻译/补标签写回的唯一出口）；失败返回 False。"""
    ident = _text(version_id)
    if not ident or not isinstance(updates, dict) or not updates:
        return False
    try:
        row = core.one('SELECT metadata FROM document_versions WHERE id=?', (ident,))
        if not row:
            return False
        meta = _meta(row.get('metadata'))
        meta.update(updates)
        core.execute('UPDATE document_versions SET metadata=? WHERE id=?', (core.dump(meta), ident))
    except Exception:
        return False
    return True

def _source_names():
    """rss 元数据只有 source_id：一次查完 sources 建 map，避免逐条查询。"""
    names = {}
    for row in _safe_rows('SELECT id,name FROM sources'):
        ident = _text(row.get('id'))
        if ident:
            names[ident] = _text(row.get('name'))
    return names

def _library_item(row, names):
    """documents+版本行 → 资料库条目；下划线字段是排序/统计用的辅料，不对外输出。"""
    meta = _meta(row.get('metadata'))
    kind = _text(row.get('kind'))
    content = row.get('content') or ''
    created_at = _text(row.get('created_at'))
    published = _text(meta.get('published_at'))
    stamp = _to_time(published)
    if stamp is None:                      # 时间过滤/排序缺失回退 documents.created_at
        stamp = _to_time(created_at)
        published = created_at
    if kind == 'rss':
        source = names.get(_text(meta.get('source_id')), '') or _text(meta.get('source'))
        section, category, topic = RSS_SECTION, '', ''
    else:
        source = _text(meta.get('source')) or _text(meta.get('platform'))
        section = _text(meta.get('section'))
        category = _text(meta.get('category'))
        topic = _text(meta.get('topic'))
    title_zh = _text(meta.get('title_zh'))
    prepared = meta.get('reading_version') == intelligence_content.VERSION
    readable = not prepared or meta.get('content_scope') != 'lead'
    translated = (_text(meta.get('summary')) if meta.get('summary_language') == 'zh' else '') if prepared else _text(meta.get('desc_zh'))
    return {'id': _text(row.get('id')), 'title': _text(row.get('title')), 'snippet': (_text(meta.get('summary')) if prepared else _snippet(content)),
            'url': _web_url(meta.get('original_url')) or _web_url(row.get('url')), 'kind': kind,
            'source': source, 'section': section, 'category': category, 'topic': topic,
            'cluster_id': _text(meta.get('cluster_id')), 'published_at': published,
            'imported_at': _text(meta.get('imported_at')) or created_at, 'chars': len(content),
            'version_id': _text(row.get('version_id')), 'project_id': _text(row.get('project_id')),
            'title_zh': title_zh, 'desc_zh': translated,
            'countries': _tag_list(meta.get('countries')), 'models': _tag_list(meta.get('models')),
            '_ts': stamp, '_content': content, '_has_zh': bool(title_zh), '_readable': readable}

def _public(item):
    return {k: v for k, v in item.items() if not k.startswith('_')}

def _document_rows(kinds, project_id='', keyword=''):
    """一条 SQL 取候选行；keyword 走 LIKE（%/_ 转义），其余维度在 Python 内过滤。"""
    args = list(kinds)
    where = ['d.kind IN (' + ','.join('?' * len(kinds)) + ')']
    if _text(project_id):
        where.append('d.project_id=?')
        args.append(_text(project_id))
    text = _text(keyword)
    if text:
        pattern = '%' + _escape_like(text) + '%'
        where.append("(d.title LIKE ? ESCAPE '\\' OR v.content LIKE ? ESCAPE '\\')")
        args.extend([pattern, pattern])
    sql = LIBRARY_SQL + ' AND '.join(where) + ' ORDER BY d.created_at DESC'
    return _safe_rows(sql, tuple(args))

def _eq(name, wanted):
    return not wanted or name.strip().lower() == wanted.strip().lower()

def _has(name, wanted):
    return not wanted or wanted.strip().lower() in name.lower()

def _rank(counter, cap=0):
    pairs = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{'name': n, 'count': c} for n, c in (pairs[:cap] if cap else pairs)]

def _facets(items):
    """分面在过滤后、分页前的全量上统计；sources 只返回前 30。"""
    counts = {key: Counter(x[key] for x in items if x.get(key))
              for key in ('section', 'category', 'topic', 'source')}
    return {'sections': _rank(counts['section']), 'categories': _rank(counts['category']),
            'topics': _rank(counts['topic']), 'sources': _rank(counts['source'], 30)}

def _stats(items):
    """统计卡：窗口内 intel/rss 总量、今日条数、未译与已打标签条数。"""
    today = datetime.now(timezone.utc).astimezone().date()
    return {'documents': len(items),
            'intel': sum(1 for x in items if x['kind'] == 'intel'),
            'rss': sum(1 for x in items if x['kind'] == 'rss'),
            'today': sum(1 for x in items
                         if x['_ts'] is not None and x['_ts'].astimezone().date() == today),
            'untranslated': sum(1 for x in items if x['kind'] == 'rss' and not x['_has_zh']),
            'enriched': sum(1 for x in items if x['countries'] or x['models'])}

def _sort(items):
    return sorted(items, key=lambda x: x['_ts'] or MIN_TIME, reverse=True)

@router.get('/intel-hub/library')
def intel_library(hours: int = Query(720, ge=1, le=8760), section: str = '', category: str = '',
                  topic: str = '', source: str = '', keyword: str = '', kind: str = '',
                  limit: int = Query(120, ge=1, le=500), offset: int = Query(0, ge=0),
                  project_id: str = ''):
    """资料库列表：时间窗口 + 维度过滤 + 分面 + 统计卡。总量与 facets 不含分页影响。"""
    init()
    wanted_kind = _text(kind).lower()
    if wanted_kind and wanted_kind not in LIBRARY_KINDS:
        raise ValueError('kind 仅支持 intel 或 rss')
    names = _source_names()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    window = []
    for row in _document_rows(LIBRARY_KINDS, project_id, keyword):
        item = _library_item(row, names)
        if not item['_readable']:
            continue
        if item['_ts'] is not None and item['_ts'] < cutoff:
            continue
        window.append(item)
    stats = _stats(window)                 # 统计卡不受下方 facet 过滤影响，避免大屏数字跳动
    window = [x for x in window if (not wanted_kind or x['kind'] == wanted_kind)
              and _eq(x['section'], _text(section)) and _eq(x['category'], _text(category))
              and _eq(x['topic'], _text(topic)) and _has(x['source'], _text(source))]
    window = _sort(window)
    total = len(window)
    page = window[offset:offset + limit]
    return {'total': total, 'items': [_public(x) for x in page], 'facets': _facets(window),
            'stats': stats, 'hours': hours, 'limit': limit, 'offset': offset}

@router.get('/intel-hub/library/item/{document_id}')
def intel_library_item(document_id: str):
    """单条资料详情（右侧抽屉）：全文 + 归一后的来源/板块/分类/主题。"""
    init()
    rows = _safe_rows(LIBRARY_SQL + 'd.id=? AND d.kind IN (?,?) LIMIT 1',
                      (document_id, 'intel', 'rss'))
    if not rows:
        raise HTTPException(404, '资料不存在')
    item = _library_item(rows[0], _source_names())
    return {'id': item['id'], 'title': item['title'], 'content': item['_content'],
            'url': item['url'], 'kind': item['kind'], 'source': item['source'],
            'section': item['section'], 'category': item['category'], 'topic': item['topic'],
            'published_at': item['published_at'], 'imported_at': item['imported_at'],
            'version_id': item['version_id'], 'project_id': item['project_id'],
            'title_zh': item['title_zh'], 'desc_zh': item['desc_zh'],
            'countries': item['countries'], 'models': item['models']}

# ---------------------------------------------------------------- 翻译与标签

def _translate_kinds(kind):
    """契约 1.3：kind 可选 rss/intel/空；空表示两个种类一起处理。"""
    wanted = _text(kind).lower()
    if not wanted:
        return LIBRARY_KINDS
    if wanted not in LIBRARY_KINDS:
        raise ValueError('kind 仅支持 intel、rss 或留空')
    return (wanted,)

def _translate_candidates(kinds, only_missing, limit):
    """按创建时间倒序取待译条目；only_missing=true 时跳过已有 title_zh 的。"""
    out = []
    for row in _document_rows(kinds):
        meta = _meta(row.get('metadata'))
        prepared = meta.get('reading_version') == intelligence_content.VERSION
        if prepared and meta.get('content_scope') == 'lead':
            continue
        if only_missing and _text(meta.get('title_zh')) and (not prepared or meta.get('summary_language') == 'zh'):
            continue
        out.append(row)
        if len(out) >= limit:
            break
    return out

def _ask_translations(payload):
    """一批翻译：严格 JSON 提示 → 截取 [..] 解析；解析失败按契约重试一次。"""
    messages = [{'role': 'system', 'content': TRANSLATE_SYSTEM},
                {'role': 'user', 'content': core.dump(payload)}]
    text, meta = model_gateway.chat(messages, max_tokens=TRANSLATE_TOKENS)
    entries = _json_array(text)
    if entries is None:
        messages = messages + [{'role': 'user', 'content': TRANSLATE_RETRY}]
        text, meta = model_gateway.chat(messages, max_tokens=TRANSLATE_TOKENS)
        entries = _json_array(text)
    model = _text(meta.get('model')) if isinstance(meta, dict) else ''
    return entries, model

class TranslateInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=40)
    kind: str = ''
    only_missing: bool = True

@router.post('/intel-hub/library/translate')
def intel_library_translate(p: TranslateInput):
    """批量翻译：每 8 条一批，写回当前版本 metadata；中文标题直接跳过。"""
    init()
    kinds = _translate_kinds(p.kind)
    skipped = 0
    pending = []
    for row in _translate_candidates(kinds, p.only_missing, p.limit):
        title = _text(row.get('title'))
        profile = _meta(row.get('metadata'))
        if title and _cjk_ratio(title) >= 0.3 and (profile.get('reading_version') != intelligence_content.VERSION or _cjk_ratio(row.get('content') or '') >= 0.3):
            # 标题本身中文：不调模型，只补 title_zh，避免与 untranslated 统计互相打架。
            if _update_metadata(row.get('version_id'), {'title_zh': title}):
                skipped += 1
            continue
        pending.append(row)
    translated = failed = batches = 0
    for start in range(0, len(pending), TRANSLATE_BATCH):
        batch = pending[start:start + TRANSLATE_BATCH]
        batches += 1
        payload = [{'id': _text(row.get('id')), 'title': _text(row.get('title')),
                    'desc': _meta(row.get('metadata')).get('source_summary') or (row.get('content') or '')[:TRANSLATE_DESC]} for row in batch]
        try:
            entries, model = _ask_translations(payload)
        except model_gateway.NeedsInput:
            raise
        except Exception:
            entries, model = None, ''
        found = {}
        for entry in (entries or []):
            if not isinstance(entry, dict):
                continue
            ident = _text(entry.get('id'))
            title_zh = _text(entry.get('title_zh')) or _text(entry.get('title'))
            desc_zh = _text(entry.get('desc_zh')) or _text(entry.get('desc'))
            if ident and title_zh:
                found[ident] = (title_zh, desc_zh)
        stamp = core.now()
        for row in batch:
            pair = found.get(_text(row.get('id')))
            if not pair:
                failed += 1
                continue
            updates = {'title_zh': pair[0], 'translated_at': stamp, 'translated_by': model}
            if pair[1]:
                updates['desc_zh'] = pair[1]
                old = _meta(row.get('metadata'))
                if old.get('reading_version') == intelligence_content.VERSION:
                    profile = intelligence_content.prepare(
                        row['title'], row.get('content') or '', localized=pair[1],
                        scope=old.get('content_scope') or 'feed_excerpt',
                    )
                    if profile['summary_language'] == 'zh':
                        updates.update(summary=profile['summary'], summary_language='zh')
            if _update_metadata(row.get('version_id'), updates):
                translated += 1
            else:
                failed += 1
    remaining = 0
    for row in _document_rows(kinds):
        if not _text(_meta(row.get('metadata')).get('title_zh')):
            remaining += 1
    return {'translated': translated, 'failed': failed, 'skipped': skipped,
            'remaining': remaining, 'batches': batches}

def _url_key(value):
    """8700 与天穹的 url 去尾斜杠后对齐，避免同一条因写法差异匹配不上。"""
    return _text(value).rstrip('/')

def _feed_index(data):
    """/api/v1/intel/feed → {url_key: item}；兼容平铺与分组结构。"""
    index = {}
    for item in _items(data):
        url = _text(item.get('url'))
        if url:
            index.setdefault(_url_key(url), item)
    return index

class EnrichInput(BaseModel):
    limit: int = Field(default=800, ge=1, le=2000)

@router.post('/intel-hub/library/enrich')
def intel_library_enrich(p: EnrichInput):
    """补标签：先按 url 对齐 8700，未匹配的用本地词典抽国家/型号；只补缺失、可重复调用。"""
    init()
    ok, data, _ = _feed(720, 1000)
    index = _feed_index(data) if ok else {}
    rows = _document_rows(LIBRARY_KINDS)[:p.limit]
    updated = matched_8700 = extracted = 0
    for row in rows:
        meta = _meta(row.get('metadata'))
        version_id = _text(row.get('version_id'))
        url = _text(meta.get('original_url')) or _text(row.get('url'))
        item = index.get(_url_key(url)) if url else None
        patch = {}
        if item is not None:
            matched_8700 += 1
            if not _text(meta.get('title_zh')) and _text(item.get('title_zh')):
                patch['title_zh'] = _text(item.get('title_zh'))
            if not _text(meta.get('desc_zh')) and _text(item.get('desc_zh')):
                patch['desc_zh'] = _text(item.get('desc_zh'))
            if not _tag_list(meta.get('countries')):
                names = _tag_list(item.get('countries'))
                if names:
                    patch['countries'] = names
            if not _tag_list(meta.get('models')):
                names = _tag_list(item.get('models'))
                if names:
                    patch['models'] = names
            if not meta.get('pics'):
                pics = _pic_list(item.get('pics') or item.get('images'))
                if pics:
                    patch['pics'] = pics
        else:
            text = '\n'.join(x for x in (_text(row.get('title')), row.get('content') or '') if x)
            found_countries, found_models = intel_taxonomy.extract(text)
            if found_countries and not _tag_list(meta.get('countries')):
                patch['countries'] = found_countries
            if found_models and not _tag_list(meta.get('models')):
                patch['models'] = found_models
            if patch:
                # 契约要求 countries/models/enriched_at 一起落库：首次补标签时把另一侧的空列表也写上，
                # 但只写一次，保证重复调用不再产生变更（幂等）。
                if 'countries' not in meta:
                    patch.setdefault('countries', [])
                if 'models' not in meta:
                    patch.setdefault('models', [])
                extracted += 1
        if patch:
            patch['enriched_at'] = core.now()
            if _update_metadata(version_id, patch):
                updated += 1
    remaining = 0
    for row in _document_rows(LIBRARY_KINDS):
        meta = _meta(row.get('metadata'))
        if not (_tag_list(meta.get('countries')) or _tag_list(meta.get('models'))):
            remaining += 1
    return {'updated': updated, 'matched_8700': matched_8700,
            'extracted': extracted, 'remaining': remaining}

@router.get('/intel-hub/library/trending')
def intel_library_trending(hours: int = Query(720, ge=1, le=8760), limit: int = Query(6, ge=1, le=50),
                           project_id: str = ''):
    """重点事件：intel 按 metadata.cluster_id 分组，条数降序取前 N；title 取组内最新一条。"""
    init()
    names = _source_names()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    groups = {}
    for row in _document_rows(('intel',), project_id):
        item = _library_item(row, names)
        if not item['cluster_id']:
            continue
        if item['_ts'] is not None and item['_ts'] < cutoff:
            continue
        groups.setdefault(item['cluster_id'], []).append(item)
    clusters = []
    for cluster_id, members in groups.items():
        members = _sort(members)
        latest = members[0]
        sources = []
        for member in members:
            if member['source'] and member['source'] not in sources:
                sources.append(member['source'])
            if len(sources) >= 5:
                break
        clusters.append({'cluster_id': cluster_id, 'title': latest['title'], 'sources': sources,
                         'count': len(members), 'latest': latest['published_at'],
                         '_ts': latest['_ts'] or MIN_TIME})
    clusters.sort(key=lambda x: (-x['count'], -x['_ts'].timestamp()))
    return {'clusters': [_public(x) for x in clusters[:limit]], 'hours': hours, 'limit': limit}

# ---------------------------------------------------------------- 全球地图

def _geo_entry(title, snippet, url, source, time, models, kind, ident, countries):
    """地图统一条目：字段下划线前缀的仅内部聚合用，不外发。"""
    return {'id': ident, 'title': title, 'snippet': snippet, 'url': url, 'source': source,
            'time': time, 'models': list(models or []), 'kind': kind, '_countries': list(countries or [])}


def _aggregate_points(entries):
    """把带 _countries 的条目聚合成国别点：count/型号/latest/最多 20 条明细。"""
    agg = {}
    matched = unmatched = 0
    for entry in entries:
        names = [n for n in entry['_countries'] if intel_geo.point(n)]
        if not names:
            unmatched += 1
            continue
        matched += 1
        item = {k: v for k, v in entry.items() if not k.startswith('_')}
        for name in names:
            p = intel_geo.point(name)
            a = agg.get(name)
            if a is None:
                a = agg[name] = {'country': name, 'en': p['en'], 'iso2': p['iso2'],
                                 'lat': p['lat'], 'lng': p['lng'], 'count': 0,
                                 '_models': Counter(), 'latest': '', 'items': []}
            a['count'] += 1
            for m in item.get('models') or []:
                a['_models'][m] += 1
            if item.get('time') and (not a['latest'] or item['time'] > a['latest']):
                a['latest'] = item['time']
            if len(a['items']) < 20:
                a['items'].append(item)
    points = [{'country': a['country'], 'en': a['en'], 'iso2': a['iso2'],
               'lat': a['lat'], 'lng': a['lng'], 'count': a['count'],
               'models': _rank(a['_models'], 8), 'latest': a['latest'], 'items': a['items']}
              for a in agg.values()]
    points.sort(key=lambda x: (-x['count'], x['country']))
    return points, matched, unmatched


@router.get('/intel-hub/map/geo')
def intel_map_geo(scope: str = Query('library'), hours: int = Query(720, ge=1, le=8760),
                  kind: str = '', section: str = '', category: str = '', source: str = '',
                  keyword: str = '', project_id: str = ''):
    """全球地图国别聚合：scope=library 读天穹资料库，scope=live 读 8700 实时。"""
    init()
    wanted = _text(scope).lower() or 'library'
    if wanted == 'live':
        ok, data, error = _request('GET', '/api/v1/intel/feed',
                                   {'hours': hours, 'limit': 500, 'grouped': 0,
                                    'category': category, 'topic': '', 'section': section,
                                    'keyword': keyword})
        if not ok:
            return {'scope': 'live', 'online': False, 'error': error or '情报流服务不可用',
                    'points': [], 'matched': 0, 'unmatched': 0, 'total': 0, 'hours': hours}
        entries = []
        for it in _items(data):
            title = _text(it.get('title_zh')) or _text(it.get('title')) or '（无标题）'
            desc = _text(it.get('desc_zh')) or _text(it.get('desc')) or _text(it.get('summary'))
            names = _tag_list(it.get('countries'))
            if not names:
                names = intel_geo.countries(title + ' ' + desc)
            entries.append(_geo_entry(title, desc, _web_url(it.get('url')),
                                      _text(it.get('source')) or _text(it.get('platform')),
                                      _text(it.get('time')), _tag_list(it.get('models')),
                                      'live', _text(it.get('item_id')), names))
        points, matched, unmatched = _aggregate_points(entries)
        return {'scope': 'live', 'online': True, 'points': points,
                'matched': matched, 'unmatched': unmatched, 'total': len(entries), 'hours': hours}

    wanted_kind = _text(kind).lower()
    names_map = _source_names()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    entries = []
    for row in _document_rows(LIBRARY_KINDS, project_id, keyword):
        item = _library_item(row, names_map)
        if not item['_readable']:
            continue
        if item['_ts'] is not None and item['_ts'] < cutoff:
            continue
        if wanted_kind and item['kind'] != wanted_kind:
            continue
        if not (_eq(item['section'], _text(section)) and _eq(item['category'], _text(category))
                and _has(item['source'], _text(source))):
            continue
        names = item['countries']
        if not names:
            names = intel_geo.countries((item['title_zh'] or item['title']) + ' ' + item['snippet'])
        entries.append(_geo_entry(item['title_zh'] or item['title'], item['snippet'], item['url'],
                                  item['source'], item['published_at'], item['models'],
                                  item['kind'], item['id'], names))
    points, matched, unmatched = _aggregate_points(entries)
    return {'scope': 'library', 'online': True, 'points': points,
            'matched': matched, 'unmatched': unmatched, 'total': len(entries), 'hours': hours}


class MapSearchInput(BaseModel):
    query: str = Field(default='', min_length=1, max_length=200)
    mode: str = Field(default='hybrid', max_length=20)
    # 来源多选；为空时回落到 mode 单选（向后兼容）
    sources: list[str] = Field(default_factory=list)
    top_k: int = Field(default=20, ge=1, le=50)
    project_id: str = Field(default='prj_default', min_length=1, max_length=100)


@router.post('/intel-hub/map/search')
def intel_map_search(p: MapSearchInput):
    """在线检索（本地资料 + DeepSeek 官方检索 + 现有知识库）→ 地理定位 → 国别聚合。"""
    init()
    from . import retrieval
    chosen = retrieval.pick_providers(p.mode or 'hybrid', p.sources or None) if p.sources else None
    data = retrieval.search(p.project_id, p.query, p.mode or 'hybrid', p.top_k, sources=chosen)
    results = data.get('results') or []
    entries = []
    for it in results:
        title = _text(it.get('title'))
        snippet = _text(it.get('snippet'))
        names = intel_geo.countries(title + ' ' + snippet)
        ident = _text(it.get('document_id')) or _text(it.get('external_id')) or _web_url(it.get('url'))
        entries.append(_geo_entry(title, snippet, _web_url(it.get('url')),
                                  _text(it.get('provider_id')), _text(it.get('published_at')),
                                  [], 'search', ident or title, names))
    points, matched, unmatched = _aggregate_points(entries)
    return {'scope': 'search', 'query': p.query, 'mode': p.mode,
            'sources': chosen or retrieval.pick_providers(p.mode or 'hybrid', None),
            'points': points, 'matched': matched, 'unmatched': unmatched, 'total': len(entries),
            'provider_statuses': data.get('provider_statuses'), 'status': data.get('status')}

def install(app):
    """lead 在 backend/main.py 接线：intel_hub.install(app)。"""
    app.include_router(router)
    return router
