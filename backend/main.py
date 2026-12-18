from __future__ import annotations
import asyncio
import hashlib
import json
import os
import re
import sys
import ipaddress
import httpx
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from fastapi import FastAPI,File,Header,HTTPException,Request,UploadFile
from fastapi.responses import FileResponse,JSONResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict,field_validator
from . import core,jobs,model_gateway,retrieval,portfolio,workflows,simulation_studio,autopilot,authoring_tools,authoring_visuals,intel_hub,deliveries,purge,portal,data_catalog,intelligence_content,collect_plan,weapons,daily_cycle,space_research
from .core import ROOT,RUNTIME,FILES,connect,decode,dump,execute,now,one,rows,settings,uid,require_project
from .security import service_url
from .runtime_guards import RuntimeLease,ConcurrentRequestLimit
from . import research_runs

@asynccontextmanager
async def lifespan(app):
    with RuntimeLease(RUNTIME):
        core.init();workflows.init();jobs.start_workers();collect_plan.start_background();daily_cycle.start_background()
        try:yield
        finally:collect_plan.stop_background();daily_cycle.stop_background();jobs.STOP.set()

app=FastAPI(title="天穹谋断科研平台",version="0.6.0",lifespan=lifespan)
app.add_middleware(ConcurrentRequestLimit,limit=32)

@app.middleware("http")
async def local_only(request:Request,call_next):
    peer=request.client.host if request.client else ''
    try:local_peer=ipaddress.ip_address(peer).is_loopback
    except ValueError:local_peer=peer=='testclient'
    if not local_peer:return JSONResponse({'error':{'message':'仅允许本机连接'}},status_code=403)
    host=request.url.hostname
    if host not in {"localhost","127.0.0.1","::1","testserver"}:
        return JSONResponse({"error":{"message":"当前为本机单用户版，仅允许本机访问"}},status_code=403)
    origin=request.headers.get("origin")
    if (origin and origin.rstrip('/')!=str(request.base_url).rstrip('/')) or request.headers.get('sec-fetch-site')=='cross-site':
        return JSONResponse({"error":{"message":"不允许跨站请求"}},status_code=403)
    maximum=41*1024*1024 if request.url.path=='/api/v1/uploads' else 4*1024*1024
    try:
        declared=int(request.headers.get('content-length','0'))
        if declared<0:raise ValueError()
    except ValueError:return JSONResponse({'error':{'message':'Content-Length 无效'}},status_code=400)
    if declared>maximum:return JSONResponse({'error':{'message':'请求体超过大小限制'}},status_code=413)
    receive=request._receive
    consumed=0
    async def bounded_receive():
        nonlocal consumed
        message=await receive();consumed+=len(message.get('body',b''))
        if consumed>maximum:raise HTTPException(413,'请求体超过大小限制')
        return message
    request._receive=bounded_receive
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers['Referrer-Policy']='no-referrer'
    embeddable=request.url.path.startswith(('/native-sim/','/api/v1/portfolio/'))
    response.headers['X-Frame-Options']='SAMEORIGIN' if embeddable else 'DENY'
    response.headers['Cache-Control']='no-store'
    if not request.url.path.startswith(('/api/','/docs','/redoc','/openapi')):
        ancestors="'self'" if request.url.path.startswith('/native-sim/') else "'none'"
        # Cesium 三维地球需要 eval / WebAssembly / blob worker；仅对 SPA 文档放开，其余路径保持严格。
        globe_context=request.url.path in ('/','/index.html')
        script_src="script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'" if globe_context else "script-src 'self'"
        worker_src="worker-src 'self' blob:; child-src 'self' blob:; " if globe_context else ""
        tile_host=" https://server.arcgisonline.com" if globe_context else ""
        response.headers['Content-Security-Policy']="default-src 'self'; "+script_src+"; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"+tile_host+"; connect-src 'self' blob:"+tile_host+"; "+worker_src+"frame-src 'self'; frame-ancestors "+ancestors+"; base-uri 'none'; object-src 'none'"
    return response

