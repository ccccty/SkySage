import json
from pathlib import Path

import pytest

from backend import core, daily_cycle, report_autogen, weapon_autogen


@pytest.fixture()
def platform(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'platform.sqlite3')
    monkeypatch.setattr(core, 'RUNTIME', tmp_path)
    monkeypatch.setattr(core, 'FILES', tmp_path / 'files')
    (tmp_path / 'files').mkdir()
    core.init()
    return tmp_path


def test_cycle_config_defaults_clamp_and_persist(platform):
    state = daily_cycle.config()
    assert state['enabled'] is True
    assert state['collect_minutes'] == 10 and state['report_hours'] == 24
    assert state['force_crawl_minutes'] == 180
    updated = daily_cycle.save({'collect_minutes': 1, 'max_reports': 9, 'report_hours': 12})
    assert updated['collect_minutes'] == 5
    assert updated['max_reports'] == 3
    assert updated['report_hours'] == 12
    assert daily_cycle.config()['report_hours'] == 12
    payload = daily_cycle.payload()
    assert payload['next_collect_at'] and payload['next_report_at']


def test_due_window_uses_last_run(platform):
    assert daily_cycle._due(None, minutes=20) is True
    daily_cycle.save({})
    assert daily_cycle._due(daily_cycle._iso(daily_cycle._now()), minutes=20) is False


def test_collect_stage_imports_and_records(platform, monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {'items': 17}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, url, params=None):
            assert params == {'per': daily_cycle.COLLECT_PER}
            return FakeResponse()

    monkeypatch.setattr(daily_cycle.httpx, 'Client', FakeClient)
    monkeypatch.setattr(daily_cycle, 'ensure_crawler', lambda: {'ok': True, 'action': 'running'})
    monkeypatch.setattr(daily_cycle.intel_hub, 'intel_import',
                        lambda payload: {'imported': 12, 'skipped': 3, 'leads': 2})
    result = daily_cycle.run_collect()
    assert result['status'] == 'ok'
    assert '入库 12 条' in result['text']
    state = daily_cycle.config()
    assert state['last_collect_at']
    assert state['last_result']['stage'] == 'collect'
    assert (platform / daily_cycle.LOG_NAME).exists()


def test_report_candidates_group_by_weapon_country_and_topic():
    documents = [
        {'id': 'd1', 'title': 'S-400 在战场上暴露缺口', 'source': 'a', 'topic': '', 'published': '', 'summary': '', 'text': ''},
        {'id': 'd2', 'title': 'S-400 雷达视界受限', 'source': 'b', 'topic': '', 'published': '', 'summary': '', 'text': ''},
        {'id': 'd3', 'title': '乌克兰无人机袭击俄港口', 'source': 'c', 'topic': '', 'published': '', 'summary': '', 'text': ''},
        {'id': 'd4', 'title': '装备与武器系统观察', 'source': 'd', 'topic': '装备与武器系统', 'published': '', 'summary': '', 'text': ''},
    ]
    terms = {'s-400': 'S-400'}
    buckets = report_autogen.candidates(documents, terms)
    top = buckets[0]
    assert top['topic'] == 'S-400'
    assert len(top['documents']) == 2
    keys = {bucket['topic'] for bucket in buckets}
    assert '乌克兰' in keys
    assert '装备与武器系统' not in keys


def test_weapon_extraction_skips_duplicates_and_writes_params(platform, monkeypatch):
    weapon_autogen.init()
    with core.connect() as connection:
        connection.execute(
            'INSERT INTO weapon_models (id,name,alias,category,country,docs_count,parts_count,meta,'
            'created_at,params,category_level,source_level,source_url,service_year,origin,summary,model_key) '
            "VALUES ('wm_old','S-400','S-400','防空导弹','俄罗斯',1,0,'{}',?,NULL,'other','medium',NULL,NULL,NULL,NULL,NULL)",
            (core.now(),))
    monkeypatch.setattr(weapon_autogen, 'recent_documents', lambda *a, **k: [
        {'id': 'doc_a', 'title': 'S-400 新批次交付', 'url': 'https://example.org/a', 'source': 's', 'published': '', 'summary': '', 'text': ''},
        {'id': 'doc_b', 'title': '新型拦截弹亮相', 'url': 'https://example.org/b', 'source': 's', 'published': '', 'summary': '', 'text': ''},
    ])
    monkeypatch.setattr(weapon_autogen, '_ask', lambda batch, max_tokens=3000: [
        {'name': 'S-400', 'alias': 'S-400', 'category': '防空导弹', 'country': '俄罗斯',
         'summary': '重复型号', 'params': [], 'source_document_id': 'doc_a'},
        {'name': 'PAC-3 MSE', 'alias': 'PAC-3 MSE', 'category': '拦截弹', 'country': '美国',
         'summary': '洛马生产的增程拦截弹，材料称射程提高。', 'service_year': 2018,
         'params': [{'name': '射程', 'value': '35', 'unit': 'km', 'confidence': 0.5}],
         'source_document_id': 'doc_b'},
    ])
    stats = weapon_autogen.extract('prj_default', hours=24, limit=10)
    assert stats['created'] == 1 and stats['skipped'] == 1 and stats['params'] == 1
    row = core.one("SELECT * FROM weapon_models WHERE name='PAC-3 MSE'")
    assert row['category'] == '拦截弹' and row['source_level'] == 'low'
    assert row['source_url'] == 'https://example.org/b'
    param = core.one('SELECT * FROM weapon_params WHERE model_id=?', (row['id'],))
    assert param['value'] == '35' and param['confidence'] == 0.5
    assert 'doc_a' in (core.settings(True).get('auto_weapon_documents', {}).get('prj_default') or [])


def test_feed_catalog_stays_unique_and_http():
    path = Path('engines/sourcing/config/intel_feeds.json')
    if not path.exists():
        pytest.skip('信源清单不在当前目录')
    feeds = json.loads(path.read_text('utf-8'))['feeds']
    assert len(feeds) >= 670
    identifiers = [feed['id'] for feed in feeds]
    assert len(identifiers) == len(set(identifiers))
    for feed in feeds:
        assert feed['url'].startswith(('http://', 'https://'))
        assert feed.get('section')

def test_collect_skips_forced_crawl_when_recent(platform, monkeypatch):
    daily_cycle.save({'force_crawl_minutes': 60})
    daily_cycle._remember(last_crawl_at=daily_cycle._iso(daily_cycle._now()))
    calls = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            calls.append('client')

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, *args, **kwargs):
            raise AssertionError('不应触发全量抓取')

    monkeypatch.setattr(daily_cycle.httpx, 'Client', FakeClient)
    monkeypatch.setattr(daily_cycle, 'ensure_crawler', lambda: {'ok': True, 'action': 'running'})
    monkeypatch.setattr(daily_cycle.intel_hub, 'intel_import',
                        lambda payload: {'imported': 4, 'skipped': 0, 'leads': 0})
    result = daily_cycle.run_collect()
    assert result['forced'] is False
    assert calls == []
    assert '入库 4 条' in result['text']
