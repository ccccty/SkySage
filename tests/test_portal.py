import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import core, crawler_storage, main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "platform.sqlite3")
    monkeypatch.setattr(core, "RUNTIME", tmp_path)
    core.init()
    return TestClient(main.app)


def test_intelligence_filters_copy_and_provenance(client):
    project = client.post("/api/v1/projects", json={"name": "独立项目"}).json()["id"]
    item = core.store_document(
        "prj_default", "法国遥感政策", "公开资料提到法国遥感议题及卫星项目。",
        "https://example.org/remote-sensing", "webpage",
        {"topic": "遥感", "source": "科研机构", "acquired_at": core.now()},
    )
    other = core.store_document(
        "prj_default", "研究政策", "遥感法国的新闻只出现在正文。",
        "https://example.org/other", "webpage",
    )
    endpoint = "/api/v1/portal/intelligence"
    params = {"project_id": "prj_default", "q": "法国遥感", "exact": "true",
              "topic": "遥感", "region": "法国", "fields": "title", "sort": "relevance"}
    result = client.get(endpoint, params=params).json()
    assert [entry["id"] for entry in result["items"]] == [item["document_id"]]
    assert result["facets"]["source"] == [{"name": "科研机构", "count": 1}]
    assert client.get(endpoint, params={"project_id": project}).json()["total"] == 0
    combined = client.get(endpoint, params={"project_id": project, "scope": "all"}).json()
    assert {entry["id"] for entry in combined["items"]} == {item["document_id"], other["document_id"]}

    detail = endpoint + "/" + item["document_id"]
    assert client.get(detail, params={"project_id": project}).status_code == 404
    copied = client.post(detail + "/add", json={
        "source_project_id": "prj_default", "project_id": project,
    }).json()
    copy_detail = client.get(endpoint + "/" + copied["document_id"], params={"project_id": project}).json()
    assert copy_detail["origin"] == {"project_id": "prj_default", "document_id": item["document_id"]}
    newer = core.store_document(project, "更新", "当前项目已补充了新的正文。",
                                "https://example.org/remote-sensing", "webpage")
    repeated = client.post(detail + "/add", json={
        "source_project_id": "prj_default", "project_id": project,
    }).json()
    assert repeated == {**newer, "duplicate": True}


def test_intelligence_timeline_channel_mix_and_source_alias(client):
    """来源别名归一 + 近 14 日趋势 + 来源性质构成。"""
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    def seed(title, source, url):
        core.store_document("prj_default", title, "公开资料正文，介绍该项目最新进展与部署安排。", url,
                            "webpage", {"topic": "装备", "source": source, "published_at": stamp})
    seed("波兰防务网报道甲", "Defence24 (Polish)", "https://example.org/a")
    seed("波兰防务网报道乙", "defence24_pl", "https://example.org/b")
    seed("国防部公告", "美国国防部", "https://example.org/c")
    seed("社媒渠道转发", "telegram_mil", "https://example.org/d")
    endpoint = "/api/v1/portal/intelligence"
    body = client.get(endpoint, params={"project_id": "prj_default"}).json()
    sources = {row["name"]: row["count"] for row in body["facets"]["source"]}
    assert sources["Defence24 (Polish)"] == 2 and "defence24_pl" not in sources
    assert len(body["timeline"]) == 14 and body["timeline"][-1]["count"] == 4
    channels = {row["name"]: row for row in body["channel_mix"]}
    assert channels["official"]["count"] == 1 and channels["official"]["label"] == "官方机构"
    assert channels["social"]["count"] == 1
    assert channels["media"]["count"] == 2
    filtered = client.get(endpoint, params={"project_id": "prj_default",
                                           "source": "Defence24 (Polish)"}).json()
    assert filtered["total"] == 2
    item = client.get(endpoint, params={"project_id": "prj_default"}).json()["items"][0]
    assert item["source_name"]

