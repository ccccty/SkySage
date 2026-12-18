"""Workflow recovery, original studio parameter mapping and portfolio boundaries."""
import json
from pathlib import Path
import pytest
from test_platform import client,run_job
from backend import core,workflows,model_gateway,jobs,simulation_studio,portfolio

def manuscript(client,kind='proposal'):
    return client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':kind,'title':'流程验证'}).json()

@pytest.mark.parametrize('kind',['proposal','paper','patent'])
def test_full_pipeline_uses_resources_and_separate_outputs(client,monkeypatch,kind):
    calls=[]
    def chat(messages):
        calls.append(messages)
        return '<正文>\n## 阶段正文\n仅用材料中的事实。\n</正文>\n<核实>\n- 无\n</核实>',{'mode':'test','model':'mock'}
    monkeypatch.setattr(model_gateway,'chat',chat)
    m=manuscript(client,kind);r=client.post(f"/api/v1/manuscripts/{m['id']}/workflow",json={'revision':1,'profile':{'template':'B 正式申报'}})
    assert r.status_code==202,r.text
    result=run_job(r.json()['id']);assert result['status']=='SUCCEEDED',result['error']
    assert len(calls)==len(workflows.PIPELINES[kind])-1
    out=core.rows('SELECT * FROM workflow_outputs WHERE job_id=?',(result['id'],))
    assert len(out)==len(workflows.PIPELINES[kind])
    assert result['result']['adopted_revision']==2
    for x in out:
        meta=json.loads(x['metadata']);assert all(y['sha256'] and y['selected_spans'] for y in meta['resources'])
    if kind=='patent':
        content=core.one('SELECT content FROM manuscripts WHERE id=?',(m['id'],))['content']
        assert content.count('::: ')==5 and content.index('::: 摘要')<content.index('::: 权利要求书')<content.index('::: 说明书')
    assert client.get(f"/api/v1/manuscripts/{m['id']}/workflow").status_code==200

def test_workflow_recovery_skips_successful_stages(client,monkeypatch):
    m=manuscript(client,'patent');calls=[]
    def fail(messages):
        calls.append(messages)
        if len(calls)==3:raise model_gateway.NeedsInput('配置缺失')
        return '阶段正文',{'mode':'test'}
    monkeypatch.setattr(model_gateway,'chat',fail)
    j=client.post(f"/api/v1/manuscripts/{m['id']}/workflow",json={'revision':1}).json()
    result=run_job(j['id']);assert result['status']=='WAITING_INPUT'
    assert core.one('SELECT COUNT(*) n FROM workflow_outputs')['n']==2
    monkeypatch.setattr(model_gateway,'chat',lambda messages:('续写正文',{'mode':'test'}))
    assert client.post('/api/v1/jobs/'+j['id']+'/retry').status_code==200
    result=run_job(j['id']);assert result['status']=='SUCCEEDED'
    rows=core.rows('SELECT * FROM workflow_outputs WHERE job_id=?',(j['id'],))
    assert len(rows)==len(workflows.PIPELINES['patent']) and next(x for x in rows if x['stage']=='intake')['content']=='阶段正文'

def test_workflow_never_overwrites_manual_revision(client,monkeypatch):
    m=manuscript(client,'paper')
    def concurrent(messages):
        client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':1,'content':'人工编辑必须保留'})
        return '阶段内容',{'mode':'test'}
    monkeypatch.setattr(model_gateway,'chat',concurrent)
    j=client.post(f"/api/v1/manuscripts/{m['id']}/workflow",json={'revision':1}).json();result=run_job(j['id'])
    assert result['status']=='SUCCEEDED' and result['result']['conflict']
    assert core.one('SELECT content FROM manuscripts WHERE id=?',(m['id'],))['content']=='人工编辑必须保留'

def test_workflow_material_is_frozen_and_project_scoped(client,monkeypatch):
    m=manuscript(client);doc=core.store_document('prj_default','原始材料','原始事实','https://example.org/frozen')
    j=client.post(f"/api/v1/manuscripts/{m['id']}/workflow",json={'revision':1,'stage':'intake','document_ids':[doc['document_id']]}).json()
    core.store_document('prj_default','原始材料','变化后的事实','https://example.org/frozen')
    seen=[];monkeypatch.setattr(model_gateway,'chat',lambda messages:(seen.append(messages) or '材料拆解',{'mode':'test'}))
    assert run_job(j['id'])['status']=='SUCCEEDED'
    assert '原始事实' in seen[0][1]['content'] and '变化后的事实' not in seen[0][1]['content']
    other=client.post('/api/v1/projects',json={'name':'另一项目'}).json()['id'];foreign=core.store_document(other,'其他','私有内容')
    assert client.post(f"/api/v1/manuscripts/{m['id']}/workflow",json={'revision':1,'document_ids':[foreign['document_id']]}).status_code==422

