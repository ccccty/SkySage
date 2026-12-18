"""Read-only snapshots of user deliverables; never serve original directories."""
from pathlib import Path, PurePosixPath
import json
import hashlib
import zipfile
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from . import core
from .deliveries import LOCKS, filename

router=APIRouter(prefix='/api/v1/portfolio',tags=['已有成果'])

def catalog():
    path=core.ROOT/'成果库/catalog.json'
    return json.loads(path.read_text('utf-8')) if path.exists() else {'items':[]}

def item(ident):
    value=next((x for x in catalog()['items'] if x['id']==ident),None)
    if not value:raise HTTPException(404,'成果不存在')
    return value

def file(ident,fid):
    entry=next((x for x in item(ident)['files'] if x['id']==fid),None)
    if not entry:raise HTTPException(404,'成果文件不存在')
    root=(core.ROOT/'成果库').resolve();path=(root/entry['snapshot']).resolve()
    if not path.is_relative_to(root) or not path.is_file():raise HTTPException(404,'成果副本已丢失')
    return entry,path

@router.get('')
def listing():return catalog()


def final_files(value):
    """Select presentation files from archived document folders and preserve datasets."""
    selected = []
    for entry in value["files"]:
        relative = str(entry["relative"]).replace("\\", "/")
        path = PurePosixPath(relative)
        if path.is_absolute() or ":" in relative or ".." in path.parts:
            continue
        folders = {part.casefold() for part in path.parts[:-1]}
        if folders & {"tmp", "_tmp", "work", "pages", "preflight", "_src", "tools", "阶段", "流程附件", "质检", "草稿", "logs"}:
            continue
        ext = path.suffix.casefold()
        title = path.stem.casefold()
        if value["kind"] == "dataset":
            if ext in {".json", ".csv", ".npy", ".npz", ".png", ".jpg", ".jpeg", ".webp", ".pcd", ".ply", ".yaml", ".yml", ".md"}:
                selected.append(entry)
        elif ext in {".docx", ".pdf"}:
            if not any(token in title for token in ("print-preview", "排版预览", "核实清单", "检查报告", "模板格式", "~$")):
                selected.append(entry)
        elif ext == ".drawio" or (ext in {".png", ".jpg", ".jpeg", ".webp", ".svg"} and folders & {"assets", "fig", "figs", "figures", "图源", "配图", "图表"}):
            selected.append(entry)
    return selected


@router.get('/deliverables')
def archive_deliverables():
    data = catalog()
    results = []
    for value in data["items"]:
        files = final_files(value)
        if not files or (value["kind"] != "dataset" and not any(entry["ext"] in {".pdf",".docx"} for entry in files)):
            continue
        identifiers = {entry["id"] for entry in files}
        main_file = value.get("main_file")
        if main_file not in identifiers:
            main_file = next((entry["id"] for entry in files if entry["ext"] in {".pdf",".docx"}), files[0]["id"])
        results.append({**value, "files":files, "main_file":main_file,
                        "covers":[ident for ident in value.get("covers", []) if ident in identifiers],
                        "bytes":sum(entry["size"] for entry in files), "file_count":len(files)})
    return {"items":results, "links":data.get("links", [])}


@router.get('/{ident}/package')
def package(ident: str):
    value = item(ident)
    entries = final_files(value)
    if not entries or (value["kind"] != "dataset" and not any(entry["ext"] in {".pdf",".docx"} for entry in entries)):
        raise HTTPException(404, "此档案还没有可打包的成稿")
    digest = hashlib.sha256(core.dump([(e["relative"], e["sha256"]) for e in entries]).encode()).hexdigest()[:24]
    directory = core.RUNTIME / "portfolio-packages" / value["id"]
    target = directory / (digest + ".zip")
    with LOCKS[int(digest[:4],16)%len(LOCKS)]:
        if not target.exists():
            directory.mkdir(parents=True,exist_ok=True)
            temp = target.with_suffix(".tmp")
            try:
                with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as archive:
                    root = (core.ROOT / "成果库").resolve()
                    for entry in entries:
                        source = (root / entry["snapshot"]).resolve()
                        if not source.is_relative_to(root) or not source.is_file():
                            raise HTTPException(404,"档案副本缺失")
                        archive.write(source,str(entry["relative"]).replace("\\","/"))
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
    return FileResponse(target,filename=filename(value["title"])+"_交付包.zip")

