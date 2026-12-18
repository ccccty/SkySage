"""资料库视图后端测试：只挂 intel_hub.router，用临时 runtime 造 intel/rss/text 资料。

与 tests/test_platform.py 的 client fixture 同构：core 指向 tmp_path 的临时 runtime，
不联网、不依赖 8700。
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from backend import core, intel_hub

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

def _stamp(delta):
    return (datetime.now(timezone.utc) + delta).isoformat(timespec='seconds')

def _add_source(name, url):
    ident = core.uid('src')
    core.execute('INSERT INTO sources VALUES(?,?,?,?,?,?)',
                 (ident, PROJECT, name, url, 'rss', core.now()))
    return ident

def _add_intel(title, url, source, section, category, topic, cluster, published, summary=''):
    content = '\n'.join([title, summary or ('摘要：' + title), '原文链接：' + url,
                         '来源：' + source + ' · mastodon'])
    return core.store_document(PROJECT, title, content, url=url, kind='intel', metadata={
        'title': title, 'original_url': url, 'source': source, 'platform': 'mastodon',
        'section': section, 'category': category, 'topic': topic, 'cluster_id': cluster,
        'published_at': published, 'imported_at': core.now()})['document_id']

def _add_rss(title, url, source_id, published=None, summary=''):
    content = '\n'.join([title, summary or ('订阅摘要：' + title), '来源：RSS 订阅'])
    meta = {'source_id': source_id, 'imported_at': core.now()}
    if published is not None:
        meta['published_at'] = published
    return core.store_document(PROJECT, title, content, url=url, kind='rss', metadata=meta)['document_id']

@pytest.fixture()
def library(client):
    """3 条 intel（A/B/C，A 与 C 同簇）+ 2 条 rss（source_id 指向 sources）+ 1 条 text。

    时间一律相对当前时刻，避免依赖系统日期；A 的 published_at 就是现在，
    因此 stats.today 恒为 1（15 分钟前的条目在零点附近会跨日）。
    """
    src_one = _add_source('Defense RSS 频道', 'https://example.org/rss/feed1.xml')
    src_two = _add_source('Jane 智库 RSS', 'https://example.org/rss/feed2.xml')
    ids = {}
    ids['a'] = _add_intel('甲·导弹试射命中率 100%', 'https://example.org/intel/a',
                          'noelreports@mstdn.social', '实时态势', '军事领域', '装备与武器系统',
                          'cl-1', _stamp(timedelta(0)), '甲条摘要正文')
    ids['b'] = _add_intel('乙·预警机进展', 'https://example.org/intel/b',
                          'Defense News', '专题', '航空领域', '空中平台',
                          'cl-2', _stamp(timedelta(days=-6)), '乙条摘要正文')
    ids['c'] = _add_intel('丙·导弹试射后续', 'https://example.org/intel/c',
                          'Defense One', '实时态势', '军事领域', '装备与武器系统',
                          'cl-1', _stamp(timedelta(days=-2)), '丙条摘要正文')
    ids['r1'] = _add_rss('RSS 条目一', 'https://example.org/rss/1', src_one,
                         _stamp(timedelta(days=-2, hours=-12)))
    ids['r2'] = _add_rss('RSS 条目二', 'https://example.org/rss/2', src_two,
                         _stamp(timedelta(days=-5)))
    ids['text'] = core.store_document(PROJECT, '普通资料·导弹笔记', '导弹 100% 相关但不是情报',
                                      url='https://example.org/text/1', kind='text')['document_id']
    return ids

def _get(client, **params):
    return client.get('/api/v1/intel-hub/library', params=params).json()

def test_library_lists_intel_and_rss_with_facets_and_stats(client, library):
    body = _get(client)
    assert body['total'] == 5
    assert body['hours'] == 720 and body['limit'] == 120 and body['offset'] == 0
    ids = [x['id'] for x in body['items']]
    assert library['text'] not in ids                                # text 资料不进资料库
    assert ids == [library['a'], library['c'], library['r1'], library['r2'], library['b']]
    intel = body['items'][0]
    assert intel['kind'] == 'intel' and intel['section'] == '实时态势'
    assert intel['category'] == '军事领域' and intel['topic'] == '装备与武器系统'
    assert intel['source'] == 'noelreports@mstdn.social'
    assert intel['url'] == 'https://example.org/intel/a'
    assert intel['cluster_id'] == 'cl-1' and intel['chars'] > 0
    rss = next(x for x in body['items'] if x['id'] == library['r1'])
    assert rss['kind'] == 'rss' and rss['section'] == 'RSS 订阅'
    assert rss['category'] == '' and rss['topic'] == '' and rss['cluster_id'] == ''
    assert rss['source'] == 'Defense RSS 频道'                       # metadata.source_id → sources.name
    assert rss['url'] == 'https://example.org/rss/1'
    facets = body['facets']
    assert {x['name']: x['count'] for x in facets['sections']} == {
        '实时态势': 2, '专题': 1, 'RSS 订阅': 2}
    assert {x['name']: x['count'] for x in facets['categories']} == {'军事领域': 2, '航空领域': 1}
    assert {x['name']: x['count'] for x in facets['topics']} == {
        '装备与武器系统': 2, '空中平台': 1}
    sources = {x['name']: x['count'] for x in facets['sources']}
    assert sources == {'noelreports@mstdn.social': 1, 'Defense News': 1, 'Defense One': 1,
                       'Defense RSS 频道': 1, 'Jane 智库 RSS': 1}
    assert facets['sections'][0]['count'] == 2                        # 计数降序
    assert body['stats'] == {'documents': 5, 'intel': 3, 'rss': 2, 'today': 1,
                             'untranslated': 2, 'enriched': 0}
    assert json.loads(json.dumps(body)) == body                       # 纯 JSON 值，可直接序列化

def test_library_filters_combine(client, library):
    assert _get(client, section='专题')['total'] == 1
    assert _get(client, section='专题')['items'][0]['id'] == library['b']
    assert _get(client, category='军事领域')['total'] == 2
    assert _get(client, topic='空中平台')['total'] == 1
    body = _get(client, section='实时态势', category='军事领域', topic='装备与武器系统',
                source='noelreports')
    assert body['total'] == 1 and body['items'][0]['id'] == library['a']
    assert body['facets']['sections'] == [{'name': '实时态势', 'count': 1}]
    assert body['facets']['sources'] == [{'name': 'noelreports@mstdn.social', 'count': 1}]
    assert body['stats']['documents'] == 5                            # 统计卡不受分面过滤影响
    assert _get(client, kind='rss')['total'] == 2
    rss_body = _get(client, kind='rss')
    assert {x['kind'] for x in rss_body['items']} == {'rss'}
    assert rss_body['facets']['sections'] == [{'name': 'RSS 订阅', 'count': 2}]
    assert rss_body['facets']['categories'] == [] and rss_body['facets']['topics'] == []
    assert _get(client, source='Defense')['total'] == 3               # B/C/R1 三个信源名含 Defense
    assert _get(client, source='defense')['total'] == 3               # 大小写不敏感
    empty = _get(client, section='不存在的板块')
    assert empty['total'] == 0 and empty['items'] == [] and empty['facets']['sections'] == []

def test_library_hours_window_drives_stats(client, library):
    body = _get(client, hours=72)
    assert body['total'] == 3
    assert {x['id'] for x in body['items']} == {library['a'], library['c'], library['r1']}
    assert body['stats'] == {'documents': 3, 'intel': 2, 'rss': 1, 'today': 1,
                             'untranslated': 1, 'enriched': 0}
    wide = _get(client, hours=8760)
    assert wide['total'] == 5 and wide['stats']['documents'] == 5

def test_library_pagination_keeps_total_and_facets(client, library):
    first = _get(client, limit=2)
    assert first['total'] == 5 and len(first['items']) == 2
    assert [x['id'] for x in first['items']] == [library['a'], library['c']]
    second = _get(client, limit=2, offset=2)
    assert second['total'] == 5
    assert [x['id'] for x in second['items']] == [library['r1'], library['r2']]
    tail = _get(client, limit=2, offset=4)
    assert [x['id'] for x in tail['items']] == [library['b']]
    empty = _get(client, offset=99)
    assert empty['items'] == [] and empty['total'] == 5
    assert empty['facets'] == first['facets']                         # facets 在分页前全量统计

def test_library_snippet_drops_link_and_source_lines(client, library):
    body = _get(client, keyword='预测不存在的词')
    assert body['total'] == 0
    body = _get(client, keyword='甲·导弹试射')
    assert body['total'] == 1
    item = body['items'][0]
    assert '原文链接' not in item['snippet'] and '来源：' not in item['snippet']
    assert '甲条摘要正文' in item['snippet'] and item['snippet'].startswith('甲·导弹试射')
    assert len(item['snippet']) <= 260
    detail = client.get('/api/v1/intel-hub/library/item/' + item['id']).json()
    assert item['chars'] == len(detail['content'])                    # chars = 正文字符数

def test_library_snippet_truncates_long_content(client):
    long_summary = '很长的摘要' * 120
    url = 'https://example.org/intel/long'
    ident = core.store_document(PROJECT, '长摘要条目',
                                '\n'.join(['标题行', long_summary, '原文链接：' + url, '来源：某站']),
                                url=url, kind='intel', metadata={
                                    'title': '长摘要条目', 'original_url': url, 'source': '某站',
                                    'section': '实时态势', 'category': '军事领域',
                                    'topic': '装备与武器系统', 'published_at': _stamp(timedelta(0))}
                                )['document_id']
    body = _get(client, keyword='长摘要条目')
    assert body['total'] == 1 and body['items'][0]['id'] == ident
    snippet = body['items'][0]['snippet']
    assert len(snippet) == 260
    assert '原文链接' not in snippet and '来源：' not in snippet

def test_library_keyword_escapes_like_wildcards(client, library):
    def total(keyword):
        return _get(client, keyword=keyword)['total']
    assert total('导弹') == 2                  # A、C 命中；text 资料不在资料库范围内
    assert total('100%') == 1                  # % 按字面量
    assert total('%') == 1                     # 没有转义的话会匹配全部 5 条
    assert total('_') == 0                     # _ 按字面量，不是任意单字符
    assert total('预测不存在的关键词') == 0

def test_library_published_at_missing_falls_back_to_created_at(client):
    src = _add_source('无时间信源', 'https://example.org/rss/feed3.xml')
    ident = _add_rss('无发布时间条目', 'https://example.org/rss/3', src)
    created = core.one('SELECT created_at FROM documents WHERE id=?', (ident,))['created_at']
    body = _get(client, hours=1)
    assert body['total'] == 1 and body['items'][0]['id'] == ident
    assert body['items'][0]['published_at'] == created
    assert body['stats'] == {'documents': 1, 'intel': 0, 'rss': 1, 'today': 1,
                             'untranslated': 1, 'enriched': 0}

def test_library_trending_groups_clusters(client, library):
    body = client.get('/api/v1/intel-hub/library/trending').json()
    clusters = body['clusters']
    assert len(clusters) == 2
    top = clusters[0]
    assert top['cluster_id'] == 'cl-1' and top['count'] == 2
    assert top['title'] == '甲·导弹试射命中率 100%'                   # 组内最新一条的标题
    assert top['sources'] == ['noelreports@mstdn.social', 'Defense One']
    detail = _get(client, limit=1, keyword='甲·导弹试射')['items'][0]
    assert top['latest'] == detail['published_at']
    assert clusters[1]['cluster_id'] == 'cl-2' and clusters[1]['count'] == 1
    assert set(clusters[0]) == {'cluster_id', 'title', 'sources', 'count', 'latest'}
    single = client.get('/api/v1/intel-hub/library/trending', params={'limit': 1}).json()
    assert [x['cluster_id'] for x in single['clusters']] == ['cl-1']
    recent = client.get('/api/v1/intel-hub/library/trending', params={'hours': 1}).json()
    assert [x['cluster_id'] for x in recent['clusters']] == ['cl-1']
    assert recent['clusters'][0]['count'] == 1                        # 窗口只留最新那条

def test_library_item_detail_and_404(client, library):
    body = client.get('/api/v1/intel-hub/library/item/' + library['a']).json()
    assert set(body) == {'id', 'title', 'content', 'url', 'kind', 'source', 'section',
                         'category', 'topic', 'published_at', 'imported_at',
                         'version_id', 'project_id', 'title_zh', 'desc_zh',
                         'countries', 'models'}
    assert body['id'] == library['a'] and body['kind'] == 'intel'
    assert body['title'] == '甲·导弹试射命中率 100%'
    assert '原文链接：https://example.org/intel/a' in body['content']  # 详情保留原文行
    assert body['url'] == 'https://example.org/intel/a'
    assert body['source'] == 'noelreports@mstdn.social'
    assert body['section'] == '实时态势' and body['category'] == '军事领域'
    assert body['topic'] == '装备与武器系统'
    assert body['published_at'] and body['imported_at']
    rss = client.get('/api/v1/intel-hub/library/item/' + library['r1']).json()
    assert rss['kind'] == 'rss' and rss['section'] == 'RSS 订阅'
    assert rss['source'] == 'Defense RSS 频道'
    assert client.get('/api/v1/intel-hub/library/item/doc_missing').status_code == 404
    assert client.get('/api/v1/intel-hub/library/item/' + library['text']).status_code == 404

def test_library_rejects_bad_params(client, library):
    for params in ({'limit': 0}, {'limit': 501}, {'hours': 0}, {'hours': 8761}, {'offset': -1}):
        assert client.get('/api/v1/intel-hub/library', params=params).status_code == 422, params
    bad = client.get('/api/v1/intel-hub/library', params={'kind': 'video'})
    assert bad.status_code == 422 and 'kind' in bad.json()['error']['message']
    trending = client.get('/api/v1/intel-hub/library/trending', params={'limit': 0})
    assert trending.status_code == 422

def test_library_optional_project_filter(client):
    core.execute('INSERT INTO projects VALUES(?,?,?,?)', ('prj_other', '另一个项目', '', core.now()))
    url = 'https://example.org/other/1'
    core.store_document('prj_other', '他项目情报', '正文\n原文链接：' + url, url=url, kind='intel',
                        metadata={'title': '他项目情报', 'source': '他站', 'section': '实时态势',
                                  'category': '军事领域', 'topic': '装备与武器系统',
                                  'published_at': _stamp(timedelta(0))})
    other = _get(client, project_id='prj_other')
    assert other['total'] == 1 and other['stats']['documents'] == 1
    assert _get(client)['total'] == 1                                 # 不传 project_id 时跨项目
