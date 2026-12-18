"""情报流桥接后端测试：MockTransport 模拟本机 8700，不联网。

与 tests/test_platform.py 的 client fixture 同构：把 core 指到 tmp_path 的临时 runtime，
只挂 intel_hub.router，因此不需要、也不修改 backend/main.py。
"""
import json
import time
import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from backend import core, intel_hub

FEED_ITEMS = [
    {'title': 'English title one', 'title_zh': '中文标题一', 'desc': 'The research institute released a report discussing the status of several existing satellite programs.', 'desc_zh': '研究机构发布新报告，介绍多项现有卫星计划的近期进展。',
     'url': 'https://example.org/intel/1', 'source': 'Defense News', 'platform': 'rss', 'section': '实时动态',
     'category': '装备', 'topic': '导弹', 'time': '2026-11-18T08:00:00+08:00', 'cluster_id': 'c1',
     'count': 2, 'sources': [{'name': 'Defense News'}]},
    {'title': 'English title two', 'title_zh': '', 'desc': 'The research institute published updated data on its annual licensing and funding program.',
     'url': 'https://example.org/intel/2', 'source': 'Defense One', 'platform': 'rss', 'section': '军事动态',
     'category': '航空', 'topic': '', 'time': '2026-11-18T09:00:00+08:00'},
    {'title': '同一事件的转载', 'desc': '与第一条同 url', 'url': 'https://example.org/intel/1',
     'source': '转载站', 'platform': 'web', 'time': '2026-11-18T10:00:00+08:00'},
]

HUB_FEEDS = [
    {'id': 'defensenews', 'name': 'Defense News', 'section': '实时动态', 'platform': 'rss', 'items': 3},
    {'id': '只出现在 8700 的信源', 'name': '只出现在 8700 的信源', 'section': '其他', 'platform': 'web', 'items': 1},
]

def make_handler(calls=None, offline=False, items=None):
    feed_items = FEED_ITEMS if items is None else items
    def handler(request):
        if calls is not None:
            calls.append((request.method, request.url.path, dict(request.url.params.multi_items())))
        if offline:
            raise httpx.ConnectError('模拟 8700 未启动', request=request)
        path = request.url.path
        if path == '/api/v1/intel/stats':
            return httpx.Response(200, json={'items': len(feed_items), 'events': 1,
                                             'by_platform': {'rss': 2}, 'by_category': {'装备': 1},
                                             'by_topic': {'导弹': 1}, 'models': [], 'countries': [],
                                             'top_events': [{'title': '中文标题一', 'count': 2}]})
        if path == '/api/v1/intel/feed':
            return httpx.Response(200, json={'items': feed_items, 'hours': 24, 'count': len(feed_items)})
        if path == '/api/v1/intel/feeds':
            return httpx.Response(200, json=HUB_FEEDS)
        if path == '/api/v1/intel/collect':
            return httpx.Response(200, json={'collected': 5, 'feeds': 2, 'per': 15})
        return httpx.Response(404, json={'error': 'not found'})
    return handler

def patch_hub(monkeypatch, handler):
    """把 intel_hub 里的 httpx.Client 换成 MockTransport（httpx 模块是同一个对象）。"""
    monkeypatch.setattr(intel_hub.intelligence_content, 'fetch_article', lambda url, title: ('', ''))
    real = httpx.Client
    monkeypatch.setattr(intel_hub.httpx, 'Client',
                        lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs))

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'RUNTIME', tmp_path)
    monkeypatch.setattr(core, 'FILES', tmp_path / 'files')
    monkeypatch.setattr(core, 'DB', tmp_path / 'platform.db')
    (tmp_path / 'files').mkdir()
    for name in ['TQ_MODEL_API_KEY', 'DEEPSEEK_API_KEY', 'TQ_LOCAL_API_KEY', 'TQ_KB_API_KEY', 'TQ_INTEL_HUB']:
        monkeypatch.delenv(name, raising=False)
    core.init()
    app = FastAPI()
    app.include_router(intel_hub.router)

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({'error': {'code': 'invalid_request', 'message': str(exc)}}, status_code=422)

    return TestClient(app)