@router.get('/{ident}/files/{fid}')
def download(ident:str,fid:str,inline:bool=False):
    entry,path=file(ident,fid)
    permitted={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.pdf':'application/pdf'}
    media=permitted.get(path.suffix.lower())
    return FileResponse(path,media_type=media or 'application/octet-stream',filename=path.name,
                        content_disposition_type='inline' if inline and media else 'attachment')

@router.get('/{ident}/text/{fid}')
def text(ident:str,fid:str):
    _,path=file(ident,fid)
    if path.suffix.lower() not in {'.md','.txt','.tex','.json','.yaml','.csv'}:raise HTTPException(422,'请下载该文件或选择正文源文件')
    if path.stat().st_size>2*1024*1024:raise HTTPException(422,'文件较大，请下载查看')
    return {'content':path.read_text('utf-8-sig',errors='replace')}

class UseInput(BaseModel):
    project_id:str
    file_id:str=Field(max_length=100)
    as_manuscript:bool=False

class ReproduceInput(BaseModel):
    project_id:str
    file_id:str
    frames:int=Field(default=1,ge=1,le=8)

@router.post('/{ident}/reproduce',status_code=202)
def reproduce(ident:str,p:ReproduceInput):
    from . import jobs,simulation_studio
    value=item(ident);entry,path=file(ident,p.file_id);core.require_project(p.project_id)
    if value['kind']!='dataset' or not entry['relative'].startswith('scenes/') or path.suffix!='.json':raise ValueError('请选择数据集 scenes 目录中的场景配置')
    scene=json.loads(path.read_text('utf-8-sig'))
    manifest=json.loads((core.ROOT/'config/source-manifest.json').read_text('utf-8'))
    source=next(Path(x['source']) for x in manifest if x['name']=='simulation')
    engine=core.ROOT/'engines/simulation'
    def relocate(v):
        if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
        if isinstance(v,list):return [relocate(x) for x in v]
        if isinstance(v,str) and Path(v).is_absolute():
            candidate=Path(v)
            if candidate.is_relative_to(source):
                target=(engine/candidate.relative_to(source)).resolve()
                if not target.is_relative_to(engine) or not target.is_file():raise ValueError('对应副本资产缺失：'+str(target))
                return str(target)
        if isinstance(v,str) and v.replace('\\','/').startswith('../assets/'):
            target=(engine/'scenes'/v).resolve()
            if not target.is_relative_to(engine/'assets'):raise ValueError('场景资产越界')
            return str(target)
        return v
    scene=relocate(scene);simulation_studio.validate_paths(scene)
    sensors=['ir' if k=='ir_camera' else k for k in scene.get('sensors',{}) if k in {'optical','ir_camera','radar','sar','lidar'}]
    domain=path.stem.removeprefix('ds1109v1_')
    metadata_path=core.ROOT/'成果库'/ident/domain/'meta.json'
    original_meta=json.loads(metadata_path.read_text('utf-8-sig')) if domain in {'air_plane','ground_vehicle','sea_ship'} and metadata_path.is_file() else {}
    captured=original_meta.get('sensors',[])
    if captured and all(s in sensors for s in captured):sensors=captured
    if not sensors:raise ValueError('场景没有可用模态')
    return jobs.submit(p.project_id,'simulate',{'scene':path.name,'name':'已有成果复现 / '+path.stem,'frames':p.frames,'seed':int(original_meta.get('seed',scene.get('seed',42))),'mode':'preview','modalities':sensors,'workers':1,'timeout_seconds':7200,'_scene_config':scene,'portfolio_source':{'item_id':ident,'file_id':entry['id'],'sha256':entry['sha256']}})

@router.post('/{ident}/use',status_code=202)
def use(ident:str,p:UseInput):
    from . import jobs
    value=item(ident);entry,path=file(ident,p.file_id);core.require_project(p.project_id)
    if path.suffix.lower() not in {'.pdf','.docx','.md','.txt','.tex','.json','.csv'}:raise HTTPException(422,'请选择 PDF、Word 或正文源文件')
    if path.stat().st_size>40*1024*1024:raise HTTPException(422,'资料导入限 40 MB')
    if p.as_manuscript and value['kind'] not in {'proposal','paper','patent'}:raise HTTPException(422,'该成果不是写作稿件')
    return jobs.submit(p.project_id,'portfolio.import',{'item_id':ident,'file_id':p.file_id,'as_manuscript':p.as_manuscript})

def import_job(job,work):
    from . import jobs
    p=job['payload'];value=item(p['item_id']);entry,path=file(value['id'],p['file_id'])
    content=jobs.parse_isolated(job,path.read_bytes(),path.suffix.lower(),work)
    jobs.check_cancel(job['id'])
    meta={'portfolio_id':value['id'],'file_id':entry['id'],'source_sha256':entry['sha256'],'verification_status':'user_supplied_unverified'}
    result=core.store_document(job['project_id'],value['title']+' / '+path.name,content,'portfolio://'+value['id']+'/'+entry['id'],'portfolio',meta)
    if p.get('as_manuscript'):
        ident=core.uid('ms');meta.update(status='draft',evidence_ids=[],imported_from_portfolio=True)
        with core.connect() as c:
            c.execute('INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)',(ident,job['project_id'],value['kind'],value['title'],content,1,core.dump(meta),core.now(),core.now()))
            c.execute('INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)',(core.uid('mv'),ident,1,content,core.dump(meta),core.now()))
        result['manuscript_id']=ident
    return result
