"""情报增强后端测试：翻译 / 国家型号标签 / 资料库新字段。

与 tests/test_intel_library.py 同构：core 指向 tmp_path 的临时 runtime，只挂 intel_hub.router。
不联网、不真实调用模型：8700 用 httpx.MockTransport 模拟，model_gateway.chat 一律 monkeypatch。
"""
import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from backend import core, intel_hub, intel_taxonomy, model_gateway

PROJECT = 'prj_default'

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'RUNTIME', tmp_path)
    monkeypatch.setattr(core, 'FILES', tmp_path / 'files')
    monkeypatch.setattr(core, 'DB', tmp_path / 'platform.db')
    (tmp_path / 'files').mkdir()
    for name in ['TQ_MODEL_API_KEY', 'DEEPSEEK_API_KEY', 'TQ_LOCAL_API_KEY', 'TQ_KB_API_KEY',
                 'TQ_INTEL_HUB']:
        monkeypatch.delenv(name, raising=False)
    core.init()
    app = FastAPI()
    app.include_router(intel_hub.router)

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({'error': {'code': 'invalid_request', 'message': str(exc)}},
                            status_code=422)

    @app.exception_handler(model_gateway.NeedsInput)
    async def needs_input(request, exc):
        return JSONResponse({'error': {'code': 'needs_input', 'message': str(exc)}},
                            status_code=409)

    return TestClient(app)

# ---------------------------------------------------------------- 造数据

def _add_source(name='Test RSS', url='https://example.org/rss/feed.xml'):
    ident = core.uid('src')
    core.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)',
                 (ident, PROJECT, name, url, 'rss', core.now()))
    return ident

def _add(kind, title, url, meta=None, summary=''):
    lines = [title]
    if summary:
        lines.append(summary)
    if kind == 'intel' and url.startswith('http'):
        lines.append('原文链接：' + url)
    lines.append('来源：RSS 订阅' if kind == 'rss' else '来源：Test Wire · mastodon')
    return core.store_document(PROJECT, title, '\n'.join(lines), url=url, kind=kind,
                               metadata=meta or {'imported_at': core.now()})['document_id']

def _add_rss(title, url, source_id=None, extra=None, summary=''):
    meta = {'source_id': source_id or _add_source(), 'imported_at': core.now()}
    meta.update(extra or {})
    return _add('rss', title, url, meta, summary)

def _add_intel(title, url, extra=None, summary=''):
    meta = {'title': title, 'original_url': url, 'source': 'Test Wire',
            'platform': 'mastodon', 'section': '实时态势', 'category': '军事领域',
            'topic': '装备与武器系统', 'published_at': core.now(), 'imported_at': core.now()}
    meta.update(extra or {})
    return _add('intel', title, url, meta, summary)

def _meta_of(document_id):
    row = core.one('SELECT metadata FROM document_versions WHERE document_id=? '
                   'ORDER BY rowid DESC LIMIT 1', (document_id,))
    return json.loads(row['metadata'])

def patch_hub(monkeypatch, handler):
    """把 intel_hub 里的 httpx.Client 换成 MockTransport（httpx 是同一个模块对象）。"""
    real = httpx.Client
    monkeypatch.setattr(intel_hub.httpx, 'Client',
                        lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs))

def feed_handler(items):
    def handler(request):
        if request.url.path == '/api/v1/intel/feed':
            return httpx.Response(200, json={'items': items, 'hours': 720})
        return httpx.Response(404, json={'error': 'not found'})
    return handler

def offline_handler(request):
    raise httpx.ConnectError('模拟 8700 未启动', request=request)

def patch_chat(monkeypatch, replying):
    """replying(call_index, payload) -> 模型正文；返回调用记录。"""
    calls = []

    def fake(messages, max_tokens=6000):
        payload = None
        try:
            payload = json.loads(messages[1]['content'])
        except (IndexError, KeyError, ValueError):
            payload = None
        calls.append({'messages': messages, 'max_tokens': max_tokens, 'payload': payload})
        reply = replying(len(calls) - 1, payload)
        if isinstance(reply, Exception):
            raise reply
        return reply, {'model': 'mock-translator', 'mode': 'provider'}

    monkeypatch.setattr(model_gateway, 'chat', fake)
    return calls