def wait_sync(client, sync_id, timeout=10):
    deadline = time.time() + timeout
    body = {}
    while time.time() < deadline:
        body = client.get('/api/v1/intel-hub/sync/' + sync_id).json()
        if body.get('status') != 'RUNNING':
            return body
        time.sleep(0.02)
    raise AssertionError('同步任务未在 %.1f 秒内结束：%r' % (timeout, body))

def test_status_and_feed_online(client, monkeypatch):
    calls = []
    patch_hub(monkeypatch, make_handler(calls))
    body = client.get('/api/v1/intel-hub/status').json()
    assert body['online'] is True
    assert body['base_url'] == 'http://127.0.0.1:8700'
    assert body['stats']['items'] == len(FEED_ITEMS)
    assert body['documents'] == 0
    assert body['sources'] >= 600          # engines/sourcing/config/intel_feeds.json 650 条
    assert body['last_sync'] is None
    assert 'error' not in body
    feed = client.get('/api/v1/intel-hub/feed', params={'hours': 72, 'limit': 20, 'keyword': '导弹'}).json()
    assert feed['online'] is True and len(feed['items']) == len(FEED_ITEMS)
    assert calls[-1][1] == '/api/v1/intel/feed'
    assert calls[-1][2]['hours'] == '72' and calls[-1][2]['keyword'] == '导弹'
    feeds = client.get('/api/v1/intel-hub/feeds').json()
    assert [x['id'] for x in feeds] == [x['id'] for x in HUB_FEEDS]

def test_offline_degrades_to_200(client, monkeypatch):
    patch_hub(monkeypatch, make_handler(offline=True))
    status = client.get('/api/v1/intel-hub/status')
    assert status.status_code == 200
    body = status.json()
    assert body['online'] is False and body['stats'] == {} and body['error']
    assert body['documents'] == 0 and body['sources'] >= 600
    feed = client.get('/api/v1/intel-hub/feed')
    assert feed.status_code == 200
    assert feed.json()['online'] is False and feed.json()['items'] == [] and feed.json()['error']
    assert client.get('/api/v1/intel-hub/feeds').json() == []
    imported = client.post('/api/v1/intel-hub/import', json={'project_id': 'prj_default'})
    assert imported.status_code == 200
    assert imported.json()['imported'] == 0 and imported.json()['item_count'] == 0
    assert imported.json()['online'] is False and imported.json()['document_ids'] == []

def test_import_dedupes_by_url_and_builds_document(client, monkeypatch):
    calls = []
    patch_hub(monkeypatch, make_handler(calls))
    first = client.post('/api/v1/intel-hub/import',
                        json={'project_id': 'prj_default', 'hours': 48, 'limit': 200})
    assert first.status_code == 200
    body = first.json()
    assert body['imported'] == 2 and body['skipped'] == 1 and body['item_count'] == 3
    assert body['online'] is True and len(body['document_ids']) == 2
    assert calls[-1][1] == '/api/v1/intel/feed' and calls[-1][2]['grouped'] == '0'
    docs = core.rows('SELECT * FROM documents WHERE project_id=? ORDER BY rowid', ('prj_default',))
    assert len(docs) == 2 and {d['kind'] for d in docs} == {'intel'}
    assert {d['url'] for d in docs} == {'https://example.org/intel/1', 'https://example.org/intel/2'}
    target = next(d for d in docs if d['url'] == 'https://example.org/intel/1')
    version = core.one('SELECT * FROM document_versions WHERE document_id=?', (target['id'],))
    content = version['content']
    assert content.startswith('The research institute released')
    assert content.count('https://') == 0
    meta = json.loads(version['metadata'])
    assert meta['title_zh'] == '中文标题一'
    assert meta['summary'] == '研究机构发布新报告，介绍多项现有卫星计划的近期进展。'
    for key in ['title', 'original_url', 'source', 'platform', 'section', 'category', 'topic',
                'cluster_id', 'published_at']:
        assert key in meta, key
    assert meta['title'] == 'English title one' and meta['original_url'] == 'https://example.org/intel/1'
    assert meta['cluster_id'] == 'c1' and meta['published_at'] == '2026-11-18T08:00:00+08:00'
    assert meta['section'] == '实时动态' and meta['category'] == '装备' and meta['topic'] == '导弹'
    assert core.one('SELECT COUNT(*) n FROM intel_imports')['n'] == 2
    second = client.post('/api/v1/intel-hub/import', json={'project_id': 'prj_default'}).json()
    assert second['imported'] == 0 and second['skipped'] == 3 and second['document_ids'] == []
    assert core.one('SELECT COUNT(*) n FROM intel_imports')['n'] == 2
    assert core.one("SELECT COUNT(*) n FROM documents WHERE kind='intel'")['n'] == 2