@app.exception_handler(ValueError)
async def value_error(request,exc):
    return JSONResponse({"error":{"code":"invalid_request","message":core.redact(exc)}},status_code=422)

@app.exception_handler(model_gateway.NeedsInput)
async def needs_input(request,exc):
    return JSONResponse({"error":{"code":"not_configured","message":str(exc)}},status_code=409)

@app.exception_handler(httpx.HTTPError)
async def upstream_error(request,exc):
    return JSONResponse({'error':{'code':'upstream_unavailable','message':'上游服务连接失败，请检查服务地址、网络与服务状态'}},status_code=502)

@app.exception_handler(jobs.QueueFull)
async def queue_full(request,exc):
    return JSONResponse({'error':{'code':'queue_full','message':str(exc)}},status_code=429)

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")
    @field_validator('name','title','query',check_fields=False)
    @classmethod
    def not_blank(cls,value,info):
        if not value.strip() and cls.model_fields[info.field_name].default!='':raise ValueError('字段不能全为空白')
        return value.strip()

class ProjectInput(Strict):
    name:str=Field(min_length=1,max_length=200)
    description:str=Field(default="",max_length=20000)

@app.get("/api/v1/health")
def health():
    return JSONResponse({"status":"ok","version":"0.6.0","mode":"local_single_user","database":"sqlite","runtime_path":str(RUNTIME)},media_type='application/json; charset=utf-8')

@app.get("/api/v1/projects")
def list_projects():return rows("SELECT * FROM projects ORDER BY created_at")

@app.post("/api/v1/projects",status_code=201)
def create_project(p:ProjectInput):
    ident=uid("prj");execute("INSERT INTO projects VALUES(?,?,?,?)",(ident,p.name.strip(),p.description,now()))
    return one("SELECT * FROM projects WHERE id=?",(ident,))

@app.patch("/api/v1/projects/{ident}")
def update_project(ident:str,p:ProjectInput):
    require_project(ident);execute("UPDATE projects SET name=?,description=? WHERE id=?",(p.name,p.description,ident))
    return one("SELECT * FROM projects WHERE id=?",(ident,))

@app.get("/api/v1/overview")
def overview(project_id:str):
    require_project(project_id)
    counts={t:one(f"SELECT COUNT(*) n FROM {t} WHERE project_id=?",(project_id,))["n"] for t in ["documents","evidence","manuscripts","datasets","artifacts","jobs","sources","experiments"]}
    counts["active_jobs"]=one("SELECT COUNT(*) n FROM jobs WHERE project_id=? AND status IN ('QUEUED','RUNNING','WAITING_INPUT')",(project_id,))["n"]
    return {"counts":counts,"recent_jobs":[decode(x) for x in rows("SELECT * FROM jobs WHERE project_id=? ORDER BY created_at DESC LIMIT 6",(project_id,))],"recent_documents":rows("SELECT * FROM documents WHERE project_id=? ORDER BY created_at DESC LIMIT 5",(project_id,)),"providers":providers()}

@app.get("/api/v1/settings")
def read_settings():return settings()