def test_reports_publish_a_saved_revision_with_versioned_evidence(client):
    project = "prj_default"
    scope = {"project_id": project}
    document = core.store_document(project, "科研政策资料", "这是一份技术报告的公开摘录。", "https://example.org/research", "webpage")
    proof = client.post("/api/v1/evidence", json={**scope, "version_id": document["version_id"], "quote": "公开摘录"}).json()
    manuscript = client.post("/api/v1/manuscripts", json={**scope, "title": "遥感项目书", "kind": "proposal"}).json()
    editor = "/api/v1/manuscripts/" + manuscript["id"]
    reports = "/api/v1/portal/reports"
    report = reports + "/" + manuscript["id"]
    publication = "/api/v1/portal/publications/" + manuscript["id"]
    assert client.get(report, params=scope).status_code == 404
    assert client.put(publication, json={**scope, "revision": 1}).status_code == 422
    revision = client.patch(editor, json={"content": "# 依据\n\n公开摘录是本项目的政策依据。",
                                         "revision": 1, "evidence_ids": [proof["id"]]}).json()["revision"]
    assert client.put(publication, json={**scope, "revision": revision, "topic": "遥感"}).status_code == 200
    assert client.get(reports, params={**scope, "q": "政策依据"}).json()["total"] == 1

    client.patch(editor, json={"content": "仍在编辑的研究草稿", "revision": revision, "evidence_ids": []})
    published = client.get(report, params=scope).json()
    assert "仍在编辑" not in published["content"]
    assert published["evidence"][0]["version_id"] == document["version_id"]
    assert published["evidence"][0]["document_id"] == document["document_id"]
    assert client.get(report, params={**scope, "revision": 3}).status_code == 404
    assert client.put(publication, json={**scope, "revision": 3}).status_code == 200
    assert client.get(report, params=scope).json()["editions"][1]["revision"] == revision
    assert client.get(report, params={**scope, "revision": revision}).json()["content"] == published["content"]
    assert client.delete(publication, params=scope).status_code == 200
    assert client.get(report, params={**scope, "revision": revision}).status_code == 404


def test_crawler_migration_and_catalog_import_share_platform_database(client, tmp_path):
    legacy = tmp_path / "legacy.sqlite3"
    crawler_storage.sourcing_db.init_db(legacy)
    with sqlite3.connect(legacy) as connection:
        connection.execute(
            """INSERT INTO items(item_id,platform,title,"desc",url,first_seen,last_seen)
               VALUES('a','defense_news','遥感政策','研究机构宣布将公开遥感项目技术资料，并说明后续公布时间。','https://example.org/item','2026-01-01','2026-01-02')"""
        )
        connection.execute(
            "INSERT INTO raw_payloads(platform,kind,path,bytes,captured_at) VALUES('defense_news','html','archive',10,'2026-01-01')"
        )

    crawler_storage.migrate(core.DB, legacy)
    crawler_storage.migrate(core.DB, legacy)
    assert core.one("SELECT count(*) AS n FROM items")["n"] == 1
    assert core.one("SELECT count(*) AS n FROM raw_payloads")["n"] == 1
    scope = {"project_id": "prj_default"}
    path = "/api/v1/data-catalog"
    before = client.get(path, params={**scope, "kind": "crawler", "q": "遥感"}).json()
    assert before["crawler_ready"] and before["total"] == 1
    assert before["items"][0]["id"] == "a"
    record = {"platform": "defense_news", "item_id": "a"}
    assert client.get(path + "/crawler", params=record).json()["importable"]
    imported = client.post(path + "/crawler/import", json={**scope, **record})
    assert imported.status_code == 200
    items = client.get("/api/v1/portal/intelligence", params=scope).json()["items"]
    assert items[0]["id"] == imported.json()["document_id"]
    assert client.get(path, params=scope).json()["counts"]["documents"] == 1


def test_portal_datasets_expose_generated_versions_with_middle_frame_previews(client, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "FILES", tmp_path / "files")
    products = core.FILES / "job_demo" / "1" / "products"
    for folder, name in (("preview", "000002.png"), ("optical", "000002.png"),
                         ("ir_lwir", "000002.png"), ("radar", "000002.png")):
        (products / "images" / folder).mkdir(parents=True, exist_ok=True)
        (products / "images" / folder / name).write_bytes(b"png")
    for job_id in ("job_demo", "job_preview"):
        core.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (job_id, "prj_default", "simulate", "SUCCEEDED", core.dump({}), core.dump({}),
                      None, 100, "执行完成", 1, job_id + "_key", job_id + "_hash", core.now(), core.now()))
    metadata = {"scene": "sk3_high_air2air.json", "frames": 5, "modalities": ["optical", "ir", "radar"],
                "seed": 7, "bytes": 2048, "file_count": 4, "output_path": str(products),
                "quality": {"passed": True}}
    core.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?,?)",
                 ("ds_demo", "prj_default", "job_demo", "空空三模态", "GENERATED",
                  core.dump(metadata), core.now()))
    core.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?,?)",
                 ("ds_preview", "prj_default", "job_preview", "预览", "PREVIEWED",
                  core.dump({**metadata, "preview": True}), core.now()))

    result = client.get("/api/v1/portal/datasets", params={"project_id": "prj_default"}).json()
    assert [item["id"] for item in result["items"]] == ["ds_demo"]
    entry = result["items"][0]
    assert entry["frames"] == 5 and entry["seed"] == 7 and entry["quality_passed"] is True
    assert [mode["label"] for mode in entry["modalities"]] == ["可见光", "红外", "雷达"]
    assert [preview["label"] for preview in entry["previews"]] == ["合成预览", "可见光", "红外", "雷达"]
    assert entry["previews"][0]["url"].endswith(
        "/api/v1/simulation-native/prj_default/img/job_demo/images/preview/000002.png")
    assert entry["download_url"] == ""
    assert client.get("/api/v1/portal/datasets",
                      params={"project_id": "prj_default", "limit": 1}).json()["items"][0]["id"] == "ds_demo"