def translate_reply(payload):
    entries = [{'id': item['id'], 'title_zh': '译：' + item['title'],
                'desc_zh': '译摘：' + item['desc'][:20]} for item in (payload or [])]
    return json.dumps(entries, ensure_ascii=False)

# ---------------------------------------------------------------- 资料库字段

def test_library_items_and_stats_gain_enhance_fields(client):
    ident = _add_intel('甲·导弹试射', 'https://example.org/intel/a',
                       {'title_zh': '甲·导弹试射', 'desc_zh': '中文摘要',
                        'countries': ['美国'], 'models': ['F-35']})
    rss_plain = _add_rss('Plain English RSS', 'https://example.org/rss/1')
    rss_zh = _add_rss('已有中文标题的订阅', 'https://example.org/rss/2',
                      extra={'title_zh': '已有中文标题的订阅'})
    body = client.get('/api/v1/intel-hub/library').json()
    items = {x['id']: x for x in body['items']}
    assert set(items) == {ident, rss_plain, rss_zh}
    current = {row['id']: row['current_version_id']
               for row in core.rows('SELECT id,current_version_id FROM documents')}
    intel = items[ident]
    assert intel['version_id'] == current[ident]
    assert intel['project_id'] == PROJECT
    assert intel['title_zh'] == '甲·导弹试射' and intel['desc_zh'] == '中文摘要'
    assert intel['countries'] == ['美国'] and intel['models'] == ['F-35']
    assert items[rss_plain]['title_zh'] == '' and items[rss_plain]['countries'] == []
    assert items[rss_zh]['title_zh'] == '已有中文标题的订阅'
    stats = body['stats']
    assert stats['documents'] == 3 and stats['intel'] == 1 and stats['rss'] == 2
    assert stats['untranslated'] == 1          # 只有英文 rss 未译
    assert stats['enriched'] == 1              # 只有 intel 有国家/型号
    sections = {x['name'] for x in body['facets']['sections']}
    assert 'RSS 订阅' in sections and '实时态势' in sections

def test_library_item_detail_gains_version_id_and_tags(client):
    ident = _add_intel('乙·预警机', 'https://example.org/intel/b',
                       {'title_zh': '乙·中文', 'desc_zh': '乙·摘要',
                        'countries': ['中国'], 'models': ['J-20']})
    text_id = core.store_document(PROJECT, '普通资料', '不是情报')['document_id']
    body = client.get('/api/v1/intel-hub/library/item/' + ident).json()
    current = core.one('SELECT current_version_id FROM documents WHERE id=?', (ident,))
    assert body['version_id'] == current['current_version_id']
    assert body['project_id'] == PROJECT
    assert body['title_zh'] == '乙·中文' and body['desc_zh'] == '乙·摘要'
    assert body['countries'] == ['中国'] and body['models'] == ['J-20']
    assert client.get('/api/v1/intel-hub/library/item/' + text_id).status_code == 404

# ---------------------------------------------------------------- translate

def test_translate_writes_metadata_skips_chinese_and_batches(client, monkeypatch):
    first = _add_rss('Missile test over Europe', 'https://example.org/rss/e1',
                     summary='English summary one')
    second = _add_rss('Drone strike reported', 'https://example.org/rss/e2',
                      summary='English summary two')
    chinese = _add_rss('俄军试射新型导弹', 'https://example.org/rss/zh',
                       summary='中文摘要')
    calls = patch_chat(monkeypatch, lambda index, payload: translate_reply(payload))
    body = client.post('/api/v1/intel-hub/library/translate',
                       json={'limit': 20, 'kind': 'rss', 'only_missing': True}).json()
    assert body == {'translated': 2, 'failed': 0, 'skipped': 1, 'remaining': 0, 'batches': 1}
    assert len(calls) == 1 and calls[0]['max_tokens'] == 3000
    assert len(calls[0]['payload']) == 2                    # 中文那条不进模型
    assert {x['id'] for x in calls[0]['payload']} == {first, second}
    assert '只输出 JSON' in calls[0]['messages'][0]['content']
    for ident in (first, second):
        meta = _meta_of(ident)
        assert meta['title_zh'].startswith('译：')
        assert meta['desc_zh'].startswith('译摘：')
        assert meta['translated_by'] == 'mock-translator' and meta['translated_at']
    zh_meta = _meta_of(chinese)
    assert zh_meta['title_zh'] == '俄军试射新型导弹'
    assert 'translated_by' not in zh_meta                    # 跳过不写模型字段
    # 幂等：再跑一次没有待译条目，也不再调用模型
    again = client.post('/api/v1/intel-hub/library/translate',
                        json={'limit': 20, 'kind': 'rss'}).json()
    assert again == {'translated': 0, 'failed': 0, 'skipped': 0, 'remaining': 0, 'batches': 0}
    assert len(calls) == 1
    assert client.get('/api/v1/intel-hub/library').json()['stats']['untranslated'] == 0