class KBInput(Strict):
    enabled:bool=False
    base_url:str=Field(default='',max_length=2000)
    search_path:str=Field(default='',max_length=500)
    query_field:str=Field(default='query',pattern=r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
    results_field:str=Field(default='results',pattern=r'^[A-Za-z_][A-Za-z0-9_.]{0,127}$')
    text_field:str=Field(default='text',min_length=1,max_length=64)
    title_field:str=Field(default='title',min_length=1,max_length=64)
    id_field:str=Field(default='id',min_length=1,max_length=64)
    version_field:str=Field(default='version',min_length=1,max_length=64)
    locator_field:str=Field(default='locator',min_length=1,max_length=64)
    allow_external_model:bool=False
    timeout_seconds:int=Field(default=15,ge=1,le=60)
    @field_validator('search_path')
    @classmethod
    def relative_path(cls,value):
        if value and (not value.startswith('/') or value.startswith('//') or '?' in value or '#' in value or '..' in value):raise ValueError('知识库路径须为以 / 开头的相对路径')
        return value

class SettingsInput(Strict):
    llm_mode:Literal["local","provider"]="provider"
    model_base_url:str=Field(default="https://api.deepseek.com",max_length=2000)
    model:str=Field(default="deepseek-chat",min_length=1,max_length=200)
    local_model_base_url:str=Field(default="",max_length=2000)
    local_model_name:str=Field(default="",max_length=200)
    api_key:str|None=None
    search_api_key:str|None=None
    local_api_key:str|None=None
    kb_api_key:str|None=None
    clear_api_key:bool=False
    clear_search_api_key:bool=False
    clear_local_api_key:bool=False
    clear_kb_api_key:bool=False
    kb:KBInput=Field(default_factory=KBInput)

@app.put("/api/v1/settings")
def change_settings(p:SettingsInput):
    for url in [p.model_base_url,p.local_model_base_url,p.kb.base_url]:service_url(url)
    return core.save_settings(p.model_dump(exclude_none=True))

@app.post("/api/v1/settings/test-model")
def test_model():return model_gateway.test_connection()

@app.get("/api/v1/providers")
def providers():
    s=settings();local=s["llm_mode"]=="local"
    return [
        {"id":"local_index","label":"平台资料","kind":"local","status":"ready","capabilities":["search","import_file"]},
        {"id":"crawler","label":"网页 / RSS 采集","kind":"crawler","status":"ready","capabilities":["fetch","list_changes"]},
        {"id":"deepseek_web","label":"DeepSeek 官方检索","kind":"web_api","status":"configured" if s["search_api_key_configured"] else "not_configured","capabilities":["search","fetch"]},
        {"id":"external_kb","label":"现有知识库","kind":"knowledge_base","status":"configured" if s["kb"].get("enabled") and s["kb"].get("base_url") and s["kb"].get("search_path") else "not_configured","capabilities":["search"] if s["kb"].get("enabled") else [],"planned_capabilities":["search","read_document","read_chunk"]},
        {"id":"main_model","label":"本地 DeepSeek V4" if local else "模型提供商 API","kind":"model","status":"configured" if ((s["local_model_base_url"] and s["local_model_name"]) if local else s["api_key_configured"]) else "not_configured","capabilities":["chat"]}
    ]

class SearchInput(Strict):
    project_id:str
    query:str=Field(min_length=1,max_length=2000)
    mode:Literal["hybrid","web_only","kb_only","local_only"]="hybrid"
    top_k:int=Field(default=20,ge=1,le=50)

@app.post("/api/v1/search")
def search(p:SearchInput):
    require_project(p.project_id)
    result=retrieval.search(p.project_id,p.query,p.mode,p.top_k)
    if result["status"]=="failed":return JSONResponse(result,status_code=409)
    return result

class SourceInput(Strict):
    project_id:str
    name:str=Field(min_length=1,max_length=200)
    url:str=Field(min_length=1,max_length=4000)
    kind:Literal["rss","webpage"]="rss"

@app.get("/api/v1/sources")
def sources(project_id:str):return rows("SELECT * FROM sources WHERE project_id=? ORDER BY created_at DESC",(project_id,))

@app.get("/api/v1/source-catalog")
def source_catalog():
    p=ROOT/"engines/sourcing/config/intel_feeds.json"
    return json.loads(p.read_text("utf-8")).get("feeds",[]) if p.exists() else []

class LegacyImportInput(Strict):
    project_id:str
    limit:int=Field(default=200,ge=1,le=2000)

@app.post("/api/v1/legacy/import",status_code=202)
def import_legacy(p:LegacyImportInput):
    return jobs.submit(p.project_id,"legacy.import",{"limit":p.limit})

@app.post("/api/v1/sources",status_code=201)
def create_source(p:SourceInput):
    require_project(p.project_id);ident=uid("src")
    if urlparse(p.url).scheme not in {"http","https"}:raise ValueError("信源 URL 格式错误")
    execute("INSERT INTO sources VALUES(?,?,?,?,?,?)",(ident,p.project_id,p.name,p.url,p.kind,now()))
    return one("SELECT * FROM sources WHERE id=?",(ident,))

@app.post("/api/v1/sources/{ident}/collect",status_code=202)
def collect_source(ident:str,idempotency_key:str|None=Header(default=None)):
    s=one("SELECT * FROM sources WHERE id=?",(ident,))
    if not s:raise HTTPException(404,"信源不存在")
    return jobs.submit(s["project_id"],"source.collect",{"source_id":ident},idempotency_key)

class CollectInput(Strict):
    project_id:str
    url:str=Field(min_length=1,max_length=4000)
    title:str=""
    fetch_policy:Literal["crawler","deepseek"]="crawler"

@app.post("/api/v1/collection-jobs",status_code=202)
def collect(p:CollectInput,idempotency_key:str|None=Header(default=None)):
    return jobs.submit(p.project_id,"collect",p.model_dump(exclude={"project_id"}),idempotency_key)

class TextInput(Strict):
    project_id:str
    title:str=Field(min_length=1,max_length=500)
    content:str=Field(min_length=1,max_length=2000000)

@app.post("/api/v1/documents/text",status_code=201)
def import_text(p:TextInput):
    return core.store_document(p.project_id,p.title,p.content,kind="text",metadata={"parser":"manual_import","acquired_at":now()})

@app.post("/api/v1/uploads",status_code=202)
async def upload(project_id:str,file:UploadFile=File(...)):
    require_project(project_id)
    suffix=Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf",".docx",".txt",".md",".csv",".json",".html",".htm"}:raise ValueError("支持 PDF、DOCX、TXT、Markdown、CSV、JSON、HTML")
    folder=FILES/"uploads";folder.mkdir(exist_ok=True)
    path=folder/(uid("upload")+suffix)
    size=0
    try:
        with path.open("wb") as stream:
            while chunk:=await file.read(1024*1024):
                size+=len(chunk)
                if size>40*1024*1024:raise ValueError("文件超过 40 MB")
                stream.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True);raise
    return jobs.submit(project_id,"collect",{"upload_path":str(path),"title":file.filename})