def test_portal_dataset_detail_browses_tracks_and_conditions(client, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "FILES", tmp_path / "files")
    work = core.FILES / "job_browse" / "1"
    products = work / "products"
    for folder in ("preview", "optical", "ir_lwir", "radar"):
        (products / "images" / folder).mkdir(parents=True, exist_ok=True)
        for index in (0, 1, 2):
            (products / "images" / folder / ("%06d.png" % index)).write_bytes(b"png")
    for folder in ("optical", "ir_lwir", "radar"):
        (products / "labels" / folder).mkdir(parents=True, exist_ok=True)
    (products / "labels" / "optical" / "000000.json").write_text(
        core.dump({"boxes": {"uav": {"x0": 1, "y0": 2, "x1": 3, "y1": 4}}}), "utf-8")
    (products / "labels" / "ir_lwir" / "000000.json").write_text(
        core.dump({"range_m": 7500.0, "target_px": 24.5}), "utf-8")
    (products / "labels" / "radar" / "000000.json").write_text(
        core.dump({"num_points": 2, "clutter_count": 0,
                   "targets": [{"snr_db": 21.5, "detected": True}], "boxes_rd": {"uav": {}}}), "utf-8")
    (products / "meta.json").write_text(
        core.dump({"weather": [{"name": "clear", "cloud_cover": 0.05,
                                "visibility_m": 20000.0, "rain_mmh": 0.0, "sun_elev_deg": 55.0}]}), "utf-8")
    (work / "config.resolved.json").write_text(core.dump({
        "frames": {"n": 3, "dt": 0.05}, "interference": {"enabled": False, "events": []},
        "ir": {"bands": ["mwir", "lwir"]},
        "sensors": {"radar": {"band": "Ku"}, "optical": {"fov_deg": 2.2, "width": 768, "height": 576}},
    }), "utf-8")
    metadata = {"scene": "sk3_high_air2air.json", "frames": 3, "modalities": ["optical", "ir", "radar"],
                "seed": 11, "bytes": 4096, "file_count": 12, "output_path": str(products),
                "quality": {"passed": True, "image_counts": {"optical": 3}}}
    core.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 ("job_browse", "prj_default", "simulate", "SUCCEEDED", core.dump({}), core.dump({}),
                  None, 100, "执行完成", 1, "job_browse_key", "job_browse_hash", core.now(), core.now()))
    core.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?,?)",
                 ("ds_browse", "prj_default", "job_browse", "空空浏览", "GENERATED",
                  core.dump(metadata), core.now()))

    detail = client.get("/api/v1/portal/datasets/ds_browse", params={"project_id": "prj_default"}).json()
    assert detail["frames"] == 3 and detail["fps"] == 20.0 and detail["seed"] == 11
    assert detail["weather"]["label"] == "晴" and detail["interference"] == {
        "enabled": False, "label": "无干扰", "events": 0}
    assert detail["sensors"]["radar_band"] == "Ku"
    keys = [track["key"] for track in detail["tracks"]]
    assert keys == ["preview", "optical", "ir_lwir", "radar"]
    optical = next(track for track in detail["tracks"] if track["key"] == "optical")
    assert optical["frames"] == [0, 1, 2] and optical["boxes"] == [1, 0, 0]
    assert detail["frame_facts"][0] == {"frame": 0, "range_m": 7500.0, "target_px": 24.5,
                                        "points": 2, "clutter": 0, "snr_db": 21.5, "detected": True}
    assert detail["download_url"] == ""
    other = client.post("/api/v1/projects", json={"name": "对照项目"}).json()["id"]
    assert client.get("/api/v1/portal/datasets/ds_browse",
                      params={"project_id": other}).status_code == 404
