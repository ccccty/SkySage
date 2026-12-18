"""Final-deliverable policy, version grouping and non-destructive legacy curation."""
from __future__ import annotations
import hashlib,json,re,threading,zipfile
from functools import lru_cache
from pathlib import Path,PurePosixPath
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from . import core

router=APIRouter(prefix='/api/v1/deliveries',tags=['交付包'])
LOCKS=[threading.Lock() for _ in range(32)]
MAX_BYTES=512*1024*1024
IMAGE_EXT={'.png','.jpg','.jpeg','.webp','.svg'}

def filename(value):
    value=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',str(value)).strip(' .')[:110]
    if re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?',value):value='成果_'+value
    return value or '研究成果'

def final_category(name):
    """Only final documents and source/figure folders; never page renderings."""
    name=str(name).replace('\\','/')
    path=PurePosixPath(name)
    if name.startswith('/') or ':' in name or '..' in path.parts:return None
    lower=[p.lower() for p in path.parts];base=path.name.lower();ext=path.suffix.lower()
    if any(p in {'tmp','pages','preflight','阶段','流程附件','质检','logs','图式','_tmp'} for p in lower[:-1]):return None
    if ext in {'.docx','.pdf'}:
        if 'assets' in lower[:-1] or '图源' in lower[:-1]:return None
        return 'word' if ext=='.docx' else 'pdf'
    if ext=='.drawio' and any(p in {'图源','assets','drawio'} for p in lower[:-1]):return 'drawio'
    if ext in IMAGE_EXT and any(p in {'assets','配图','图源','figures'} for p in lower[:-1]):return 'figure'
    return None

def score(name):
    base=PurePosixPath(name.replace('\\','/')).name.lower()
    if base=='main.pdf':return 40
    if base=='交付正文.pdf':return 30
    if base=='print-preview.pdf':return 10
    return 35

def file_order(name,category):
    return ({'word':0,'pdf':1,'drawio':2,'figure':3}.get(category,4),name)

def labels(project_id):
    result={};owners={}
    for a in core.rows("SELECT id,name,metadata FROM artifacts WHERE project_id=? AND kind IN ('preview','figure_source') ORDER BY id",(project_id,)):
        meta=json.loads(a['metadata']);caption=meta.get('caption')
        if caption:
            owner=meta.get('source_artifact_id') or a['id']
            result[a['id']]=(filename(caption),owner)
            owners.setdefault(filename(caption),set()).add(owner)
    result={ident:caption+('_'+owner[-6:] if len(owners[caption])>1 else '') for ident,(caption,owner) in result.items()}
    return result

def target_name(category,name,title,names):
    path=PurePosixPath(name.replace('\\','/'))
    if category in {'word','pdf'}:return '文书/'+filename(title)+('.docx' if category=='word' else '.pdf')
    key=re.search(r'art_[a-f0-9]{16}',path.stem)
    label=names.get(key.group(0)) if key else None
    return ('图源/' if category=='drawio' else '配图/')+filename(label or path.stem)+path.suffix.lower()

def write_final_bundle(dest,roots,title,project_id):
    """Build clean new packages from explicit export directories, not job trees."""
    names=labels(project_id);selected={}
    for root in roots:
        root=Path(root).resolve()
        for path in sorted(root.rglob('*')):
            if not path.is_file() or not path.resolve().is_relative_to(root):continue
            relative=path.relative_to(root).as_posix();category=final_category(relative)
            if not category:continue
            target=target_name(category,relative,title,names)
            if category in {'drawio','figure'} and target in selected and core.file_hash(path)!=core.file_hash(selected[target][0]):
                original=PurePosixPath(target);target=str(original.with_name(original.stem+'_'+core.file_hash(path)[:8]+original.suffix))
            priority=score(relative)
            if target not in selected or selected[target][1]<priority:selected[target]=(path,priority,category)
    files=[];seen=set()
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as archive:
        for target,(path,_,category) in sorted(selected.items(),key=lambda x:file_order(x[0],x[1][2])):
            digest=core.file_hash(path)
            if category in {'drawio','figure'} and (category,digest) in seen:continue
            seen.add((category,digest))
            archive.write(path,target)
            files.append({'name':target,'kind':category,'size':path.stat().st_size,'sha256':digest})
    return {'delivery_policy':2,'files':files,'file_count':len(files),'has_document':any(x['kind'] in {'word','pdf'} for x in files)}

@lru_cache(maxsize=128)
def archive_inventory(path,size,mtime):
    with zipfile.ZipFile(path) as archive:
        entries=archive.infolist()
        if len(entries)>4000 or sum(x.file_size for x in entries)>MAX_BYTES:raise ValueError('文书交付包超过整理预算')
        result=[]
        for entry in entries:
            category=final_category(entry.filename)
            if entry.is_dir() or not category:continue
            if entry.flag_bits&1 or (entry.external_attr>>16)&0o170000==0o120000:raise ValueError('交付包包含加密文件或符号链接')
            if entry.file_size>128*1024*1024 or (entry.file_size>1024*1024 and entry.file_size/max(1,entry.compress_size)>200):raise ValueError('交付包文件解压大小超过限制')
            result.append({'member':entry.filename,'kind':category,'size':entry.file_size,'crc':entry.CRC})
        return result