@app.get("/api/v1/documents")
def documents(project_id:str):
    return rows("SELECT d.*,v.id version_id,length(v.content) char_count,v.hash FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE d.project_id=? ORDER BY d.created_at DESC",(project_id,))

@app.get("/api/v1/documents/{ident}")
def document(ident:str):
    d=one("SELECT * FROM documents WHERE id=?",(ident,))
    if not d:raise HTTPException(404,"资料不存在")
    d["versions"]=[decode(x) for x in rows("SELECT * FROM document_versions WHERE document_id=? ORDER BY CASE WHEN id=? THEN 0 ELSE 1 END,rowid DESC",(ident,d['current_version_id']))]
    return d

class EvidenceInput(Strict):
    project_id:str
    version_id:str
    quote:str=Field(min_length=1,max_length=30000)
    note:str=Field(default="",max_length=3000)
    start_char:int|None=None

@app.get("/api/v1/evidence")
def evidence(project_id:str):
    return rows("SELECT e.*,d.title,d.url FROM evidence e JOIN document_versions v ON v.id=e.version_id JOIN documents d ON d.id=v.document_id WHERE e.project_id=? ORDER BY e.created_at DESC",(project_id,))

@app.post("/api/v1/evidence",status_code=201)
def create_evidence(p:EvidenceInput):
    d=one("SELECT v.* FROM document_versions v JOIN documents d ON d.id=v.document_id WHERE v.id=? AND d.project_id=?",(p.version_id,p.project_id))
    if not d:raise ValueError("文档版本不存在或不属于当前项目")
    start=p.start_char if p.start_char is not None else d["content"].find(p.quote)
    if start<0 or d["content"][start:start+len(p.quote)]!=p.quote:raise ValueError("摘录必须与选定版本原文完全一致")
    ident=uid("ev");execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)",(ident,p.project_id,p.version_id,p.quote,start,start+len(p.quote),p.note,now()))
    return one("SELECT * FROM evidence WHERE id=?",(ident,))

