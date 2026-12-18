import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import core, main, weapon_autogen, weapons

WEAPON_DDL = """
CREATE TABLE IF NOT EXISTS weapon_taxonomy(code TEXT PRIMARY KEY, name TEXT NOT NULL, level INTEGER NOT NULL, parent TEXT, path TEXT, docs_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS weapon_parts(id TEXT PRIMARY KEY, model_id TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, level1 TEXT, level2 TEXT, docs_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS weapon_docs(id TEXT PRIMARY KEY, title TEXT, doi TEXT, category TEXT, equip TEXT, platform TEXT, country TEXT, year INTEGER, lang TEXT, abstract TEXT, chars INTEGER, outlet TEXT, meta TEXT);
CREATE TABLE IF NOT EXISTS weapon_doc_models(doc_id TEXT NOT NULL, model_id TEXT NOT NULL, PRIMARY KEY(doc_id, model_id));
CREATE TABLE IF NOT EXISTS weapon_news(id TEXT PRIMARY KEY, title TEXT, url TEXT, source TEXT, published_at TEXT, summary TEXT, category TEXT, lang TEXT, meta TEXT);
CREATE TABLE IF NOT EXISTS weapon_params(id TEXT PRIMARY KEY, model_id TEXT NOT NULL, name TEXT NOT NULL, value TEXT, unit TEXT, source_doc TEXT, confidence REAL DEFAULT 0, meta TEXT);
CREATE TABLE IF NOT EXISTS weapon_pages(url TEXT PRIMARY KEY, kind TEXT, title TEXT, genre TEXT, category TEXT, equip TEXT, range_band TEXT, platform TEXT, topic TEXT, region TEXT, body_kind TEXT, excerpt TEXT, fetched_ts INTEGER, meta TEXT);
CREATE TABLE IF NOT EXISTS weapon_part_params(id TEXT PRIMARY KEY, model_id TEXT NOT NULL, part_key TEXT, name TEXT NOT NULL, value TEXT, unit TEXT, source_type TEXT, source_ref TEXT, confidence REAL, meta TEXT);
"""



@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'platform.sqlite3')
    monkeypatch.setattr(core, 'RUNTIME', tmp_path)
    core.init()
    weapon_autogen.init()
    with core.connect() as connection:
        connection.executescript(WEAPON_DDL)
    model_dir = tmp_path / 'models'
    model_dir.mkdir()
    monkeypatch.setattr(weapons, 'MODEL_DIR', model_dir)
    return TestClient(main.app), model_dir


def add_model(model_id, info):
    meta = {'model3d': info}
    core.execute(
        'INSERT INTO weapon_models (id,name,alias,category,country,docs_count,parts_count,meta,'
        'created_at,params,category_level,source_level,source_url,service_year,origin,summary,model_key) '
        "VALUES (?,?,?,?,?,0,0,?,?,NULL,'other','low',NULL,NULL,NULL,NULL,?)",
        (model_id, 'ZTZ-99A 主战坦克', 'ZTZ-99A', '主战坦克', '中国', core.dump(meta),
         core.now(), 'cn_tank_ztz99a'))


def test_model_file_is_served_only_from_model_dir(client):
    http, model_dir = client
    (model_dir / 'cn_tank_ztz99a.glb').write_bytes(b'glTF-test-bytes')
    add_model('wm_test', {'file': 'cn_tank_ztz99a.glb', 'author': 'EXcalibur117',
                          'license': 'Free Standard', 'source_url': 'https://sketchfab.com/x'})
    detail = http.get('/api/v1/weapons/wm_test').json()
    assert detail['model_url'] == '/api/v1/weapons/wm_test/model'
    assert detail['model3d']['author'] == 'EXcalibur117'
    response = http.get(detail['model_url'])
    assert response.status_code == 200
    assert response.content == b'glTF-test-bytes'
    assert response.headers['content-type'] == 'model/gltf-binary'


def test_model_file_rejects_traversal_and_missing(client):
    http, model_dir = client
    (model_dir.parent / 'outside.glb').write_bytes(b'nope')
    add_model('wm_bad', {'file': '../outside.glb'})
    assert http.get('/api/v1/weapons/wm_bad/model').status_code == 404
    add_model('wm_empty', {'file': ''})
    assert http.get('/api/v1/weapons/wm_empty/model').status_code == 404
    assert http.get('/api/v1/weapons/wm_missing/model').status_code == 404


def test_credit_list_includes_public_parameters(client):
    http, _model_dir = client
    add_model('wm_p', {'file': 'p.glb', 'author': 'A', 'license': 'CC Attribution'})
    core.execute('INSERT INTO weapon_params (id,model_id,name,value,unit,source_doc,confidence,meta) '
                 'VALUES (?,?,?,?,?,?,?,?)',
                 ('wp_1', 'wm_p', '长度', '7.6', 'm', 'https://en.wikipedia.org/wiki/X', 0.85, '{}'))
    data = http.get('/api/v1/weapons/model3d').json()
    entry = data['items'][0]
    assert entry['params'][0]['name'] == '长度'
    assert entry['params'][0]['value'] == '7.6' and entry['params'][0]['unit'] == 'm'


def test_credit_list_covers_every_model_with_file(client):
    http, _model_dir = client
    add_model('wm_a', {'file': 'a.glb', 'author': 'A', 'license': 'CC Attribution'})
    add_model('wm_b', {'file': 'b.glb', 'author': 'B', 'license': 'Free Standard'})
    core.execute("UPDATE weapon_models SET model_key='' WHERE id='wm_b'")
    data = http.get('/api/v1/weapons/model3d').json()
    assert data['total'] == 1
    entry = data['items'][0]
    assert entry['id'] == 'wm_a' and entry['author'] == 'A'
    assert entry['model_url'].endswith('/api/v1/weapons/wm_a/model')