def test_import_without_url_uses_title_time_hash(client, monkeypatch):
    items = [{'title': '无链接条目：防空导弹试射计划公布', 'desc': '军方在周三公布了本季度防空导弹试射计划，说明了靶场安排与拦截弹测试流程。', 'time': '2026-11-18T08:00:00+08:00'}]
    patch_hub(monkeypatch, make_handler(items=items))
    first = client.post('/api/v1/intel-hub/import', json={'project_id': 'prj_default'}).json()
    assert first['imported'] == 1 and first['skipped'] == 0
    doc = core.one("SELECT * FROM documents WHERE kind='intel'")
    assert doc['url'].startswith('intel://') and len(doc['url']) == len('intel://') + 20
    version = core.one('SELECT * FROM document_versions WHERE document_id=?', (doc['id'],))
    assert '原文链接' not in version['content']
    again = client.post('/api/v1/intel-hub/import', json={'project_id': 'prj_default'}).json()
    assert again['imported'] == 0 and again['skipped'] == 1

def test_import_rejects_unknown_project(client, monkeypatch):
    patch_hub(monkeypatch, make_handler([]))
    r = client.post('/api/v1/intel-hub/import', json={'project_id': 'prj_missing'})
    assert r.status_code == 422 and '项目不存在' in r.json()['error']['message']

def test_collect_runs_in_background_and_imports(client, monkeypatch):
    calls = []
    patch_hub(monkeypatch, make_handler(calls))
    started = client.post('/api/v1/intel-hub/collect',
                          json={'project_id': 'prj_default', 'per': 15, 'import_after': True})
    assert started.status_code == 200
    body = started.json()
    assert body['status'] == 'RUNNING' and body['sync_id'].startswith('sync_')
    sync_id = body['sync_id']
    row = core.one('SELECT * FROM intel_syncs WHERE id=?', (sync_id,))
    assert row is not None and row['status'] in {'RUNNING', 'SUCCEEDED'}
    done = wait_sync(client, sync_id)
    assert done['status'] == 'SUCCEEDED', done
    assert done['running'] is False and done['finished_at']
    assert done['report']['collect']['collected'] == 5
    assert done['report']['import']['imported'] == 2 and done['report']['import']['skipped'] == 1
    assert any(method == 'POST' and path == '/api/v1/intel/collect' and params.get('per') == '15'
               for method, path, params in calls)
    assert core.one("SELECT COUNT(*) n FROM documents WHERE kind='intel'")['n'] == 2
    status = client.get('/api/v1/intel-hub/status').json()
    assert status['last_sync']['id'] == sync_id and status['last_sync']['status'] == 'SUCCEEDED'
    assert status['last_sync']['finished_at'] == done['finished_at']
    assert status['documents'] == 2

def test_collect_failure_is_recorded_not_raised(client, monkeypatch):
    patch_hub(monkeypatch, make_handler(offline=True))
    started = client.post('/api/v1/intel-hub/collect', json={'project_id': 'prj_default', 'per': 5})
    assert started.status_code == 200
    done = wait_sync(client, started.json()['sync_id'])
    assert done['status'] == 'FAILED'
    assert done['report']['collect']['error']
    assert 'import' not in done['report']
    assert client.get('/api/v1/intel-hub/sync/sync_missing').status_code == 404