class ManuscriptInput(Strict):
    project_id:str
    kind:Literal["proposal","paper","patent","intelligence"]
    title:str=Field(min_length=1,max_length=500)

@app.get("/api/v1/manuscripts")
def manuscripts(project_id:str):return [decode(x) for x in rows("SELECT * FROM manuscripts WHERE project_id=? ORDER BY updated_at DESC",(project_id,))]

@app.post("/api/v1/manuscripts",status_code=201)
def create_manuscript(p:ManuscriptInput):
    require_project(p.project_id);ident=uid("ms");content=jobs.manuscript_template(p.kind,p.title);meta={"status":"draft","evidence_ids":[]}
    with connect() as c:
        c.execute("INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)",(ident,p.project_id,p.kind,p.title,content,1,dump(meta),now(),now()))
        c.execute("INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)",(uid("mv"),ident,1,content,dump(meta),now()))
    return decode(one("SELECT * FROM manuscripts WHERE id=?",(ident,)))

class ManuscriptEdit(Strict):
    content:str=Field(max_length=1000000)
    revision:int=Field(ge=1)
    evidence_ids:list[str]=Field(default_factory=list,max_length=50)

@app.patch("/api/v1/manuscripts/{ident}")
def edit_manuscript(ident:str,p:ManuscriptEdit):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        m=c.execute("SELECT * FROM manuscripts WHERE id=?",(ident,)).fetchone()
        if not m:raise HTTPException(404,"稿件不存在")
        if p.revision!=m["revision"]:raise HTTPException(409,"稿件已更新，请刷新后再保存")
        for eid in p.evidence_ids:
            if not c.execute("SELECT 1 FROM evidence WHERE id=? AND project_id=?",(eid,m["project_id"])).fetchone():raise ValueError("证据不属于当前项目")
        meta=json.loads(m["metadata"]);meta.update(evidence_ids=p.evidence_ids,status="draft",edited_at=now())
        revision=p.revision+1
        c.execute("UPDATE manuscripts SET content=?,revision=?,metadata=?,updated_at=? WHERE id=?",(p.content,revision,dump(meta),now(),ident))
        c.execute("INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)",(uid("mv"),ident,revision,p.content,dump(meta),now()))
    return decode(one("SELECT * FROM manuscripts WHERE id=?",(ident,)))

@app.get("/api/v1/manuscripts/{ident}/versions")
def manuscript_versions(ident:str):return [decode(x) for x in rows("SELECT * FROM manuscript_versions WHERE manuscript_id=? ORDER BY revision DESC",(ident,))]

class GenerateInput(Strict):
    revision:int=Field(ge=1)
    instruction:str=Field(default="",max_length=16000)
    evidence_ids:list[str]=Field(default_factory=list,max_length=50)

@app.post("/api/v1/manuscripts/{ident}/generate",status_code=202)
def generate(ident:str,p:GenerateInput,idempotency_key:str|None=Header(default=None)):
    m=one("SELECT * FROM manuscripts WHERE id=?",(ident,))
    if not m:raise HTTPException(404,"稿件不存在")
    if m["revision"]!=p.revision:raise HTTPException(409,"稿件版本已变化，请先刷新")
    for eid in p.evidence_ids:
        if not one('SELECT id FROM evidence WHERE id=? AND project_id=?',(eid,m['project_id'])):raise ValueError('证据不属于当前项目')
    return jobs.submit(m["project_id"],"write",{"manuscript_id":ident,"base_revision":p.revision,"instruction":p.instruction,"evidence_ids":p.evidence_ids},idempotency_key)

class ExportInput(Strict):
    format:Literal["docx","markdown","latex","pdf"]="docx"
    revision:int=Field(ge=1)