def safe_artifact_path(a):
    path=Path(a['path']).resolve()
    if not path.is_relative_to(core.RUNTIME) or not path.is_file():raise ValueError('交付文件已丢失或路径无效')
    return path

def inventory(a):
    path=safe_artifact_path(a);st=path.stat()
    return archive_inventory(str(path),st.st_size,st.st_mtime_ns)

@lru_cache(maxsize=512)
def member_hash(path,size,mtime,member):
    digest=hashlib.sha256();total=0
    with zipfile.ZipFile(path) as archive,archive.open(member) as stream:
        while chunk:=stream.read(1024*1024):
            total+=len(chunk)
            if total>128*1024*1024:raise ValueError('交付文件超过大小限制')
            digest.update(chunk)
    return digest.hexdigest()

def entry_hash(entry):
    path=safe_artifact_path(entry['artifact']);st=path.stat()
    return member_hash(str(path),st.st_size,st.st_mtime_ns,entry['member'])

def group_for(a,j,m):
    meta=a['metadata'];payload=j['payload'];result=j['result']
    mid=meta.get('manuscript_id') or payload.get('manuscript_id')
    manuscript=m.get(mid)
    if not manuscript:return None
    candidate=bool(meta.get('conflict') or result.get('conflict'))
    revision=meta.get('revision') or meta.get('adopted_revision') or result.get('adopted_revision') or payload.get('revision') or payload.get('_revision')
    if not revision and not candidate and payload.get('base_revision'):revision=payload['base_revision']+1
    sha=meta.get('content_sha256')
    if not sha and revision:
        version=core.one('SELECT content FROM manuscript_versions WHERE manuscript_id=? AND revision=?',(mid,revision))
        if version:sha=hashlib.sha256(version['content'].encode()).hexdigest()
    key=mid+':'+str(revision or '?')+':'+str(sha or j['id'])+(':'+j['id'] if candidate else '')
    return {'id':'delivery_'+hashlib.sha256(key.encode()).hexdigest()[:20],'manuscript_id':mid,'title':manuscript['title'],'kind':manuscript['kind'],'revision':revision,'candidate':candidate}

def collect(project_id):
    core.require_project(project_id)
    manuscripts={m['id']:m for m in core.rows('SELECT id,title,kind FROM manuscripts WHERE project_id=?',(project_id,))}
    jobs={j['id']:core.decode(j) for j in core.rows("SELECT * FROM jobs WHERE project_id=? AND status='SUCCEEDED' AND kind IN ('export','writing.autopilot','simulate')",(project_id,))}
    names=labels(project_id);groups={}
    bundles=[core.decode(x) for x in core.rows("SELECT * FROM artifacts WHERE project_id=? AND kind IN ('bundle','dataset_bundle') ORDER BY created_at DESC,rowid DESC",(project_id,))]
    datasets={d['job_id']:core.decode(d) for d in core.rows('SELECT * FROM datasets WHERE project_id=?',(project_id,))}
    for a in bundles:
        j=jobs.get(a['job_id'])
        if not j:continue
        if a['kind']=='dataset_bundle':
            d=datasets.get(j['id'])
            if not d:continue
            try:
                with zipfile.ZipFile(safe_artifact_path(a)) as archive:file_count=sum(not entry.is_dir() for entry in archive.infolist())
            except (ValueError,OSError,zipfile.BadZipFile):continue
            ident='delivery_'+hashlib.sha256(a['id'].encode()).hexdigest()[:20]
            groups[ident]={'id':ident,'title':d['name'],'kind':'dataset','revision':None,'candidate':False,'created_at':a['created_at'],'updated_at':a['created_at'],'job_id':j['id'],'file_count':file_count,'bytes':a['size'],'formats':['数据集'],'files':[],'quality':d['status'],'_dataset':a,'_entries':{},'source_count':1}
            continue
        # Autopilot registers export sub-bundles too; only publish its final package.
        outer=j['result'].get('bundle_artifact_id')
        if j['kind']=='writing.autopilot' and outer and outer!=a['id']:continue
        group=group_for(a,j,manuscripts)
        if not group:continue
        try:entries=inventory(a)
        except (ValueError,OSError,zipfile.BadZipFile):continue
        if not any(e['kind'] in {'word','pdf'} for e in entries):continue
        ident=group['id']
        quality=j['result'].get('quality') or {}
        if isinstance(quality,dict):quality=quality.get('status','WARN')
        if ident not in groups:groups[ident]={**group,'created_at':a['created_at'],'updated_at':a['created_at'],'job_id':j['id'],'quality':quality or 'WARN','_entries':{},'_seen':{},'source_count':0}
        current=groups[ident];current['source_count']+=1
        for e in entries:
            entry={**e,'artifact':a,'priority':score(e['member'])}
            if e['kind'] in {'drawio','figure'}:
                # Compare bytes only for same-size/CRC candidates, so renamed assets
                # merge without trusting filenames or CRC alone as content identity.
                key=(e['kind'],e['size'],e['crc']);previous=current['_seen'].setdefault(key,[])
                try:
                    if any(entry_hash(entry)==entry_hash(old) for old in previous):continue
                except (ValueError,OSError,zipfile.BadZipFile):continue
                previous.append(entry)
            target=target_name(e['kind'],e['member'],group['title'],names)
            if target not in current['_entries'] or score(e['member'])>current['_entries'][target]['priority']:
                current['_entries'][target]=entry
    result=[]
    for group in groups.values():
        if group.get('_dataset'):result.append(group);continue
        group['_entries']=dict(sorted(group['_entries'].items(),key=lambda x:file_order(x[0],x[1]['kind'])))
        group['files']=[{'name':name,'kind':e['kind'],'size':e['size']} for name,e in group['_entries'].items()]
        group['file_count']=len(group['files']);group['bytes']=sum(x['size'] for x in group['files'])
        kinds={x['kind'] for x in group['files']};group['formats']=[label for key,label in [('word','Word'),('pdf','PDF'),('drawio','draw.io'),('figure','配图')] if key in kinds]
        result.append(group)
    return sorted(result,key=lambda g:g['updated_at'],reverse=True)