def test_collect_multiple_sources_and_watch_terms(client, monkeypatch):
    """爬虫 + DSH 检索 + 知识库 多选：分段取数、统一入库、词表驱动检索词。"""
    from backend import retrieval
    calls = []
    patch_hub(monkeypatch, make_handler(calls))
    seen = []
    def fake_remote(query, limit):
        seen.append(("dsh", query, limit))
        return [{"provider_id": "deepseek_web", "title": "伊朗试射新型弹道导弹",
                 "url": "https://example.org/dsh/1", "published_at": "2026-11-20T08:00:00+08:00",
                 "snippet": "伊朗军方公布了一次弹道导弹试射，称命中预定靶标并完成全部测试科目。"}]
    def fake_kb(query, limit):
        seen.append(("kb", query, limit))
        return [{"provider_id": "external_kb", "title": "防空体系技术评估", "external_id": "kb-97",
                 "snippet": "评估报告梳理了区域防空体系的雷达覆盖、拦截弹配系与指挥流程，指出多国联合部署中的协同问题。"}]
    monkeypatch.setattr(retrieval, "remote_search", fake_remote)
    monkeypatch.setattr(retrieval, "kb_search", fake_kb)
    saved = client.put("/api/v1/intel-hub/watch-terms", json={"terms": ["乌克兰 无人机", "S-400"]}).json()
    assert saved["terms"] == ["乌克兰 无人机", "S-400"]
    assert client.get("/api/v1/intel-hub/watch-terms").json()["terms"] == ["乌克兰 无人机", "S-400"]
    started = client.post("/api/v1/intel-hub/collect", json={
        "project_id": "prj_default", "sources": ["crawler", "dsh", "kb"],
        "queries": ["伊朗 导弹"], "kb_top_k": 5}).json()
    assert started["sources"] == ["crawler", "dsh", "kb"] and started["queries"] == ["伊朗 导弹"]
    done = wait_sync(client, started["sync_id"])
    assert done["status"] == "SUCCEEDED", done
    by = done["report"]["by_source"]
    assert set(by) == {"crawler", "dsh", "kb"}
    assert by["crawler"]["imported"] == 2 and by["crawler"]["fetched"] == 3
    assert by["dsh"]["fetched"] == 1 and by["dsh"]["queries"] == ["伊朗 导弹"]
    assert by["kb"]["fetched"] == 1
    assert seen == [("dsh", "伊朗 导弹", 20), ("kb", "伊朗 导弹", 5)]
    assert done["report"]["import"]["item_count"] == by["crawler"]["fetched"] + 2


def test_collect_uses_watch_terms_and_reports_missing_knowledge_base(client, monkeypatch):
    from backend import retrieval
    patch_hub(monkeypatch, make_handler([]))
    queries = []
    monkeypatch.setattr(retrieval, "remote_search",
                        lambda query, limit: queries.append(query) or [])
    def missing(query, limit):
        raise ValueError("现有知识库接口未配置")
    monkeypatch.setattr(retrieval, "kb_search", missing)
    client.put("/api/v1/intel-hub/watch-terms", json={"terms": ["黑海 舰队", "无人机 蜂群"]})
    started = client.post("/api/v1/intel-hub/collect",
                          json={"project_id": "prj_default", "sources": ["dsh", "kb"]}).json()
    done = wait_sync(client, started["sync_id"])
    by = done["report"]["by_source"]
    assert queries == ["黑海 舰队", "无人机 蜂群"]
    assert by["dsh"]["status"] == "done" and by["dsh"]["fetched"] == 0
    assert by["kb"]["status"] == "failed" and "知识库" in by["kb"]["error"]
    # DSH 通道跑通（0 条也算成功），整轮不判失败，只标记部分来源未返回
    assert done["status"] == "SUCCEEDED" and done["report"]["warning"]