def test_translate_parses_json_wrapped_in_code_fence(client, monkeypatch):
    ident = _add_rss('Fence wrapped title', 'https://example.org/rss/f1')
    calls = patch_chat(
        monkeypatch,
        lambda index, payload: '好的，结果如下：\n```json\n'
        + json.dumps([{'id': ident, 'title_zh': '围栏中文', 'desc_zh': '围栏摘要'}]) + '\n```')
    body = client.post('/api/v1/intel-hub/library/translate',
                       json={'kind': 'rss'}).json()
    assert body['translated'] == 1 and body['failed'] == 0 and body['batches'] == 1
    assert len(calls) == 1                                   # 截取 [..] 后一次成功
    assert _meta_of(ident)['title_zh'] == '围栏中文'

def test_translate_retries_once_when_json_invalid(client, monkeypatch):
    ident = _add_rss('Retry title', 'https://example.org/rss/r1')
    calls = patch_chat(
        monkeypatch,
        lambda index, payload: '抱歉，无法输出'
        if index == 0 else json.dumps([{'id': ident, 'title_zh': '重试中文'}], ensure_ascii=False))
    body = client.post('/api/v1/intel-hub/library/translate',
                       json={'kind': 'rss'}).json()
    assert body['translated'] == 1 and body['failed'] == 0 and body['batches'] == 1
    assert len(calls) == 2
    assert '只输出 JSON' in calls[1]['messages'][-1]['content']
    assert _meta_of(ident)['title_zh'] == '重试中文'

def test_translate_counts_failed_when_json_never_parses(client, monkeypatch):
    _add_rss('Broken one', 'https://example.org/rss/b1')
    _add_rss('Broken two', 'https://example.org/rss/b2')
    calls = patch_chat(monkeypatch, lambda index, payload: '这仍然不是 JSON')
    body = client.post('/api/v1/intel-hub/library/translate',
                       json={'kind': 'rss'}).json()
    assert body == {'translated': 0, 'failed': 2, 'skipped': 0, 'remaining': 2, 'batches': 1}
    assert len(calls) == 2                                   # 一批只重试一次

def test_translate_requires_configured_model(client):
    _add_rss('Needs model', 'https://example.org/rss/n1')
    response = client.post('/api/v1/intel-hub/library/translate', json={'kind': 'rss'})
    assert response.status_code == 409
    assert response.json()['error']['code'] == 'needs_input'

def test_translate_kind_filter_limit_and_validation(client, monkeypatch):
    calls = patch_chat(monkeypatch, lambda index, payload: translate_reply(payload))
    _add_intel('Intel English title', 'https://example.org/intel/i1')
    _add_rss('RSS English title', 'https://example.org/rss/k1')
    body = client.post('/api/v1/intel-hub/library/translate',
                       json={'limit': 5, 'kind': ''}).json()
    assert body['translated'] == 2 and len(calls) == 1
    assert client.post('/api/v1/intel-hub/library/translate',
                       json={'limit': 41}).status_code == 422
    assert client.post('/api/v1/intel-hub/library/translate',
                       json={'limit': 0}).status_code == 422
    bad = client.post('/api/v1/intel-hub/library/translate', json={'kind': 'video'})
    assert bad.status_code == 422 and 'kind' in bad.json()['error']['message']

# ---------------------------------------------------------------- enrich

