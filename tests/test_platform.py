import hashlib
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend import core,jobs,main,model_gateway,retrieval

@pytest.fixture()
def client(tmp_path,monkeypatch):
    for module in [core,jobs,main]:
        monkeypatch.setattr(module,"RUNTIME",tmp_path)
        monkeypatch.setattr(module,"FILES",tmp_path/"files")
    monkeypatch.setattr(core,"DB",tmp_path/"platform.db")
    (tmp_path/"files").mkdir()
    for name in ["TQ_MODEL_API_KEY","DEEPSEEK_API_KEY","TQ_LOCAL_API_KEY","TQ_KB_API_KEY"]:monkeypatch.delenv(name,raising=False)
    core.init()
    return TestClient(main.app)

def run_job(ident):
    core.execute("UPDATE jobs SET status='RUNNING',attempt=attempt+1 WHERE id=?",(ident,))
    j=core.decode(core.one("SELECT * FROM jobs WHERE id=?",(ident,)))
    jobs.run_job(j)
    return core.decode(core.one("SELECT * FROM jobs WHERE id=?",(ident,)))

def test_document_versions_and_exact_evidence(client):
    a=core.store_document("prj_default","资料","可重复定位的原文。","https://example.org/a")
    b=core.store_document("prj_default","资料","更新后的正文。","https://example.org/a")
    assert a["document_id"]==b["document_id"] and a["version_id"]!=b["version_id"]
    c=core.store_document("prj_default","资料","更新后的正文。","https://example.org/a")
    assert c["duplicate"]
    ev=client.post('/api/v1/evidence',json={"project_id":"prj_default","version_id":a["version_id"],"quote":"定位的原文"})
    assert ev.status_code==201
    assert ev.json()["start_char"]==3
    bad=client.post('/api/v1/evidence',json={"project_id":"prj_default","version_id":a["version_id"],"quote":"虚构句子"})
    assert bad.status_code==422
    assert len(client.get('/api/v1/documents/'+a["document_id"]).json()["versions"])==2

def test_cross_project_evidence_and_manuscript_lock(client):
    other=client.post('/api/v1/projects',json={"name":"另一个项目"}).json()
    d=core.store_document(other["id"],"他项目","原文材料")
    assert client.post('/api/v1/evidence',json={"project_id":"prj_default","version_id":d["version_id"],"quote":"原文"}).status_code==422
    m=client.post('/api/v1/manuscripts',json={"project_id":"prj_default","kind":"proposal","title":"测试"}).json()
    edit={"revision":1,"content":"人工修改后的稿件","evidence_ids":[]}
    assert client.patch('/api/v1/manuscripts/'+m["id"],json=edit).status_code==200
    assert client.patch('/api/v1/manuscripts/'+m["id"],json=edit).status_code==409

def test_idempotent_task_submission(client):
    body={"project_id":"prj_default","url":"https://example.org/article"}
    a=client.post('/api/v1/collection-jobs',json=body,headers={"Idempotency-Key":"one"})
    b=client.post('/api/v1/collection-jobs',json=body,headers={"Idempotency-Key":"one"})
    assert a.status_code==202 and a.json()["id"]==b.json()["id"]
    body["url"]="https://example.org/different"
    assert client.post('/api/v1/collection-jobs',json=body,headers={"Idempotency-Key":"one"}).status_code==422

def test_kb_only_never_uses_web(client,monkeypatch):
    monkeypatch.setattr(retrieval,"remote_search",lambda *args:pytest.fail("Unexpected web call"))
    r=client.post('/api/v1/search',json={"project_id":"prj_default","query":"私有知识","mode":"kb_only"})
    assert r.status_code==409 and r.json()["status"]=="failed"
    r=client.post('/api/v1/search',json={"project_id":"prj_default","query":"资料","mode":"local_only"})
    assert r.status_code==200

def test_settings_encrypt_keys_and_keep_local_blank(client):
    r=client.put('/api/v1/settings',json={"llm_mode":"local","api_key":"test-not-a-real-key","model":"test","kb":{}})
    assert r.status_code==200
    assert r.json()["api_key_configured"] is True
    assert "test-not-a-real-key" not in r.text
    assert r.json()["local_model_base_url"]=='' and r.json()["local_model_name"]==''
    assert "test-not-a-real-key" not in (core.RUNTIME/'settings.json').read_text('utf-8')
    assert client.post('/api/v1/settings/test-model').status_code==409

def test_missing_model_waits_instead_of_fake_generation(client):
    m=client.post('/api/v1/manuscripts',json={"project_id":"prj_default","kind":"paper","title":"实验论文"}).json()
    j=client.post('/api/v1/manuscripts/'+m['id']+'/generate',json={"revision":1}).json()
    result=run_job(j['id'])
    assert result['status']=='WAITING_INPUT'
    assert core.one('SELECT revision FROM manuscripts WHERE id=?',(m['id'],))['revision']==1