def test_sources_merge_and_batch_import(client, monkeypatch):
    patch_hub(monkeypatch, make_handler([]))
    listing = client.get('/api/v1/intel-hub/sources').json()
    assert isinstance(listing, list) and len(listing) >= 600
    by_id = {x['id']: x for x in listing}
    assert by_id['defensenews']['items'] == 3 and by_id['defensenews']['reachable'] is True
    assert by_id['defensenews']['in_project'] is False
    assert 'defenseone' in by_id and by_id['defenseone']['reachable'] is False
    assert by_id['只出现在 8700 的信源']['items'] == 1
    assert by_id['只出现在 8700 的信源']['importable'] is False
    assert by_id['defensenews']['importable'] is True
    for item in listing[:5]:
        assert set(item) == {'id', 'name', 'url', 'section', 'platform', 'items', 'in_project', 'reachable', 'importable'}
    body = {'project_id': 'prj_default', 'all': False, 'ids': ['defensenews', 'defenseone']}
    first = client.post('/api/v1/intel-hub/sources/import', json=body)
    assert first.status_code == 200 and first.json() == {'imported': 2, 'skipped': 0, 'total': 2}
    again = client.post('/api/v1/intel-hub/sources/import', json=body)
    assert again.json() == {'imported': 0, 'skipped': 2, 'total': 2}
    rows = core.rows('SELECT * FROM sources WHERE project_id=?', ('prj_default',))
    assert len(rows) == 2 and {r['kind'] for r in rows} == {'rss'}
    listing2 = {x['id']: x for x in client.get('/api/v1/intel-hub/sources',
                                               params={'project_id': 'prj_default'}).json()}
    assert listing2['defensenews']['in_project'] is True and listing2['defenseone']['in_project'] is True
    empty = client.post('/api/v1/intel-hub/sources/import',
                        json={'project_id': 'prj_default', 'all': False, 'ids': [], 'sections': []})
    assert empty.status_code == 422

def test_sources_import_section_filter(client, monkeypatch):
    patch_hub(monkeypatch, make_handler([]))
    sections = {x['section'] for x in intel_hub.catalog()}
    assert '实时态势' in sections and len(sections) >= 8       # 673 条目录的板块（新增军工企业）
    expected = [x for x in intel_hub.catalog() if x['section'] == '专题']
    r = client.post('/api/v1/intel-hub/sources/import',
                    json={'project_id': 'prj_default', 'all': False, 'sections': ['专题']})
    assert r.status_code == 200
    names, urls, unique = set(), set(), 0
    for entry in expected:                     # 目录内同名/同 url 只入一条
        if entry['name'] in names or entry['url'] in urls:
            continue
        names.add(entry['name'])
        urls.add(entry['url'])
        unique += 1
    assert r.json()['total'] == len(expected)
    assert r.json()['imported'] == unique and r.json()['skipped'] == len(expected) - unique
    assert core.one("SELECT COUNT(*) n FROM sources WHERE project_id='prj_default'")['n'] == unique

def test_base_url_guard(client, monkeypatch):
    monkeypatch.setenv('TQ_INTEL_HUB', 'http://evil.example:8700')
    assert client.get('/api/v1/intel-hub/status').status_code == 422
    monkeypatch.setenv('TQ_INTEL_HUB', 'http://localhost:8700/')
    assert intel_hub.base_url() == 'http://localhost:8700'
    for bad in ['https://127.0.0.1:8700', 'http://127.0.0.1:8700/api', 'http://user:pw@127.0.0.1:8700',
                'http://10.0.0.5:8700']:
        monkeypatch.setenv('TQ_INTEL_HUB', bad)
        with pytest.raises(ValueError):
            intel_hub.base_url()
    monkeypatch.delenv('TQ_INTEL_HUB')
    assert intel_hub.base_url() == 'http://127.0.0.1:8700'

def test_export_csv_has_utf8_bom(client, monkeypatch):
    patch_hub(monkeypatch, make_handler([]))
    r = client.get('/api/v1/intel-hub/export', params={'hours': 24})
    assert r.status_code == 200
    assert r.content.startswith(b'\xef\xbb\xbf')
    assert 'text/csv' in r.headers['content-type']
    assert '中文标题一' in r.text and '原文链接' not in r.text
