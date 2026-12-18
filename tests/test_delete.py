"""任务/交付包删除的级联行为测试：临时 runtime，不碰真实数据。"""
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import core, deliveries, jobs, main, purge


@pytest.fixture()
def client(tmp_path, monkeypatch):
    for module in (core, jobs, main):
        monkeypatch.setattr(module, "RUNTIME", tmp_path)
        monkeypatch.setattr(module, "FILES", tmp_path / "files")
    monkeypatch.setattr(core, "DB", tmp_path / "platform.db")
    (tmp_path / "files").mkdir()
    for name in ("TQ_MODEL_API_KEY", "DEEPSEEK_API_KEY", "TQ_LOCAL_API_KEY", "TQ_KB_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    core.init()
    return TestClient(main.app)


def make_job(project_id="prj_default", kind="export", status="SUCCEEDED", payload=None, result=None):
    ident = core.uid("job")
    now = core.now()
    core.execute(
        "INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (ident, project_id, kind, status, core.dump(payload or {}), core.dump(result or {}),
         None, 100 if status == "SUCCEEDED" else 0, "完成", 1, None, "hash", now, now),
    )
    return ident


def make_artifact(project_id, job_id, name, kind, path, size=None):
    ident = core.uid("art")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(b"payload")
    core.execute(
        "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?)",
        (ident, project_id, job_id, name, kind, str(path), core.file_hash(path),
         size if size is not None else path.stat().st_size, "{}", core.now()),
    )
    return ident


def test_delete_job_cascades_records_and_files(client, tmp_path):
    job_id = make_job()
    bundle = tmp_path / "files" / job_id / "bundle.zip"
    artifact = make_artifact("prj_default", job_id, "交付包.zip", "bundle", bundle)
    job_dir = tmp_path / "files" / job_id
    core.execute("INSERT INTO job_logs(job_id,message,created_at) VALUES(?,?,?)", (job_id, "日志", core.now()))
    manuscript = client.post("/api/v1/manuscripts",
                             json={"project_id": "prj_default", "kind": "proposal", "title": "流程稿"}).json()
    core.execute(
        "INSERT INTO workflow_outputs(job_id,stage,manuscript_id,base_revision,content,metadata,artifact_id,created_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (job_id, "assemble", manuscript["id"], 1, "正文", "{}", "art_placeholder", core.now()),
    )
    core.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?,?)",
                 (core.uid("ds"), "prj_default", job_id, "数据集", "PREVIEWED", "{}", core.now()))

    r = client.delete(f"/api/v1/jobs/{job_id}?project_id=prj_default")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deleted"] is True
    assert body["artifacts"] == 1 and body["datasets"] == 1
    assert core.one("SELECT id FROM jobs WHERE id=?", (job_id,)) is None
    assert core.rows("SELECT seq FROM job_logs WHERE job_id=?", (job_id,)) == []
    assert core.rows("SELECT * FROM artifacts WHERE id=?", (artifact,)) == []
    assert core.rows("SELECT * FROM datasets WHERE job_id=?", (job_id,)) == []
    assert core.rows("SELECT * FROM workflow_outputs WHERE job_id=?", (job_id,)) == []
    assert not bundle.exists()
    assert not job_dir.exists()


def test_running_job_cannot_be_deleted(client):
    job_id = make_job(status="RUNNING")
    r = client.delete(f"/api/v1/jobs/{job_id}?project_id=prj_default")
    assert r.status_code == 409
    assert core.one("SELECT id FROM jobs WHERE id=?", (job_id,)) is not None


def test_job_delete_is_scoped_to_project(client):
    job_id = make_job()
    other = client.post("/api/v1/projects", json={"name": "另一个项目"}).json()
    r = client.delete(f"/api/v1/jobs/{job_id}?project_id={other['id']}")
    assert r.status_code == 404
    assert core.one("SELECT id FROM jobs WHERE id=?", (job_id,)) is not None


def _write_bundle(path, members=("正文.docx", "正文.pdf")):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name in members:
            archive.writestr(name, b"content")


def test_delete_delivery_removes_bundle_but_keeps_job(client, tmp_path):
    manuscript = client.post("/api/v1/manuscripts",
                             json={"project_id": "prj_default", "kind": "proposal", "title": "测试项目书"}).json()
    job_id = make_job(payload={"manuscript_id": manuscript["id"], "revision": 1})
    bundle = tmp_path / "files" / job_id / "交付包.zip"
    _write_bundle(bundle)
    make_artifact("prj_default", job_id, "交付包.zip", "bundle", bundle)

    listing = client.get("/api/v1/deliveries?project_id=prj_default").json()
    assert len(listing) == 1
    delivery_id = listing[0]["id"]

    r = client.delete(f"/api/v1/deliveries/{delivery_id}?project_id=prj_default")
    assert r.status_code == 200, r.text
    assert r.json()["artifacts"] == 1
    assert client.get("/api/v1/deliveries?project_id=prj_default").json() == []
    assert not bundle.exists()
    assert core.one("SELECT id FROM jobs WHERE id=?", (job_id,)) is not None


def test_delete_dataset_delivery_removes_dataset_row(client, tmp_path):
    job_id = make_job(kind="simulate")
    bundle = tmp_path / "files" / job_id / "dataset.zip"
    _write_bundle(bundle, members=("images/frame.png", "meta/scene.json"))
    artifact = make_artifact("prj_default", job_id, "数据集.zip", "dataset_bundle", bundle)
    core.execute("INSERT INTO datasets VALUES(?,?,?,?,?,?,?)",
                 ("ds_1", "prj_default", job_id, "合成数据集", "PREVIEWED", "{}", core.now()))

    listing = client.get("/api/v1/deliveries?project_id=prj_default").json()
    assert len(listing) == 1 and listing[0]["kind"] == "dataset"
    r = client.delete(f"/api/v1/deliveries/{listing[0]['id']}?project_id=prj_default")
    assert r.status_code == 200, r.text
    assert core.one("SELECT id FROM datasets WHERE id='ds_1'") is None
    assert core.one("SELECT id FROM artifacts WHERE id=?", (artifact,)) is None


def test_missing_delivery_returns_404(client):
    r = client.delete("/api/v1/deliveries/delivery_nope?project_id=prj_default")
    assert r.status_code == 404


def test_artifact_path_outside_runtime_is_ignored(tmp_path, monkeypatch):
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me", encoding="utf-8")
    monkeypatch.setattr(purge.core, "RUNTIME", tmp_path / "runtime")
    assert purge.artifact_path({"path": str(outside)}) is None