def test_enrich_matches_8700_fills_missing_and_is_idempotent(client, monkeypatch):
    first = _add_rss('First English', 'https://example.org/intel/1')
    second = _add_rss('Second English', 'https://example.org/intel/2',
                      extra={'countries': ['中国'], 'title_zh': '已有中文'})
    third = _add_rss('Russia S-400 deployment', 'https://example.org/rss/9',
                     summary='Russia moved S-400 systems')
    patch_hub(monkeypatch, feed_handler([
        {'url': 'https://example.org/intel/1/', 'countries': ['美国'], 'models': ['F-35'],
         'title_zh': '中文一', 'desc_zh': '摘要一', 'pics': ['https://img.example/1.png']},
        {'url': 'https://example.org/intel/2', 'countries': ['俄罗斯'], 'models': ['S-400'],
         'desc_zh': '摘要二', 'title_zh': '不该覆盖'},
    ]))
    body = client.post('/api/v1/intel-hub/library/enrich', json={'limit': 800}).json()
    assert body == {'updated': 3, 'matched_8700': 2, 'extracted': 1, 'remaining': 0}
    meta_one = _meta_of(first)
    assert meta_one['countries'] == ['美国'] and meta_one['models'] == ['F-35']
    assert meta_one['title_zh'] == '中文一' and meta_one['desc_zh'] == '摘要一'
    assert meta_one['pics'] == ['https://img.example/1.png'] and meta_one['enriched_at']
    meta_two = _meta_of(second)
    assert meta_two['countries'] == ['中国']                 # 已有国家不被 8700 覆盖
    assert meta_two['models'] == ['S-400'] and meta_two['desc_zh'] == '摘要二'
    assert meta_two['title_zh'] == '已有中文'
    meta_three = _meta_of(third)
    assert meta_three['countries'] == ['俄罗斯']
    assert meta_three['models'] == ['S-400'] and meta_three['enriched_at']
    before = _meta_of(first)
    again = client.post('/api/v1/intel-hub/library/enrich', json={'limit': 800}).json()
    assert again == {'updated': 0, 'matched_8700': 2, 'extracted': 0, 'remaining': 0}
    assert _meta_of(first) == before                         # 幂等：第二次不改 metadata
    stats = client.get('/api/v1/intel-hub/library').json()['stats']
    assert stats['enriched'] == 3 and stats['untranslated'] == 1

def test_enrich_falls_back_to_dictionary_when_8700_offline(client, monkeypatch):
    first = _add_intel('US F-35 and Russia S-400 exercise',
                       'https://example.org/intel/o1',
                       summary='The Pentagon confirmed F-35 and S-400 activity.')
    second = _add_rss('俄罗斯举行演习', 'https://example.org/rss/o2',
                      summary='塔斯社报道')
    patch_hub(monkeypatch, offline_handler)
    body = client.post('/api/v1/intel-hub/library/enrich', json={'limit': 800}).json()
    assert body == {'updated': 2, 'matched_8700': 0, 'extracted': 2, 'remaining': 0}
    meta_one = _meta_of(first)
    assert set(meta_one['countries']) == {'美国', '俄罗斯'}
    assert set(meta_one['models']) == {'F-35', 'S-400'}
    meta_two = _meta_of(second)
    assert meta_two['countries'] == ['俄罗斯'] and meta_two['models'] == []
    assert meta_two['enriched_at']

# ---------------------------------------------------------------- 词典

def test_taxonomy_dictionary_countries_and_models():
    assert intel_taxonomy.countries('The Pentagon said the U.S. Navy will deploy.') == ['美国']
    assert intel_taxonomy.countries('俄罗斯与乌克兰的冲突') == ['俄罗斯', '乌克兰']
    assert intel_taxonomy.countries('Shipped to Taiwan') == ['台湾']
    assert intel_taxonomy.models('F-35 and S-400 and Type 055 and F/A-18') == sorted(
        ['F-35', 'S-400', 'Type 055', 'F/A-18'])
    assert intel_taxonomy.models('F-350 is not a whitelisted model') == []
    assert intel_taxonomy.models('isr software') == []
    assert intel_taxonomy.extract('') == ([], [])
    assert intel_taxonomy.extract('Russia uses S-400') == (['俄罗斯'], ['S-400'])
