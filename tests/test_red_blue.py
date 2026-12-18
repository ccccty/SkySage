"""Adversarial regression cases. No production data or real paid APIs are used."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sys
import zipfile
import httpx
import pytest
from test_platform import client, run_job
from backend import core,jobs,main,model_gateway,retrieval
from backend import security

def manuscript(client,kind='proposal'):
    return client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':kind,'title':'对抗测试草稿'}).json()

def test_same_content_different_sources_keep_separate_identity(client):
    a=core.store_document('prj_default','来源甲','相同的转载内容','https://a.example/article')
    b=core.store_document('prj_default','来源乙','相同的转载内容','https://b.example/article')
    assert a['document_id']!=b['document_id']

def test_source_reverting_to_prior_content_updates_current_head(client):
    a=core.store_document('prj_default','原文','版本 A','https://a.example/article')
    core.store_document('prj_default','原文','版本 B','https://a.example/article')
    core.store_document('prj_default','原文','版本 A','https://a.example/article')
    result=client.get('/api/v1/documents/'+a['document_id']).json()
    assert result['versions'][0]['content']=='版本 A'

def test_concurrent_document_ingestion_is_serialized(client):
    def write(_):return core.store_document('prj_default','并发资料','同一份正文','https://a.example/concurrent')
    with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(write,range(16)))
    assert len({x['document_id'] for x in results})==1
    assert core.one('SELECT COUNT(*) n FROM document_versions')['n']==1

def test_foreign_evidence_is_rejected_before_a_write_is_queued(client):
    other=client.post('/api/v1/projects',json={'name':'隔离项目'}).json()['id']
    d=core.store_document(other,'其他项目资料','不应发送给当前项目的内容')
    e=client.post('/api/v1/evidence',json={'project_id':other,'version_id':d['version_id'],'quote':'其他项目'}).json()
    # Use an exact quote from this source.
    if 'id' not in e:
        e=client.post('/api/v1/evidence',json={'project_id':other,'version_id':d['version_id'],'quote':'不应发送给当前项目的内容'}).json()
    m=manuscript(client)
    r=client.post('/api/v1/manuscripts/'+m['id']+'/generate',json={'revision':1,'evidence_ids':[e['id']]})
    assert r.status_code==422
    assert core.one('SELECT COUNT(*) n FROM jobs')['n']==0

def test_invalid_nested_kb_configuration_is_rejected(client):
    r=client.put('/api/v1/settings',json={'kb':{'enabled':True,'timeout_seconds':-500,'results_field':[]}})
    assert r.status_code==422

def test_service_url_does_not_accept_embedded_credentials(client):
    r=client.put('/api/v1/settings',json={'model_base_url':'https://user:password@provider.example/v1'})
    assert r.status_code==422

def test_unrelated_loopback_origin_cannot_change_settings(client):
    r=client.put('/api/v1/settings',headers={'origin':'http://127.0.0.1:9999'},json={'llm_mode':'local'})
    assert r.status_code==403

def test_non_loopback_peer_cannot_spoof_localhost_header(client):
    from fastapi.testclient import TestClient
    remote=TestClient(main.app,client=('203.0.113.12',50000))
    assert remote.get('/api/v1/settings',headers={'host':'localhost:8600'}).status_code==403

def test_truncated_model_reply_never_becomes_completed_draft(client,monkeypatch):
    core.save_settings({'llm_mode':'local','local_model_base_url':'http://127.0.0.1:8000/v1','local_model_name':'test-model'})
    real=httpx.Client
    transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'choices':[{'finish_reason':'length','message':{'content':'被截断的正文'}}]}))
    monkeypatch.setattr(model_gateway.httpx,'Client',lambda **kw:real(transport=transport,**kw))
    with pytest.raises(ValueError,match='截断'):model_gateway.chat([{'role':'user','content':'测试'}])

def test_upstream_error_does_not_echo_saved_secret(client,monkeypatch):
    token='redteam-key-do-not-echo-123456'
    core.save_settings({'kb_api_key':token})
    def upstream(*args):raise ValueError('upstream diagnostic '+token)
    monkeypatch.setattr(retrieval,'kb_search',upstream)
    r=retrieval.search('prj_default','测试','kb_only')
    assert token not in json.dumps(r)

def test_private_local_image_cannot_be_embedded_by_markdown(client):
    from PIL import Image
    private=core.RUNTIME/'private.png';Image.new('RGB',(10,10),'red').save(private)
    m=manuscript(client)
    content='# 草稿\n\n![恶意本地文件引用]('+private.as_posix()+')\n'
    client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':1,'content':content})
    j=client.post('/api/v1/manuscripts/'+m['id']+'/export',json={'revision':2,'format':'docx'}).json()
    r=run_job(j['id'])
    assert r['status']=='FAILED'
    assert not core.rows('SELECT * FROM artifacts WHERE job_id=?',(j['id'],))

def test_docx_decompression_bomb_is_rejected_before_parsing(client):
    from docx import Document
    stream=io.BytesIO();d=Document();d.add_paragraph('普通正文');d.save(stream)
    with zipfile.ZipFile(stream,'a',zipfile.ZIP_DEFLATED) as archive:archive.writestr('word/unused-large.xml',b'x'*(5*1024*1024))
    with pytest.raises(ValueError,match='压缩|解压'):jobs.parse_bytes(stream.getvalue(),'.docx')

def test_job_queue_has_a_backpressure_limit(client,monkeypatch):
    monkeypatch.setattr(jobs,'MAX_PENDING_JOBS',2,raising=False)
    jobs.submit('prj_default','collect',{'url':'https://a.example/1'})
    jobs.submit('prj_default','collect',{'url':'https://a.example/2'})
    with pytest.raises(ValueError,match='队列|任务数量'):jobs.submit('prj_default','collect',{'url':'https://a.example/3'})

def test_cancel_request_wins_over_late_success_transition(client,monkeypatch):
    j=jobs.submit('prj_default','collect',{'url':'https://a.example'})
    monkeypatch.setitem(jobs.HANDLERS,'collect',lambda *_:{'test':True})
    def cancel_at_final_check(ident):core.execute("UPDATE jobs SET status='CANCEL_REQUESTED' WHERE id=?",(ident,))
    monkeypatch.setattr(jobs,'check_cancel',cancel_at_final_check)
    assert run_job(j['id'])['status']=='CANCELED'

def test_stale_attempt_cannot_finish_a_new_attempt(client,monkeypatch):
    j=jobs.submit('prj_default','collect',{'url':'https://a.example'})
    def overlap(job,work):
        core.execute("UPDATE jobs SET status='RUNNING',attempt=attempt+1 WHERE id=?",(job['id'],))
        return {'from_old_attempt':True}
    monkeypatch.setitem(jobs.HANDLERS,'collect',overlap)
    result=run_job(j['id'])
    assert result['attempt']==2 and result['status']=='RUNNING' and result['result']=={}

def test_tool_subprocess_does_not_inherit_model_secrets(client,monkeypatch):
    monkeypatch.setenv('TQ_MODEL_API_KEY','private-subprocess-secret')
    j=jobs.submit('prj_default','collect',{'url':'https://a.example'})
    core.execute("UPDATE jobs SET status='RUNNING',attempt=1 WHERE id=?",(j['id'],))
    j=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
    work=core.FILES/'subprocess';work.mkdir()
    code,out,_=jobs.command(j,[sys.executable,'-c',"import os;print(os.getenv('TQ_MODEL_API_KEY','not inherited'))"],work)
    assert code==0 and 'private-subprocess-secret' not in out

def test_dns_checked_ip_is_the_ip_passed_to_the_transport(monkeypatch):
    calls=[];sent=[]
    def dns(host,*args,**kwargs):
        calls.append(host)
        # A second DNS lookup would return an internal address.
        return [(2,1,6,'',('93.184.216.34' if len(calls)==1 else '127.0.0.1',443))]
    monkeypatch.setattr(security.socket,'getaddrinfo',dns)
    transport=security.PinnedPublicTransport();transport.inner.close()
    transport.inner=httpx.MockTransport(lambda req:(sent.append(req) or httpx.Response(200,content=b'ok')))
    transport.handle_request(httpx.Request('GET','https://public.example/article'))
    assert calls==['public.example']
    assert sent[0].url.host=='93.184.216.34'
    assert sent[0].headers['host']=='public.example'
    assert sent[0].extensions['sni_hostname']=='public.example'
    transport.close()

def test_redirect_to_loopback_is_blocked_before_the_second_request(monkeypatch):
    sent=[]
    def dns(host,*args,**kwargs):return [(2,1,6,'',('127.0.0.1' if host=='127.0.0.1' else '93.184.216.34',443))]
    monkeypatch.setattr(security.socket,'getaddrinfo',dns)
    transport=security.PinnedPublicTransport();transport.inner.close()
    transport.inner=httpx.MockTransport(lambda req:(sent.append(req) or httpx.Response(302,headers={'location':'http://127.0.0.1/private'})))
    monkeypatch.setattr(retrieval,'PinnedPublicTransport',lambda:transport)
    with pytest.raises(ValueError,match='本机|内网'):retrieval.get_public('https://public.example')
    assert len(sent)==1

def test_bounded_json_rejects_oversized_response():
    with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,content=b'x'*4096))) as c:
        with pytest.raises(ValueError,match='大小限制'):security.bounded_json(c,'GET','https://provider.example',max_bytes=512)

def test_valid_registered_image_can_be_used_but_foreign_project_image_cannot(client):
    from PIL import Image
    work=core.FILES/'export';work.mkdir()
    image=core.FILES/'figure.png';Image.new('RGB',(10,10),'blue').save(image)
    ident=core.artifact('prj_default',None,image,'preview')
    text=security.safe_markdown_images('![图1](artifact://'+ident+')','prj_default',work)
    assert 'assets/'+ident+'.png' in text
    other=client.post('/api/v1/projects',json={'name':'另一项目'}).json()['id']
    with pytest.raises(ValueError,match='不属于'):security.safe_markdown_images('![图1](artifact://'+ident+')',other,work)

def test_secret_initialization_and_saves_are_thread_safe(client):
    from cryptography.fernet import Fernet
    def encrypted(i):return core.keybox().encrypt(str(i).encode())
    with ThreadPoolExecutor(max_workers=8) as pool:tokens=list(pool.map(encrypted,range(30)))
    assert [core.keybox().decrypt(x).decode() for x in tokens]==[str(i) for i in range(30)]
    def save(i):core.save_settings({'api_key':'concurrent-key-'+str(i)})
    with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(save,range(20)))
    assert core.settings(True)['api_key'].startswith('concurrent-key-')

def test_only_one_service_can_own_a_runtime_directory(client):
    from backend.runtime_guards import RuntimeLease
    with RuntimeLease(core.RUNTIME):
        with pytest.raises(RuntimeError,match='重复启动'):
            with RuntimeLease(core.RUNTIME):pass
    with RuntimeLease(core.RUNTIME):pass

def test_huge_request_is_rejected_before_json_decoding(client):
    r=client.post('/api/v1/documents/text',content=b'{}',headers={'content-length':str(5*1024*1024),'content-type':'application/json'})
    assert r.status_code==413

def test_retry_is_an_atomic_state_transition(client):
    j=jobs.submit('prj_default','collect',{'url':'https://a.example'})
    core.execute("UPDATE jobs SET status='FAILED' WHERE id=?",(j['id'],))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:client.post('/api/v1/jobs/'+j['id']+'/retry').status_code,range(2)))
    assert sorted(results)==[200,409]

def test_nonfinite_experiment_cannot_poison_persistent_data(client):
    body='{"project_id":"prj_default","name":"坏数据","metrics":{"score":NaN}}'
    r=client.post('/api/v1/experiments',content=body.encode(),headers={'content-type':'application/json'})
    assert r.status_code==422
    assert core.one('SELECT COUNT(*) n FROM experiments')['n']==0

def test_queued_generation_reads_its_original_revision(client,monkeypatch):
    m=manuscript(client,'paper')
    j=client.post('/api/v1/manuscripts/'+m['id']+'/generate',json={'revision':1}).json()
    client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':1,'content':'排队之后新写入的内容'})
    captured=[]
    def model(messages):captured.extend(messages);return '测试候选正文',{'mode':'test'}
    monkeypatch.setattr(jobs,'chat',model)
    result=run_job(j['id'])
    assert result['result']['conflict'] is True
    assert m['content'] in captured[-1]['content']
    assert '排队之后新写入的内容' not in captured[-1]['content']

def test_database_upgrade_keeps_a_backup_and_all_existing_versions(client):
    d=core.store_document('prj_default','旧版资料','需要保留的原文')
    core.execute('ALTER TABLE documents DROP COLUMN current_version_id')
    core.init()
    assert core.one('SELECT current_version_id FROM documents WHERE id=?',(d['document_id'],))['current_version_id']==d['version_id']
    assert list((core.RUNTIME/'backups').glob('*.sqlite3'))

def test_retry_cannot_bypass_queue_backpressure(client,monkeypatch):
    monkeypatch.setattr(jobs,'MAX_PENDING_JOBS',1)
    old=jobs.submit('prj_default','collect',{'url':'https://a.example/old'})
    core.execute("UPDATE jobs SET status='FAILED' WHERE id=?",(old['id'],))
    jobs.submit('prj_default','collect',{'url':'https://a.example/active'})
    assert client.post('/api/v1/jobs/'+old['id']+'/retry').status_code==429
    assert core.one('SELECT status FROM jobs WHERE id=?',(old['id'],))['status']=='FAILED'

def test_request_concurrency_limit_rejects_excess_work():
    import asyncio
    from backend.runtime_guards import ConcurrentRequestLimit
    async def scenario():
        gate=asyncio.Event();started=[];responses=[]
        async def downstream(scope,receive,send):
            started.append(scope['id']);await gate.wait()
            await send({'type':'http.response.start','status':200,'headers':[]});await send({'type':'http.response.body','body':b'ok'})
        limit=ConcurrentRequestLimit(downstream,limit=2)
        async def request(ident):
            async def receive():return {'type':'http.request','body':b''}
            async def send(message):
                if message['type']=='http.response.start':responses.append(message['status'])
            await limit({'type':'http','id':ident},receive,send)
        a=asyncio.create_task(request(1));b=asyncio.create_task(request(2))
        while len(started)<2:await asyncio.sleep(0)
        await request(3);gate.set();await asyncio.gather(a,b)
        assert sorted(responses)==[200,200,429]
    asyncio.run(scenario())
