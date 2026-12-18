"""太空专题研判后端测试：只挂 space_research.router，用临时 runtime 造 23 条资料。

与 tests/test_intel_library.py 的 client fixture 同构：core 指向 tmp_path 的临时 runtime，
不联网、不依赖 8700。模型一律不真调：未配置 Key 时走 evidence_only，需要 model 分支的
用例用 monkeypatch 替换 model_gateway.chat。
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from backend import core, model_gateway, space_research

PROJECT = 'prj_default'


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'RUNTIME', tmp_path)
    monkeypatch.setattr(core, 'FILES', tmp_path / 'files')
    monkeypatch.setattr(core, 'DB', tmp_path / 'platform.db')
    (tmp_path / 'files').mkdir()
    for name in ['TQ_MODEL_API_KEY', 'DEEPSEEK_API_KEY', 'TQ_LOCAL_API_KEY', 'TQ_KB_API_KEY']:
        monkeypatch.delenv(name, raising=False)
    core.init()
    app = FastAPI()
    app.include_router(space_research.router, prefix='/api/v1')

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({'error': {'code': 'invalid_request', 'message': str(exc)}},
                            status_code=422)

    return TestClient(app)


def _stamp(delta):
    return (datetime.now(timezone.utc) + delta).isoformat(timespec='seconds')


def _add(title, body, published=None, meta=None, kind='intel', source='Defense News'):
    metadata = {'source': source, 'published_at': published or _stamp(timedelta(days=-3))}
    metadata.update(meta or {})
    return core.store_document(PROJECT, title, title + '\n' + body, kind=kind,
                               url='https://example.org/' + core.uid('u'),
                               metadata=metadata)['document_id']


@pytest.fixture()
def library(client):
    """23 条资料：太空专题稿、边界稿、非太空稿、旧稿、text 稿各就位。

    published_at 一律相对当前时刻，避免依赖系统日期；重访时间为 3 天前，落在 120 天窗口内。
    """
    ids = {}
    # ---- SP-T03 关键词命中三条
    ids['t03a'] = _add('在轨抵近侦察平台完成同步轨道带伴飞试验',
                       '抵近侦察；共轨；伴飞；交会接近；操作时段 6 小时',
                       _stamp(timedelta(days=-4)))
    ids['t03b'] = _add('GEO rendezvous proximity operations observed',
                       'proximity operations RPO close approach inspector satellite 复算',
                       _stamp(timedelta(days=-6)))
    ids['t03c'] = _add('共轨式反卫与轨道追击能力评估',
                       '共轨拦截；轨道追击；在轨机动；同步轨道带内保持',
                       _stamp(timedelta(days=-9)))
    # ---- SP-T03 只有节点标签、标题无词
    ids['t03tag'] = _add('例行轨道机动公报', '本期未披露平台细节。',
                         _stamp(timedelta(days=-2)),
                         {'space_domain': 'SSA', 'space_nodes': ['C3.1']})
    # ---- 旧稿：超出 SP-T03 的 120 天窗口
    ids['old'] = _add('共轨试验旧闻回顾', '共轨试验；轨道追击；历史复盘',
                      _stamp(timedelta(days=-400)))
    # ---- 边界稿一：只有宽泛词
    ids['boundary'] = _add('卫星电视接收机维护手册', '卫星；天线；高频头；安装角度',
                           _stamp(timedelta(days=-3)))
    # ---- 边界稿二：宽泛词＋边界词，只命中一个专指词（抗干扰）
    ids['veto'] = _add('机顶盒抗干扰改装笔记', '机顶盒；卫星电视；接收机；抗干扰；改造',
                       _stamp(timedelta(days=-5)))
    # ---- 太空通信专题稿
    ids['t04'] = _add('卫星通信上行干扰事件通报', '卫星通信；上行干扰；转发器；持续 40 分钟',
                      _stamp(timedelta(days=-7)))
    # ---- 政策域标签稿：只进 POL 节点专题，不进 SP-T03
    ids['pol'] = _add('太空政策白皮书摘要', '预算与编制调整；联盟协同；数据共享安排',
                      _stamp(timedelta(days=-8)),
                      {'space_domain': 'POL', 'space_nodes': ['G1.1', 'G4.1']})
    # ---- SP-T01 国家过滤：美国稿进、俄罗斯稿不进
    ids['us'] = _add('美国天基预警卫星完成在轨测试', '天基预警；导弹预警；跟踪层；在轨测试',
                     _stamp(timedelta(days=-10)), {'countries': ['美国']})
    ids['ru'] = _add('俄罗斯天基预警卫星计划', '天基预警；导弹预警；星座部署',
                     _stamp(timedelta(days=-11)))
    # ---- 其它专题各一条
    ids['t05'] = _add('GPS jamming reported over Baltic airspace',
                      'GPS jamming；navigation warfare；GNSS spoofing；航班改航',
                      _stamp(timedelta(days=-12)))
    ids['t07'] = _add('快速补网发射任务完成', '快速补网；应急发射；补星；发射准备时间',
                      _stamp(timedelta(days=-13)))
    ids['t08'] = _add('反卫试验产生大量空间碎片', '反卫试验；空间碎片；碎片云；可编目数量',
                      _stamp(timedelta(days=-14)))
    ids['t11a'] = _add('Starlink constellation expansion continues',
                       'megaconstellation；LEO constellation；satellite internet',
                       _stamp(timedelta(days=-15)))
    ids['t11b'] = _add('商业遥感公司获得军方合同', '商业遥感；合同授予；商业服务采购',
                       _stamp(timedelta(days=-16)))
    ids['t09'] = _add('太空态势共享协议签署', '太空数据共享；联盟协同；编目共享',
                      _stamp(timedelta(days=-17)), kind='rss')
    ids['t10'] = _add('美国太空军预算请求新增编制', '太空军；太空预算；人员编制；太空司令部',
                      _stamp(timedelta(days=-18)), {'countries': ['美国']})
    # ---- 非太空稿
    ids['n1'] = _add('导弹试射命中率提升', '试射；命中；射击精度；批次改进',
                     _stamp(timedelta(days=-3)))
    ids['n2'] = _add('无人机蜂群战术演练', '蜂群；编队；战术演练',
                     _stamp(timedelta(days=-4)))
    ids['n3'] = _add('坦克装甲改进方案', '装甲；防护；改进；样车',
                     _stamp(timedelta(days=-5)))
    ids['n4'] = _add('海军舰艇下水', '下水；舰艇；舾装',
                     _stamp(timedelta(days=-6)))
    # ---- text 稿：不属于 intel/rss，不应进入任何统计
    ids['text'] = _add('笔记：太空与卫星', '只是笔记，卫星。', kind='text')
    return ids


def _evidence(client, topic_id, **params):
    return client.get('/api/v1/space/topics/%s/evidence' % topic_id, params=params)


def test_topics_cover_twelve_with_questions_and_indicators(client):
    body = client.get('/api/v1/space/topics').json()
    topics = body['topics']
    assert [t['id'] for t in topics] == ['SP-T%02d' % index for index in range(1, 13)]
    for topic in topics:
        assert 3 <= len(topic['question']) <= 5
        assert 4 <= len(topic['indicators']) <= 6
        assert [s['title'] for s in topic['outline']] == ['判断', '事实', '分析', '影响', '观察点']
        assert topic['node_ids'] and topic['keywords_zh'] and topic['keywords_en']
        assert topic['window_days'] > 0


def test_taxonomy_endpoint_exposes_domains_and_nodes(client):
    body = client.get('/api/v1/space/taxonomy').json()
    codes = [row['code'] for row in body['domains']]
    assert codes[:5] == ['SSA', 'SPT', 'CSW', 'ENB', 'POL']
    for row in body['domains']:
        assert row['name'] and row['description']
    node = body['nodes'][0]
    for field in ('id', 'domain', 'level2', 'name', 'boundary', 'keywords_zh', 'keywords_en',
                  'systems', 'intel_types', 'confusions'):
        assert field in node


def test_evidence_keyword_path_excludes_boundary_and_old(client, library):
    body = _evidence(client, 'SP-T03').json()
    ids = [item['document_id'] for item in body['items']]
    assert ids == [library['t03tag'], library['t03a'], library['t03b'], library['t03c']]
    assert library['boundary'] not in ids                 # 只有宽泛词
    assert library['old'] not in ids                      # 超出 120 天窗口
    assert library['pol'] not in ids                      # POL 域标签且无 SP-T03 词
    assert library['veto'] not in ids
    assert body['topic']['id'] == 'SP-T03'
    first = body['items'][0]
    assert first['space_nodes'] == ['C3.1'] and first['basis'] == 'node'
    keyword_item = next(x for x in body['items'] if x['document_id'] == library['t03a'])
    assert keyword_item['basis'] == 'keyword' and keyword_item['matched_keywords']
    assert keyword_item['url'].startswith('https://example.org/')


def test_evidence_node_label_wins_over_missing_keywords(client, library):
    items = {item['document_id']: item for item in _evidence(client, 'SP-T03').json()['items']}
    tagged = items[library['t03tag']]
    assert tagged['basis'] == 'node' and tagged['matched_nodes'] == ['C3.1']
    assert tagged['matched_keywords'] == []


def test_evidence_country_filter_for_united_states_topic(client, library):
    ids = [item['document_id'] for item in _evidence(client, 'SP-T01').json()['items']]
    assert ids == [library['us']]
    assert library['ru'] not in ids                       # 国家过滤生效


def test_evidence_veto_blocks_single_keyword_with_boundary_words(client, library):
    ids = [item['document_id'] for item in _evidence(client, 'SP-T04').json()['items']]
    assert ids == [library['t04']]
    assert library['veto'] not in ids


def test_counts_structure_and_values(client, library):
    counts = _evidence(client, 'SP-T03').json()['counts']
    name = space_research._node_name
    assert counts['total'] == 4
    # 例行公报只带 C3.1 标签；另三条按节点词反推：S1.3 命中抵近侦察／proximity operations，
    # C1.2 命中共轨／共轨式反卫，C3.1 命中在轨机动／轨道追击。
    assert counts['by_node'] == {name('S1.3'): 2, name('C1.2'): 3, name('C3.1'): 3}
    assert sum(counts['by_month'].values()) == 4
    assert all(len(month) == 7 and month[4] == '-' for month in counts['by_month'])
    assert isinstance(counts['by_country'], dict)


def test_counts_pure_function_on_plain_items():
    items = [{'document_id': 'a', 'title': '美国卫星共轨', 'published': '2026-05-02T00:00:00+00:00',
              'space_nodes': ['S1.3', 'C3.1'], 'countries': ['美国']},
             {'document_id': 'b', 'title': '俄罗斯导航干扰', 'published': '2026-04-11T00:00:00+00:00',
              'space_nodes': [], 'countries': []}]
    counts = space_research._counts(items)
    assert counts['total'] == 2
    assert counts['by_node'] == {space_research._node_name('C3.1'): 1,
                                 space_research._node_name('S1.3'): 1}
    assert counts['by_month'] == {'2026-05': 1, '2026-04': 1}
    assert counts['by_country'] == {'美国': 1, '俄罗斯': 1}


def test_overview_totals_domains_nodes_sources(client, library):
    body = client.get('/api/v1/space/overview').json()
    assert body['totals']['documents'] == 23
    # 口径：概览只统计能定域的稿件——metadata 域标签、title+summary 的 tag() 结果，
    # 或落进专题证据口径的锚词稿三者之一；因此「卫星电视接收机维护手册」这类
    # 只有宽泛词、定不了域的稿子不计入 space_documents，但专题证据口径更宽（见下条用例）。
    assert body['totals']['space_documents'] == 12
    assert sum(row['count'] for row in body['domains']) == body['totals']['space_documents']
    assert [row['code'] for row in body['domains']][:5] == ['SSA', 'SPT', 'CSW', 'ENB', 'POL']
    assert sum(row['count'] for row in body['domains']) >= 1
    for row in body['domains']:
        assert 0.0 <= row['share'] <= 1.0
    assert body['sources']['total'] >= body['sources']['space_feeds'] >= 0
    topic = next(row for row in body['topics'] if row['id'] == 'SP-T03')
    assert topic['evidence_count'] == 4
    assert topic['node_ids'] == ['S1.3', 'C3.1', 'C1.2']
    assert body['nodes'] and all({'id', 'name', 'domain', 'domain_name', 'count'} <= set(row)
                                 for row in body['nodes'])


def test_overview_sources_zero_when_config_missing(client, library, monkeypatch, tmp_path):
    monkeypatch.setattr(core, 'ROOT', tmp_path)
    body = client.get('/api/v1/space/overview').json()
    assert body['sources'] == {'space_feeds': 0, 'total': 0}


def test_run_evidence_only_when_model_missing(client, library):
    response = client.post('/api/v1/space/topics/SP-T03/run', json={'project_id': PROJECT, 'publish': True})
    assert response.status_code == 200                      # 未配置模型不得变成 500
    body = response.json()
    assert body['status'] == 'evidence_only' and body['mode'] == 'evidence_only'
    assert body['evidence_count'] == 4 and body['manuscript_id']
    assert body['error']
    topic = space_research.TOPIC_INDEX['SP-T03']
    for section in topic['outline']:
        assert '### ' + section['title'] in body['body_preview']
    for indicator in topic['indicators']:
        assert indicator in body['body_preview']
    manuscript = core.decode(core.one('SELECT * FROM manuscripts WHERE id=?', (body['manuscript_id'],)))
    assert manuscript['kind'] == 'intelligence'
    assert manuscript['title'].endswith('太空态势研判')
    meta = manuscript['metadata']
    assert meta['topic_id'] == 'SP-T03' and meta['mode'] == 'evidence_only'
    assert meta['status'] == 'evidence_only'
    assert meta['evidence_ids'] == [library['t03tag'], library['t03a'], library['t03b'], library['t03c']]
    assert meta['source_document_ids'] == meta['evidence_ids']
    assert meta['space_domain'] == 'SSA' and meta['space_nodes'] == ['S1.3', 'C3.1', 'C1.2']
    assert meta['generated_at'] and meta['source_names']
    assert '证据卡' in manuscript['content'] and '待跟踪缺口' in manuscript['content']
    versions = core.rows('SELECT revision, content FROM manuscript_versions WHERE manuscript_id=?',
                         (body['manuscript_id'],))
    assert len(versions) == 1 and versions[0]['revision'] == 1
    assert versions[0]['content'] == manuscript['content']
    edition = core.one('SELECT topic, is_current FROM portal_report_editions WHERE manuscript_id=?',
                       (body['manuscript_id'],))
    assert edition['topic'] == '在轨抵近侦察与共轨对抗动向' and edition['is_current'] == 1


def test_run_without_publish_skips_portal(client, library):
    body = client.post('/api/v1/space/topics/SP-T03/run',
                       json={'project_id': PROJECT, 'publish': False}).json()
    assert body['mode'] == 'evidence_only'
    assert core.one('SELECT 1 FROM portal_report_editions WHERE manuscript_id=?',
                    (body['manuscript_id'],)) is None
    assert core.one('SELECT 1 FROM manuscripts WHERE id=?', (body['manuscript_id'],)) is not None


def test_run_insufficient_evidence_writes_nothing(client, library):
    before = core.one('SELECT COUNT(*) n FROM manuscripts')['n']
    body = client.post('/api/v1/space/topics/SP-T08/run', json={'project_id': PROJECT}).json()
    assert body['status'] == 'insufficient' and body['mode'] == 'evidence_only'
    assert body['manuscript_id'] is None and body['evidence_count'] == 1
    assert '补采建议' in body['body_preview']
    assert core.one('SELECT COUNT(*) n FROM manuscripts')['n'] == before


def test_run_model_path_marks_published(client, library, monkeypatch):
    body_text = '\n\n'.join(['## ' + section['title'] + '\n' + '研判文字。' * 40
                             for section in space_research.TOPIC_INDEX['SP-T03']['outline']])
    seen = {}

    def fake_chat(messages, max_tokens=6000):
        seen['system'] = messages[0]['content']
        seen['user'] = messages[1]['content']
        return body_text, {'model': 'test-model'}

    monkeypatch.setattr(model_gateway, 'chat', fake_chat)
    body = client.post('/api/v1/space/topics/SP-T03/run', json={'project_id': PROJECT}).json()
    assert body['status'] == 'published' and body['mode'] == 'model'
    assert len(body_text) >= 500
    assert body['body_preview'].startswith('## 判断')
    assert '媒体名称' in seen['system']               # 沿用 report_autogen 的正文规范
    assert '在轨抵近侦察与共轨对抗动向' in seen['user']
    meta = core.decode(core.one('SELECT metadata FROM manuscripts WHERE id=?',
                                (body['manuscript_id'],)))['metadata']
    assert meta['mode'] == 'model' and meta['model'] == 'test-model'
    assert meta['status'] == 'published'


def test_run_model_failure_falls_back_to_evidence_card(client, library, monkeypatch):
    def boom(messages, max_tokens=6000):
        raise ValueError('模型服务返回 HTTP 401，请检查地址、模型名、权限和额度')

    monkeypatch.setattr(model_gateway, 'chat', boom)
    body = client.post('/api/v1/space/topics/SP-T03/run', json={'project_id': PROJECT}).json()
    assert body['status'] == 'evidence_only' and body['mode'] == 'evidence_only'
    assert 'HTTP 401' in body['error']
    assert '### 观察点' in body['body_preview']


def test_unknown_topic_and_bad_params_return_422(client, library):
    assert _evidence(client, 'SP-T99').status_code == 422
    assert client.post('/api/v1/space/topics/SP-T99/run',
                       json={'project_id': PROJECT}).status_code == 422
    assert _evidence(client, 'SP-T03', limit=0).status_code == 422
    assert client.get('/api/v1/space/overview', params={'project_id': 'prj_missing'}).status_code == 422