@app.post("/api/v1/manuscripts/{ident}/export",status_code=202)
def export(ident:str,p:ExportInput,idempotency_key:str|None=Header(default=None)):
    m=one("SELECT * FROM manuscripts WHERE id=?",(ident,))
    if not m:raise HTTPException(404,"稿件不存在")
    return jobs.submit(m["project_id"],"export",{"manuscript_id":ident,**p.model_dump()},idempotency_key)

@app.get("/api/v1/jobs")
def job_list(project_id:str):return [decode(x) for x in rows("SELECT * FROM jobs WHERE project_id=? ORDER BY created_at DESC LIMIT 150",(project_id,))]

@app.get("/api/v1/jobs/{ident}")
def job_detail(ident:str):
    job=decode(one("SELECT * FROM jobs WHERE id=?",(ident,)))
    if not job:raise HTTPException(404,"任务不存在")
    job["logs"]=rows("SELECT * FROM job_logs WHERE job_id=? ORDER BY seq DESC LIMIT 80",(ident,))
    return job

@app.post("/api/v1/jobs/{ident}/cancel")
def cancel(ident:str):
    with connect() as c:
        c.execute("UPDATE jobs SET status=CASE WHEN status='RUNNING' THEN 'CANCEL_REQUESTED' ELSE 'CANCELED' END,updated_at=? WHERE id=? AND status IN ('RUNNING','QUEUED','WAITING_INPUT')",(now(),ident))
    autopilot.sync_job_status(ident)
    return job_detail(ident)

@app.delete("/api/v1/jobs/{ident}")
def delete_job(ident:str,project_id:str):
    """删除任务及其产出（文件、数据集、日志、工作流留痕）；活动任务需先取消。"""
    return purge.delete_job(project_id,ident)

@app.post("/api/v1/jobs/{ident}/retry")
def retry(ident:str):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        pending=c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('QUEUED','RUNNING','WAITING_INPUT')").fetchone()[0]
        if pending>=jobs.MAX_PENDING_JOBS:raise jobs.QueueFull('任务队列已满，请先完成或取消已有任务')
        updated=c.execute("UPDATE jobs SET status='QUEUED',error=NULL,result='{}',progress=0,phase='等待重新执行',updated_at=? WHERE id=? AND status IN ('FAILED','CANCELED','WAITING_INPUT')",(now(),ident)).rowcount
        if not updated:raise HTTPException(409,'当前状态不能恢复或重试')
    autopilot.sync_job_status(ident)
    return job_detail(ident)

@app.get("/api/v1/jobs/{ident}/events")
async def events(ident:str,request:Request):
    async def stream():
        previous=""
        for _ in range(600):
            if await request.is_disconnected():return
            job=decode(one("SELECT * FROM jobs WHERE id=?",(ident,)))
            if not job:return
            value=dump(job)
            if value!=previous:
                yield "event: job.status\ndata: "+value+"\n\n";previous=value
            if job["status"] in {"SUCCEEDED","FAILED","CANCELED","WAITING_INPUT"}:return
            await asyncio.sleep(1)
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache"})

@app.get("/api/v1/simulation/scenes")
def scene_list():
    directory=ROOT/"engines/simulation/scenes"
    result=[]
    for path in sorted(directory.glob("*.json")):
        try:
            data=json.loads(path.read_text("utf-8-sig"));result.append({"id":path.name,"name":data.get("name",path.stem),"frames":data.get("frames",{}).get("n",1),"modalities":["ir" if k=="ir_camera" else k for k in data.get("sensors",{}).keys()]})
        except (ValueError,AttributeError):pass
    result.sort(key=lambda x:0 if x["id"]=="platform_demo.json" else 1)
    return result

class SimInput(Strict):
    project_id:str
    name:str=""
    scene:str
    mode:Literal["preview","batch"]="preview"
    frames:int=Field(default=2,ge=1,le=1000)
    seed:int=Field(default=42,ge=0,le=2147483647)
    modalities:list[Literal["optical","ir","radar","sar","lidar"]]=Field(default_factory=lambda:["ir","lidar"],min_length=1,max_length=5)
    timeout_seconds:int=Field(default=3600,ge=30,le=7200)

