import hashlib
import io
import zipfile
from pathlib import Path
import pytest
from test_platform import client
from backend import core, jobs, deliveries


def manuscript(client, title='多模态研究', project='prj_default'):
    return client.post('/api/v1/manuscripts', json={'project_id':project,'kind':'paper','title':title}).json()


def bundle(m, files, revision=1, kind='export', status='SUCCEEDED', meta=None):
    job=jobs.submit(m['project_id'],kind,{'manuscript_id':m['id'],'revision':revision})
    core.execute('UPDATE jobs SET status=?,result=? WHERE id=?',(status,core.dump({'quality':'WARN'}),job['id']))
    path=core.FILES/job['id'];path.mkdir();path=path/'旧成果包.zip'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,body in files.items():z.writestr(name,body)
    aid=core.artifact(m['project_id'],job['id'],path,'bundle',meta or {})
    return job['id'],aid,path


def listing(client, project='prj_default'):
    response=client.get('/api/v1/deliveries',params={'project_id':project})
    assert response.status_code==200,response.text
    return response.json()


def test_clean_legacy_package_and_original_untouched(client):
    m=manuscript(client)
    _,aid,path=bundle(m,{'成稿/docx/正文_草稿.docx':b'word','成稿/pdf/main.pdf':b'pdf',
        '成稿/docx/assets/fig1.png':b'image','成稿/docx/图源/fig1.drawio':b'editable',
        '阶段/draft.md':b'draft','成稿/docx/pages/page1.png':b'page',
        '成稿/docx/tmp/diagnostic.pdf':b'temporary','核实清单.md':b'check','autopilot-run.json':b'{}',
        '../secret.pdf':b'bad','C:/bad.pdf':b'bad','quality-report.json':b'{}'})
    original=core.file_hash(path)
    cards=listing(client);assert len(cards)==1
    assert cards[0]['formats']==['Word','PDF','draw.io','配图']
    assert cards[0]['file_count']==4 and cards[0]['quality']=='WARN'
    for url in [cards[0]['download_url'],f'/api/v1/artifacts/{aid}/download']:
        response=client.get(url);assert response.status_code==200,response.text
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            assert set(z.namelist())=={'文书/多模态研究.docx','文书/多模态研究.pdf','配图/fig1.png','图源/fig1.drawio'}
            assert z.read('图源/fig1.drawio')==b'editable'
    assert core.file_hash(path)==original


def test_merges_formats_and_keeps_versions_candidates_and_projects_separate(client):
    m=manuscript(client)
    _,old_id,_=bundle(m,{'正文_草稿.docx':b'old'})
    bundle(m,{'正文_草稿.docx':b'new'})
    bundle(m,{'main.pdf':b'pdf'})
    v2=client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':1,'content':'新版本'}).json()
    bundle(v2,{'正文_草稿.docx':b'v2'},revision=2)
    bundle(v2,{'正文_草稿.docx':b'candidate'},revision=2,meta={'conflict':True})
    other=client.post('/api/v1/projects',json={'name':'独立项目'}).json()['id']
    bundle(manuscript(client,project=other),{'main.pdf':b'other'})
    cards=listing(client);assert len(cards)==3
    v1=next(c for c in cards if c['revision']==1)
    assert v1['formats']==['Word','PDF'] and v1['source_count']==3
    assert sum(c['candidate'] for c in cards)==1
    assert len(listing(client,other))==1
    # A superseded artifact URL still resolves to the grouped delivery.
    assert client.get(f'/api/v1/artifacts/{old_id}/download').status_code==200
    assert client.get(cards[0]['download_url'].replace('prj_default',other)).status_code==404


def test_only_completed_document_deliveries_published(client):
    m=manuscript(client)
    for status in ['FAILED','RUNNING','QUEUED','CANCELED']:
        bundle(m,{'正文.docx':b'word'},status=status)
    _,source_id,_=bundle(m,{'正文.md':b'source','main.tex':b'latex','assets/fig.png':b'image'})
    assert listing(client)==[]
    assert client.get(f'/api/v1/artifacts/{source_id}/download').status_code==409


