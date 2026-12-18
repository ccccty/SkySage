"""情报全球地图后端测试：intel_geo 词典 + map/geo(library/live) + map/search。

与 tests/test_intel_library.py / tests/test_intel_enhance.py 同构：core 指向 tmp_path 的临时 runtime，
只挂 intel_hub.router，不联网。live 走 monkeypatch intel_hub._request，search 走 monkeypatch
backend.retrieval.search。
"""
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from backend import core, intel_hub, intel_geo, retrieval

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

    return TestClient(app)


def _add_intel(title, url, extra=None):
    meta = {'title': title, 'original_url': url, 'source': 'Test Wire',
            'platform': 'mastodon', 'section': '实时态势', 'category': '军事领域',
            'topic': '装备与武器系统', 'published_at': core.now(), 'imported_at': core.now()}
    meta.update(extra or {})
    content = '\n'.join([title, '摘要：' + title, '原文链接：' + url, '来源：Test Wire · mastodon'])
    return core.store_document(PROJECT, title, content, url=url, kind='intel',
                               metadata=meta)['document_id']


# ---------------------------------------------------------------- intel_geo 词典

def test_geo_countries_matches_aliases():
    names = intel_geo.countries('The US Navy and Russia deployed near Taiwan')
    assert set(names) == {'美国', '俄罗斯', '台湾'}


def test_geo_point_lat_lng_en():
    p = intel_geo.point('美国')
    assert p == {'country': '美国', 'en': 'United States', 'iso2': 'US',
                 'lat': 38.90, 'lng': -77.04}


def test_geo_extract_empty():
    assert intel_geo.extract('') == ([], [])


def test_geo_point_unknown_returns_none():
    assert intel_geo.point('火星') is None


# ---------------------------------------------------------------- map/geo library

def test_map_geo_library_aggregates_countries(client):
    _add_intel('美国 F-35 部署', 'https://example.org/intel/us',
               {'countries': ['美国'], 'models': ['F-35']})
    _add_intel('俄罗斯 S-400 试射', 'https://example.org/intel/ru',
               {'countries': ['俄罗斯'], 'models': ['F-35']})
    body = client.get('/api/v1/intel-hub/map/geo?scope=library').json()
    assert body['scope'] == 'library' and body['online'] is True
    assert body['total'] >= 2
    points = {p['country']: p for p in body['points']}
    assert '美国' in points and '俄罗斯' in points
    us = points['美国']
    assert us['count'] == 1
    assert [m['name'] for m in us['models']] == ['F-35']
    assert us['lat'] == 38.90 and us['lng'] == -77.04


# ---------------------------------------------------------------- map/geo live

def test_map_geo_live_online_geocodes_by_title(client, monkeypatch):
    def fake_request(method, path, params=None):
        assert path == '/api/v1/intel/feed'
        return (True, {'items': [{'title_zh': '俄罗斯试射', 'desc': '', 'countries': [],
                                  'models': [], 'url': 'https://x', 'source': 's',
                                  'time': '2026-11-20T00:00:00+08:00', 'item_id': 'a1'}]}, '')
    monkeypatch.setattr(intel_hub, '_request', fake_request)
    body = client.get('/api/v1/intel-hub/map/geo?scope=live').json()
    assert body['scope'] == 'live' and body['online'] is True
    points = {p['country']: p for p in body['points']}
    assert '俄罗斯' in points and points['俄罗斯']['count'] >= 1
    assert body['total'] == 1 and body['matched'] == 1 and body['unmatched'] == 0


def test_map_geo_live_offline(client, monkeypatch):
    def fake_request(method, path, params=None):
        return (False, None, 'offline')
    monkeypatch.setattr(intel_hub, '_request', fake_request)
    body = client.get('/api/v1/intel-hub/map/geo?scope=live').json()
    assert body['scope'] == 'live' and body['online'] is False
    assert body['error'] == 'offline'
    assert body['points'] == [] and body['total'] == 0


# ---------------------------------------------------------------- map/search

def test_map_search_geocodes_and_passes_provider_status(client, monkeypatch):
    result = {'results': [{'title': 'Iran missile test', 'snippet': 'Iran tested a missile',
                           'url': 'https://x', 'provider_id': 'deepseek_web',
                           'published_at': '2026-11-20T00:00:00+08:00'}],
              'provider_statuses': [{'provider_id': 'deepseek_web', 'status': 'success', 'count': 1}],
              'status': 'success'}

    def fake_search(project_id, query, mode, top_k, sources=None):
        assert query == 'iran' and mode == 'hybrid' and top_k == 20
        assert sources is None            # 没选来源时按 mode 回落
        return result
    monkeypatch.setattr(retrieval, 'search', fake_search)
    body = client.post('/api/v1/intel-hub/map/search',
                       json={'query': 'iran', 'mode': 'hybrid', 'top_k': 20}).json()
    assert body['scope'] == 'search'
    assert body['query'] == 'iran' and body['mode'] == 'hybrid'
    points = {p['country']: p for p in body['points']}
    assert '伊朗' in points
    assert body['provider_statuses'] == result['provider_statuses']
    assert body['status'] == 'success'


def test_map_search_accepts_multiple_sources(client, monkeypatch):
    seen = {}

    def fake_search(project_id, query, mode, top_k, sources=None):
        seen['sources'] = sources
        return {'results': [], 'provider_statuses': [], 'status': 'success'}
    monkeypatch.setattr(retrieval, 'search', fake_search)
    body = client.post('/api/v1/intel-hub/map/search',
                       json={'query': 'iran', 'sources': ['external_kb', 'deepseek_web']}).json()
    assert seen['sources'] == ['deepseek_web', 'external_kb']
    assert body['sources'] == ['deepseek_web', 'external_kb']