@app.post("/api/v1/simulation-jobs",status_code=202)
def create_sim(p:SimInput,idempotency_key:str|None=Header(default=None)):
    if p.mode=="preview" and p.frames>16:raise ValueError("预览最多 16 帧，批量请切换任务模式")
    selected=next((s for s in scene_list() if s["id"]==p.scene),None)
    if not selected:raise ValueError("请从复制后的场景目录选择场景")
    missing=set(p.modalities)-set(selected["modalities"])
    if missing:raise ValueError("当前场景未配置这些模态："+", ".join(sorted(missing)))
    return jobs.submit(p.project_id,"simulate",p.model_dump(exclude={"project_id"}),idempotency_key)

@app.get("/api/v1/datasets")
def dataset_list(project_id:str):return [decode(x) for x in rows("SELECT * FROM datasets WHERE project_id=? ORDER BY created_at DESC",(project_id,))]

class ExperimentInput(Strict):
    project_id:str
    name:str=Field(min_length=1,max_length=200)
    dataset_id:str|None=None
    code_version:str=""
    parameters:dict=Field(default_factory=dict)
    metrics:dict=Field(default_factory=dict)
    notes:str=""

@app.get("/api/v1/experiments")
def experiments(project_id:str):return [decode(x) for x in rows("SELECT * FROM experiments WHERE project_id=? ORDER BY created_at DESC",(project_id,))]

@app.post("/api/v1/experiments",status_code=201)
def create_experiment(p:ExperimentInput):
    require_project(p.project_id)
    if p.dataset_id and not one("SELECT id FROM datasets WHERE id=? AND project_id=?",(p.dataset_id,p.project_id)):raise ValueError("数据集不属于当前项目")
    ident=uid("exp");meta=p.model_dump(exclude={"project_id","name"});meta["verification_status"]="user_reported"
    execute("INSERT INTO experiments VALUES(?,?,?,?,?)",(ident,p.project_id,p.name,dump(meta),now()))
    return decode(one("SELECT * FROM experiments WHERE id=?",(ident,)))

@app.get("/api/v1/artifacts")
def artifacts(project_id:str):
    return [decode(x) for x in rows("SELECT id,project_id,job_id,name,kind,size,sha256,metadata,created_at FROM artifacts WHERE project_id=? ORDER BY created_at DESC",(project_id,))]

@app.get("/api/v1/artifacts/{ident}/download")
def download(ident:str,inline:bool=False):
    a=one("SELECT * FROM artifacts WHERE id=?",(ident,))
    if not a:raise HTTPException(404,"文件不存在")
    path=Path(a["path"]).resolve()
    if not path.is_relative_to(RUNTIME) or not path.is_file():raise HTTPException(404,"文件已丢失")
    if a['kind']=='bundle':return deliveries.artifact_download(decode(a))
    if inline and a["kind"]=="preview":return FileResponse(path)
    return FileResponse(path,filename=a["name"],content_disposition_type="attachment")

@app.get("/api/v1/system/engines")
def engines():
    return [{"id":name,"available":(ROOT/"engines"/name).exists(),"path":str(ROOT/"engines"/name)} for name in ["simulation","sourcing","Scrapling","proposal-generator-cn","paper-writing","patent-china"]]

app.include_router(portfolio.router)
app.include_router(deliveries.router)
app.include_router(research_runs.router)
app.include_router(workflows.router)
app.include_router(autopilot.router)
app.include_router(authoring_tools.router)
app.include_router(authoring_visuals.router)
app.include_router(intel_hub.router)
app.include_router(weapons.router)
app.include_router(collect_plan.router)
app.include_router(daily_cycle.router)
app.include_router(portal.router)
app.include_router(data_catalog.router)
app.include_router(intelligence_content.router)
app.include_router(simulation_studio.router)
app.include_router(space_research.router, prefix='/api/v1')

dist=ROOT/"apps/web/dist"
if dist.exists():
    app.mount("/",StaticFiles(directory=dist,html=True),name="frontend")