def test_generation_conflict_preserves_manual_edit(client,monkeypatch):
    m=client.post('/api/v1/manuscripts',json={"project_id":"prj_default","kind":"paper","title":"版本冲突测试"}).json()
    j=client.post('/api/v1/manuscripts/'+m['id']+'/generate',json={"revision":1}).json()
    def mock_chat(*args,**kwargs):
        client.patch('/api/v1/manuscripts/'+m['id'],json={"revision":1,"content":"用户正在编辑的新内容"})
        return '模型候选草稿，仅用于自动化测试',{"mode":"test"}
    monkeypatch.setattr(jobs,'chat',mock_chat)
    result=run_job(j['id'])
    assert result['status']=='SUCCEEDED' and result['result']['conflict']
    assert core.one('SELECT content FROM manuscripts WHERE id=?',(m['id'],))['content']=='用户正在编辑的新内容'

def test_file_import_and_local_search(client):
    r=client.post('/api/v1/uploads?project_id=prj_default',files={'file':('sample.md','科研传感器标定资料，仅为测试。'.encode(),'text/markdown')})
    assert r.status_code==202
    result=run_job(r.json()['id'])
    assert result['status']=='SUCCEEDED',result['error']
    r=client.post('/api/v1/search',json={'project_id':'prj_default','query':'传感器','mode':'local_only'})
    assert len(r.json()['results'])==1

def test_draft_export_registers_quality_and_real_docx(client):
    m=client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':'proposal','title':'导出验证'}).json()
    j=client.post('/api/v1/manuscripts/'+m['id']+'/export',json={'revision':1,'format':'docx'}).json()
    result=run_job(j['id'])
    assert result['status']=='SUCCEEDED',result['error']
    assert result['result']['quality']['status']=='FAIL'
    artifacts=core.rows('SELECT * FROM artifacts WHERE job_id=?',(j['id'],))
    docs=[a for a in artifacts if a['name'].endswith('.docx')]
    assert docs and Path(docs[0]['path']).is_file()
    from docx import Document
    assert len(Document(docs[0]['path']).paragraphs)>0
    assert client.get('/api/v1/artifacts/'+docs[0]['id']+'/download').status_code==200

def test_sources_and_copy_catalog(client):
    r=client.post('/api/v1/sources',json={'project_id':'prj_default','name':'机构资讯','url':'https://example.org/feed','kind':'rss'})
    assert r.status_code==201
    assert len(client.get('/api/v1/source-catalog').json())>0

def test_local_host_and_origin_protection(client):
    assert client.get('/api/v1/settings',headers={'host':'attacker.example'}).status_code==403
    assert client.post('/api/v1/projects',headers={'origin':'https://attacker.example'},json={'name':'非法跨站'}).status_code==403
    with pytest.raises(ValueError):retrieval.public_url('http://127.0.0.1/secrets')

def test_traversal_rejected_in_simulation(client):
    r=client.post('/api/v1/simulation-jobs',json={'project_id':'prj_default','scene':'../../secret.json'})
    assert r.status_code==422

def test_local_and_provider_model_routing(client,monkeypatch):
    import httpx
    requests=[]
    def handler(request):
        requests.append((str(request.url),json.loads(request.content),request.headers.get('authorization')))
        return httpx.Response(200,json={'choices':[{'message':{'content':'测试接口响应'}}],'usage':{'total_tokens':4}})
    real_client=httpx.Client
    monkeypatch.setattr(model_gateway.httpx,'Client',lambda **kwargs:real_client(transport=httpx.MockTransport(handler),**kwargs))
    core.save_settings({'llm_mode':'local','local_model_base_url':'http://127.0.0.1:8000/v1','local_model_name':'deepseek-v4-local'})
    _,meta=model_gateway.chat([{'role':'user','content':'测试请求'}])
    assert meta['mode']=='local' and requests[-1][0]=='http://127.0.0.1:8000/v1/chat/completions'
    assert requests[-1][1]['model']=='deepseek-v4-local' and requests[-1][2] is None
    core.save_settings({'llm_mode':'provider','model_base_url':'https://model.example/v1','model':'provider-model','api_key':'test-provider-key'})
    _,meta=model_gateway.chat([{'role':'user','content':'测试请求'}])
    assert meta['mode']=='provider' and requests[-1][1]['model']=='provider-model'
    assert requests[-1][2]=='Bearer test-provider-key'

def test_patent_export_uses_five_native_sections(client):
    m=client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':'patent','title':'一种测试方法'}).json()
    j=client.post('/api/v1/manuscripts/'+m['id']+'/export',json={'revision':1,'format':'docx'}).json()
    result=run_job(j['id'])
    assert result['status']=='SUCCEEDED',result['error']
    from docx import Document
    a=next(a for a in core.rows('SELECT * FROM artifacts WHERE job_id=?',(j['id'],)) if a['name'].endswith('.docx'))
    assert len(Document(a['path']).sections)==5
    checks=result['result']['quality']['checks']
    assert any(x['name']=='check_patent_docx.py' for x in checks)
    assert all('the following arguments are required' not in x.get('output','') for x in checks)

def test_unconfigured_sensor_is_rejected_before_queueing(client):
    r=client.post('/api/v1/simulation-jobs',json={'project_id':'prj_default','scene':'demo_ir.json','modalities':['sar']})
    assert r.status_code==422
    assert core.one('SELECT COUNT(*) n FROM jobs')['n']==0