def public(group,project_id):
    return {**{k:v for k,v in group.items() if not k.startswith('_')},'download_url':f"/api/v1/deliveries/{group['id']}/download?project_id={project_id}"}

@router.get('')
def listing(project_id:str):return [public(g,project_id) for g in collect(project_id)]

def materialize(group):
    if group.get('_dataset'):return safe_artifact_path(group['_dataset'])
    entries=group['_entries'];digest=hashlib.sha256(core.dump([(name,e['artifact']['sha256'],e['member']) for name,e in entries.items()]).encode()).hexdigest()[:24]
    folder=core.RUNTIME/'deliveries'/group['id'];folder.mkdir(parents=True,exist_ok=True);dest=folder/(digest+'.zip')
    lock=LOCKS[int(digest[:4],16)%len(LOCKS)]
    with lock:
        if dest.exists():return dest
        temp=folder/(digest+'.tmp')
        total=0
        try:
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as out:
                for name,e in entries.items():
                    source=safe_artifact_path(e['artifact'])
                    with zipfile.ZipFile(source) as z, z.open(e['member']) as stream, out.open(name,'w') as target:
                        while chunk:=stream.read(1024*1024):
                            total+=len(chunk)
                            if total>MAX_BYTES:raise ValueError('交付包超过大小限制')
                            target.write(chunk)
            temp.replace(dest)
        finally:
            if temp.exists():temp.unlink()
    return dest

@router.delete('/{ident}')
def remove(ident:str,project_id:str):
    """删除交付包（bundle 文件与打包缓存）；任务记录保留。"""
    from . import purge

    return purge.delete_delivery(project_id,ident)

@router.get('/{ident}/download')
def download(ident:str,project_id:str):
    group=next((x for x in collect(project_id) if x['id']==ident),None)
    if not group:raise HTTPException(404,'交付包不存在')
    try:path=materialize(group)
    except (ValueError,OSError,zipfile.BadZipFile) as exc:raise HTTPException(409,'交付包无法整理，请在任务记录中检查原始文件') from exc
    revision='_'+('v'+str(group['revision'])) if group.get('revision') else ''
    if group.get('candidate'):revision+='_候选'
    return FileResponse(path,filename=filename(group['title'])+revision+'_交付包.zip',content_disposition_type='attachment')

def artifact_download(a):
    """Old download links also receive curated final files; originals stay intact."""
    groups=collect(a['project_id'])
    group=next((g for g in groups if any(e['artifact']['id']==a['id'] for e in g['_entries'].values())),None)
    if not group:
        j=core.decode(core.one("SELECT * FROM jobs WHERE id=? AND project_id=? AND status='SUCCEEDED'",(a['job_id'],a['project_id'])))
        manuscripts={m['id']:m for m in core.rows('SELECT id,title,kind FROM manuscripts WHERE project_id=?',(a['project_id'],))}
        identity=group_for(a,j,manuscripts) if j else None
        group=next((g for g in groups if identity and g['id']==identity['id']),None)
    if not group:raise HTTPException(409,'该任务没有可交付的 Word/PDF，请在任务记录中查看状态并生成文书交付包')
    return download(group['id'],a['project_id'])