def test_native_studio_full_options_and_form_reach_job(client):
    base='/api/v1/simulation-native/prj_default/'
    p=client.get(base+'presets');assert p.status_code==200
    assert len(p.json()['scenes'])>=40 and len(p.json()['recipes'])>=20
    assert client.get(base+'assets').json()['assets']
    assert client.get(base+'backdrops').json()['categories']
    m=simulation_studio.studio('prj_default',str(core.RUNTIME));rec=m._load_recipe('ecm_suppression_headon')
    r=client.post(base+'preview',json={'recipe':rec,'frames':19,'fps':12,'sensors':['ir','radar'],'weather':'rain','seed':123,'workers':3,'narrow_width':320,'narrow_height':240})
    assert r.status_code==200,r.text
    j=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(r.json()['id'],)))
    assert j['payload']['frames']==8 and j['payload']['seed']==123 and j['payload']['modalities']==['ir','radar']
    assert j['payload']['_studio_form']['weather']=='rain' and j['payload']['_scene_config']['weather']
    assert j['payload']['workers']==1
    other=client.post('/api/v1/projects',json={'name':'其他'}).json()['id']
    assert client.get('/api/v1/simulation-native/'+other+'/job/'+j['id']).status_code==404

def test_native_media_routes_and_source_untouched(client):
    r=client.get('/native-sim/prj_default/index.html');assert r.status_code==200
    assert r.headers['x-frame-options']=='SAMEORIGIN' and "frame-ancestors 'self'" in r.headers['content-security-policy']
    js=client.get('/native-sim/prj_default/app.js').text
    assert 'var API = "/api/v1/simulation-native/prj_default"' in js
    assert '"/api/backdrop/' not in js
    assert 'var API = "/api"' in (core.ROOT/'engines/simulation/studio/app.js').read_text('utf-8')
    assert client.get('/native-sim/prj_default/../simkit/studio.py').status_code!=200

@pytest.mark.parametrize('body',[{'recipe':{'environment':{'background':{'path':r'C:\Windows\win.ini'}}}}, {'out_dir':r'C:\Windows','model':r'\\server\asset.obj'}, {'model':'https://example.org/a.obj'}, {'model':'../../../secret.obj'}])
def test_native_rejects_foreign_assets_before_generation(client,body):
    r=client.post('/api/v1/simulation-native/prj_default/preview',json=body)
    assert r.status_code==422
    assert core.one('SELECT COUNT(*) n FROM jobs')['n']==0

def test_portfolio_catalog_and_path_boundary(client,monkeypatch):
    root=core.ROOT/'成果库';value=portfolio.catalog();assert len(value['items'])==12
    ds=next(x for x in value['items'] if x['kind']=='dataset');f=next(x for x in ds['files'] if x['name'].startswith('contact_'))
    r=client.get(f"/api/v1/portfolio/{ds['id']}/files/{f['id']}?inline=true")
    assert r.status_code==200 and r.headers['content-type'].startswith('image/png')
    assert client.get(f"/api/v1/portfolio/{ds['id']}/files/nonexistent").status_code==404
    assert portfolio.file(ds['id'],f['id'])[1].is_relative_to(root)
    monkeypatch.setattr(portfolio,'catalog',lambda:{'items':[{'id':'malicious','files':[{'id':'bad','snapshot':'../README.md'}]}]})
    assert client.get('/api/v1/portfolio/malicious/files/bad').status_code==404

def test_existing_result_reuse_creates_new_manuscript(client):
    value=portfolio.catalog();item=next(x for x in value['items'] if x['kind']=='patent');f=next(x for x in item['files'] if x['ext']=='.md')
    j=client.post('/api/v1/portfolio/'+item['id']+'/use',json={'project_id':'prj_default','file_id':f['id'],'as_manuscript':True}).json()
    result=run_job(j['id']);assert result['status']=='SUCCEEDED',result['error']
    m=core.decode(core.one('SELECT * FROM manuscripts WHERE id=?',(result['result']['manuscript_id'],)))
    assert m['kind']=='patent' and m['metadata']['source_sha256']==f['sha256']
    assert m['content'] and m['project_id']=='prj_default'

def test_existing_scene_reproduction_uses_only_copied_assets(client):
    item=next(x for x in portfolio.catalog()['items'] if x['kind']=='dataset')
    f=next(x for x in item['files'] if x['relative']=='scenes/ds1109v1_ground_vehicle.json')
    result=client.post('/api/v1/portfolio/'+item['id']+'/reproduce',json={'project_id':'prj_default','file_id':f['id'],'frames':1})
    assert result.status_code==202,result.text
    p=result.json()['payload'];serialized=json.dumps(p['_scene_config'],ensure_ascii=False)
    assert '多模态数据集生成' not in serialized
    assert 'engines' in serialized and p['frames']==1
    assert p['portfolio_source']['sha256']==f['sha256']
    assert Path(portfolio.file(item['id'],f['id'])[1]).read_text('utf-8').find('多模态数据集生成')>=0
