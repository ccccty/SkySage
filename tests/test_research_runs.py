import io
import zipfile

from backend import core, jobs, model_gateway, portfolio, research_runs, retrieval
from test_platform import client, run_job


def test_real_writing_inputs_and_exact_source_locations(client, monkeypatch):
    refs = [
        core.store_document("prj_default", "在线原文", "遥感配准使用同一时刻的公开影像记录。",
                            "https://example.org/deepseek", "webpage", {"parser":"deepseek_fetch"}),
        core.store_document("prj_default", "爬虫摘要", "遥感数据依据公开页面中的区域标注。",
                            "https://example.org/crawler", "rss"),
        core.store_document("prj_default", "项目资料", "遥感实验过程记录可提供准确的采集条件。"),
    ]
    monkeypatch.setattr(retrieval, "remote_search", lambda query, limit: [
        {"title":"摘要线索","url":"https://example.org/lead","snippet":"仅供定位公开资料"}
    ])
    prompts = []
    def chat(messages):
        prompts.extend(messages)
        return "## 材料核对\n已核对所选版本。", {"mode":"test"}
    monkeypatch.setattr(model_gateway, "chat", chat)
    manuscript = client.post("/api/v1/manuscripts", json={
        "project_id":"prj_default","kind":"paper","title":"遥感配准",
    }).json()
    run = client.post(f"/api/v1/manuscripts/{manuscript['id']}/workflow", json={
        "revision":1,"stage":"intake","document_ids":[row["document_id"] for row in refs],
        "online_query":"遥感配准公开数据",
    }).json()
    completed = run_job(run["id"])
    assert completed["status"] == "SUCCEEDED", completed["error"]
    endpoint = f"/api/v1/research-runs/{run['id']}"
    detail = client.get(endpoint, params={"project_id":"prj_default"}).json()
    assert detail["kind"]=="paper" and detail["title"]=="遥感配准"
    assert detail["events"][0]["node"]=="dsh" and detail["events"][0]["state"]=="running"
    assert any(e["data"].get("metrics",{}).get("search_leads")==1 for e in detail["events"])
    extracted = next(e for e in detail["events"] if e["node"]=="extract" and e["state"]=="done")
    assert extracted["data"]["metrics"]["evidence_count"]==3
    assert {row["source"] for row in extracted["data"]["evidence"]}=={"dsh","crawler","knowledge"}
    for sample in extracted["data"]["evidence"]:
        version = core.one("SELECT content FROM document_versions WHERE id=?", (sample["version_id"],))
        assert sample["excerpt"] in version["content"] and sample["location"].startswith("字符 1–")
    assert "不得作为事实证据" in prompts[0]["content"]
    other = client.post("/api/v1/projects",json={"name":"隔离项目"}).json()
    assert client.get(endpoint,params={"project_id":other["id"]}).status_code==404
    assert client.get("/api/v1/research-runs",params={"project_id":other["id"]}).json()==[]


def test_event_for_old_attempt_cannot_update_current_view(client):
    run = jobs.submit("prj_default","simulate",{"name":"合成","frames":8,"modalities":["optical","lidar"]})
    core.execute("UPDATE jobs SET attempt=1,status='RUNNING' WHERE id=?", (run["id"],))
    research_runs.record({**run,"attempt":1},"optical","running","写帧回执",metrics={"frames":3})
    core.execute("UPDATE jobs SET attempt=2,status='RUNNING' WHERE id=?", (run["id"],))
    research_runs.record({**run,"attempt":1},"optical","done","迟到旧回执",metrics={"frames":8})
    research_runs.record({**run,"attempt":2},"lidar","running","新写帧回执",metrics={"frames":1})
    detail = client.get(f"/api/v1/research-runs/{run['id']}",params={"project_id":"prj_default"}).json()
    assert detail["attempt"]==2 and len(detail["events"])==1
    assert detail["events"][0]["data"]["metrics"]["frames"]==1


def test_archive_download_excludes_intermediates(client, monkeypatch, tmp_path):
    root = tmp_path/"成果库"
    root.mkdir()
    files = []
    for index, name in enumerate(["成稿.docx", "配图/图.png", "图源/流程.drawio", "work/测试.pdf", "正文.md", "质量检查.json"]):
        path = root/name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(name.encode())
        files.append({"id":str(index),"relative":name,"snapshot":name,"ext":path.suffix,"sha256":core.file_hash(path),"size":path.stat().st_size})
    monkeypatch.setattr(core,"ROOT",tmp_path)
    monkeypatch.setattr(portfolio,"catalog",lambda: {"items":[{"id":"pf_sample","kind":"paper","title":"归档论文","files":files,"covers":[],"main_file":"4"}]})
    listed = client.get("/api/v1/portfolio/deliverables").json()["items"][0]
    assert listed["file_count"]==3 and listed["main_file"]=="0"
    response = client.get("/api/v1/portfolio/pf_sample/package")
    assert response.status_code==200
    with zipfile.ZipFile(io.BytesIO(response.content)) as package:
        assert set(package.namelist())=={"成稿.docx","配图/图.png","图源/流程.drawio"}
    assert (root/"正文.md").exists()