def test_autopilot_publishes_outer_only_and_subbundle_links_work(client):
    m=manuscript(client)
    jid,sub_id,path=bundle(m,{'正文_草稿.docx':b'word'},kind='writing.autopilot')
    outer=path.parent/'交付包.zip'
    with zipfile.ZipFile(outer,'w') as z:z.writestr('main.pdf',b'pdf');z.writestr('正文_草稿.docx',b'word')
    aid=core.artifact(m['project_id'],jid,outer,'bundle',{'manuscript_id':m['id'],'revision':1})
    core.execute('UPDATE jobs SET result=? WHERE id=?',(core.dump({'bundle_artifact_id':aid}),jid))
    cards=listing(client);assert len(cards)==1 and cards[0]['source_count']==1
    assert cards[0]['formats']==['Word','PDF']
    assert client.get(f'/api/v1/artifacts/{sub_id}/download').status_code==200


def test_dataset_labels_and_data_are_preserved(client):
    m=manuscript(client);jid,aid,path=bundle(m,{'products/points.npy':b'cloud','products/labels.json':b'{}','scene.json':b'{}'},kind='simulate')
    core.execute("UPDATE artifacts SET kind='dataset_bundle' WHERE id=?",(aid,))
    core.execute('INSERT INTO datasets VALUES(?,?,?,?,?,?,?)',(core.uid('ds'),m['project_id'],jid,'合成样本','QUALITY_FAILED',core.dump({'file_count':3}),core.now()))
    cards=listing(client);assert cards[0]['quality']=='QUALITY_FAILED' and cards[0]['kind']=='dataset'
    response=client.get(cards[0]['download_url']);assert hashlib.sha256(response.content).hexdigest()==core.file_hash(path)


def test_new_bundle_has_only_final_files_and_preferred_pdf(client):
    root=core.FILES/'export';root.mkdir()
    files={'正文_草稿.docx':b'word','print-preview.pdf':b'preview','main.pdf':b'compiled',
        'assets/fig.png':b'figure','图源/fig.drawio':b'drawio','正文.md':b'text','quality-report.json':b'{}','pages/page.png':b'page','tmp/scratch.pdf':b'tmp'}
    for name,data in files.items():
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    dest=root/'交付包.zip';result=deliveries.write_final_bundle(dest,[root],'最终稿','prj_default')
    assert result['file_count']==4 and result['delivery_policy']==2
    with zipfile.ZipFile(dest) as z:
        assert z.read('文书/最终稿.pdf')==b'compiled'
        assert set(z.namelist())=={x['name'] for x in result['files']}


def test_duplicate_figure_captions_do_not_drop_editable_sources(client):
    m=manuscript(client);jid,_,_=bundle(m,{'main.pdf':b'pdf'})
    for i in range(2):
        src=core.FILES/f'fig{i}.drawio';src.write_text(f'<mxfile id="{i}"/>')
        aid=core.artifact(m['project_id'],jid,src,'figure_source',{'caption':'流程图'})
        root=core.FILES/f'export{i}';(root/'图源').mkdir(parents=True)
        (root/'图源'/(aid+'.drawio')).write_bytes(src.read_bytes())
    dest=core.FILES/'new.zip'
    result=deliveries.write_final_bundle(dest,[core.FILES/'export0',core.FILES/'export1'],'成果',m['project_id'])
    assert result['file_count']==2


def test_same_assets_with_different_names_merge_by_content(client):
    m=manuscript(client)
    bundle(m,{'正文.docx':b'word','图源/流程图.drawio':b'editable','配图/流程图.png':b'figure'})
    bundle(m,{'main.pdf':b'pdf','图源/流程图_1234.drawio':b'editable','assets/oldid.png':b'figure'})
    cards=listing(client)
    assert len(cards)==1 and cards[0]['file_count']==4
    response=client.get(cards[0]['download_url'])
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert len(archive.namelist())==4
        assert len([n for n in archive.namelist() if n.endswith('.drawio')])==1


def test_malformed_and_symlink_archives_do_not_publish(client):
    m=manuscript(client);_,_,path=bundle(m,{'main.pdf':b'pdf'})
    with zipfile.ZipFile(path,'w') as z:
        link=zipfile.ZipInfo('文书/link.pdf');link.create_system=3;link.external_attr=(0o120777<<16)
        z.writestr(link,b'target')
    assert listing(client)==[]
