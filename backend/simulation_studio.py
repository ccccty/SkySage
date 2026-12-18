"""Same-origin bridge to the complete original studio, using persistent platform jobs."""
import importlib.util,json,sys,threading,time,shutil,re,os
from datetime import datetime,timezone
from pathlib import Path
from functools import lru_cache
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import FileResponse,Response,JSONResponse
from . import core

router=APIRouter(tags=['原版仿真工作台'])
ENGINE=core.ROOT/'engines/simulation'
if str(ENGINE) not in sys.path:sys.path.insert(0,str(ENGINE))

def base_url(pid):return '/api/v1/simulation-native/'+pid

def allowed_path(raw,roots):
    raw=str(raw)
    if raw.startswith(('\\\\','//')):raise ValueError('不允许网络路径')
    path=Path(raw).resolve()
    if not any(path.is_relative_to(Path(r).resolve()) for r in roots):raise ValueError('只允许使用平台内的副本和资产')
    return path

def validate_paths(value):
    if isinstance(value,dict):
        for v in value.values():validate_paths(v)
    elif isinstance(value,list):
        for v in value:validate_paths(v)
    elif isinstance(value,str):
        if value.startswith(('http:','https:','file:','\\\\','//')):raise ValueError('仿真资产须为平台本地副本')
        if Path(value).is_absolute() or '..' in value.replace('\\','/').split('/'):
            allowed_path(value,[ENGINE,core.RUNTIME,core.ROOT/'成果库'])

def run_dir(pid,jid):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',jid):return None
    row=core.decode(core.one('SELECT * FROM jobs WHERE id=? AND project_id=? AND kind=?',(jid,pid,'simulate')))
    if row:
        path=core.FILES/jid/str(row['attempt'])/'products'
        if path.is_dir():return str(path)
    if jid.startswith('existing_'):
        from .portfolio import catalog
        ds=next((x for x in catalog()['items'] if x['kind']=='dataset'),None)
        domain=jid[len('existing_'):]
        if ds and domain in {'air_plane','ground_vehicle','sea_ship'}:
            path=core.ROOT/'成果库'/ds['id']/domain
            if path.is_dir():return str(path)
    return None

@lru_cache(maxsize=128)
def studio(pid,runtime):
    # Separate native globals per project, without touching copied engine source.
    name='simkit.tq_'+pid
    spec=importlib.util.spec_from_file_location(name,ENGINE/'simkit/studio.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    area=Path(runtime)/'studio'/pid;area.mkdir(parents=True,exist_ok=True)
    mod.TMP=str(area/'tmp');mod.RUNS=str(area/'runs');mod.RECIPES=str(area/'recipes');mod._KNOWN_OUT=str(area/'known.json')
    for folder in [mod.TMP,mod.RUNS,mod.RECIPES]:Path(folder).mkdir(exist_ok=True)
    for src in (ENGINE/'configs/recipes').glob('*.json'):
        target=Path(mod.RECIPES)/src.name
        if not target.exists():shutil.copy2(src,target)
    mod._run_dir=lambda jid:run_dir(pid,jid)
    mod._tq_lock=threading.RLock()
    return mod

def compose(pid,body):
    mod=studio(pid,str(core.RUNTIME));body=json.loads(core.dump(body))
    # Generation destinations are owned by persistent jobs, not form paths.
    body.pop('out_dir',None);body.pop('output_dir',None);validate_paths(body)
    with mod._tq_lock:
        q=mod._parse(body);cfg=mod._compose(q,mod._load_scene(q['scene_path']));mod._abs_models(cfg);validate_paths(cfg)
    return mod,q,cfg

def as_job(j):
    p=j['payload'];total=p.get('frames',1);state={'QUEUED':'queued','RUNNING':'running','CANCEL_REQUESTED':'running','SUCCEEDED':'done','FAILED':'failed','CANCELED':'cancelled','WAITING_INPUT':'failed'}.get(j['status'],'failed')
    end=datetime.now(timezone.utc) if state in {'queued','running'} else datetime.fromisoformat(j['updated_at']);seconds=max(0,(end-datetime.fromisoformat(j['created_at'])).total_seconds())
    measured=core.one("""
        SELECT json_extract(data,'$.metrics.frames') AS frames FROM research_events
        WHERE run_id=? AND attempt=? AND json_extract(data,'$.metrics.frames') IS NOT NULL
        ORDER BY seq DESC LIMIT 1
    """,(j['id'],j['attempt']))
    done=measured['frames'] if measured else total if state=='done' and j.get('result',{}).get('dataset_id') else 0
    return {'id':j['id'],'name':p.get('name') or p.get('scene'),'state':state,'out':str(core.FILES/j['id']/str(j['attempt'])/'products'),'done':done,'total':total,'seconds':round(seconds,1),'error':j['error'],'error_line':j['error'],'log':[r['message'] for r in reversed(core.rows('SELECT message FROM job_logs WHERE job_id=? ORDER BY seq DESC LIMIT 40',(j['id'],)))],'config':p.get('_scene_config',{}),'meta':{'frames':total,'sensors':p.get('modalities',[]),'preview':p.get('mode')=='preview'}}

def rewrite(value,pid):
    if isinstance(value,str) and value.startswith('/api/'):return base_url(pid)+value[4:]
    if isinstance(value,list):return [rewrite(x,pid) for x in value]
    if isinstance(value,dict):return {k:rewrite(v,pid) for k,v in value.items()}
    return value

@router.get('/native-sim/{pid}/{asset:path}')
def ui(pid:str,asset:str):
    core.require_project(pid)
    if asset not in {'index.html','app.js','align.js','bench.js','app.css'}:raise HTTPException(404)
    path=ENGINE/'studio'/asset;text=path.read_text('utf-8')
    if asset=='index.html':
        text=text.replace('</head>','<link rel="stylesheet" href="/sim-workbench.css"></head>')
        text=text.replace('id="outputDir"','id="outputDir" readonly').replace('id="browseBtn"','id="browseBtn" disabled')
        text=text.replace('填写本机文件夹路径，服务器会把数据集写到这里；留空则用默认：','由平台为每次任务创建独立目录，实际输出请看任务和数据集记录。工作区：')
        text=text.replace('例如 D:\\textures\\background.jpg','填写平台副本内的背景图路径')
        text=text.replace('后端在服务器进程里读取这个路径；浏览器选中的文件只做本地预览，不会上传。','背景须放在平台副本或资产目录内。浏览器选图仅作本地预览，不会上传；原始目录不会被读取。')
    if asset.endswith('.js'):
        text=text.replace('"/api/','"'+base_url(pid)+'/').replace("'/api/","'"+base_url(pid)+'/')
        text=text.replace('var API = "/api";','var API = '+json.dumps(base_url(pid))+';')
    return Response(text,media_type='text/html' if asset.endswith('.html') else 'text/css' if asset.endswith('.css') else 'application/javascript')

@router.get('/api/v1/simulation-native/{pid}/{endpoint:path}',operation_id='native_simulation_get')
@router.post('/api/v1/simulation-native/{pid}/{endpoint:path}',operation_id='native_simulation_post')
async def dispatch(pid:str,endpoint:str,request:Request):
    # Native helpers include CPU work and disk reads; keep them off the event loop.
    from starlette.concurrency import run_in_threadpool
    body=await request.json() if request.method=='POST' else {}
    return await run_in_threadpool(handle,pid,endpoint,request.method,body,dict(request.query_params))

def handle(pid,ep,method,body,params):
    from . import jobs
    core.require_project(pid);mod=studio(pid,str(core.RUNTIME))
    try:
        if method=='GET':
            if ep=='presets':
                data=mod.Handler._get_presets(None);data['default_out']=str(core.FILES)
                for sensor in data['sensors']:
                    if sensor['key']=='sar':sensor['note']='合成孔径成像，支持 X / C / Ku 波段'
            elif ep=='scenes':data=mod._scenes()
            elif ep=='assets':data=mod._assets_payload()
            elif ep=='backdrops':data=mod._backdrops_payload()
            elif ep=='ecm-kinds':data=mod._ecm_kinds_payload()
            elif ep=='recipes':data={'recipes':mod._list_recipes()}
            elif ep=='browse':
                root=Path(mod.RUNS);raw=params.get('path') or str(root)
                path=allowed_path(raw,[Path(mod.RUNS).parent]);path=path if path.is_dir() else path.parent
                data={'path':str(path),'requested':str(raw),'exists':Path(raw).exists(),'isdir':Path(raw).is_dir(),'parent':str(path.parent if path!=Path(mod.RUNS).parent else path),'dirs':mod._subdirs(str(path)),'writable':True}
            elif ep=='jobs':data={'jobs':[as_job(core.decode(j)) for j in core.rows("SELECT * FROM jobs WHERE project_id=? AND kind='simulate' ORDER BY created_at DESC LIMIT 100",(pid,))]}
            elif ep.startswith('job/'):
                j=core.decode(core.one("SELECT * FROM jobs WHERE id=? AND project_id=? AND kind='simulate'",(ep[4:],pid)))
                if not j:raise HTTPException(404,'任务不存在')
                data=as_job(j)
            elif ep=='datasets':
                data={'datasets':[{'id':d['job_id'],'dir':d['metadata'].get('output_path'),'frames':d['metadata'].get('frames'),'modalities':d['metadata'].get('modalities',[]),'ok':d['status']!='QUALITY_FAILED','size_mb':round(d['metadata'].get('bytes',0)/1048576,1)} for d in [core.decode(x) for x in core.rows('SELECT * FROM datasets WHERE project_id=? ORDER BY created_at DESC',(pid,))]]}
                for domain in ['air_plane','ground_vehicle','sea_ship']:
                    if run_dir(pid,'existing_'+domain):data['datasets'].append({'id':'existing_'+domain,'frames':5,'modalities':['optical','ir','radar'],'ok':True,'size_mb':0,'source':'已有成果副本，未复核'})
            elif ep.startswith('dataset/'):data=mod._dataset_info(ep[8:],params.get('variant'))
            elif ep.startswith('align/'):data=mod._align_payload(ep[6:],max(0,int(params.get('from',0))),max(1,min(40,int(params.get('frames',20)))))
            elif ep.startswith('img/'):
                jid,_,rel=ep[4:].partition('/');root=run_dir(pid,jid)
                if not root:raise HTTPException(404)
                path=allowed_path(str(Path(root)/rel),[root])
                if not path.is_file():raise HTTPException(404)
                permitted={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.json':'application/json','.ply':'application/octet-stream'}
                if path.suffix.lower() not in permitted:raise HTTPException(422,'此类型请从成果中心下载')
                return FileResponse(path,media_type=permitted[path.suffix.lower()])
            elif ep.startswith('backdrop/'):
                from simkit import scenegen
                path=allowed_path(str(Path(scenegen.BACKDROP_DIR)/ep[9:]),[scenegen.BACKDROP_DIR])
                if not path.is_file() or path.suffix.lower() not in {'.jpg','.jpeg','.png'}:raise HTTPException(404)
                return FileResponse(path)
            else:raise HTTPException(404,'未知仿真接口')
        else:
            if not isinstance(body,dict):raise ValueError('需要 JSON 对象')
            if ep=='trajectory/smooth':data=mod._trajectory_smooth(body)
            elif ep=='recipe/save':
                validate_paths(body)
                with mod._tq_lock:path=mod._save_recipe(body.get('name'),body.get('recipe'))
                data={'ok':True,'path':path,'recipes':mod._list_recipes()}
            elif ep=='recipe/load':
                rec=mod._load_recipe(body.get('name'));data={'recipe':rec,'form':mod._recipe_to_form(rec)}
            elif ep.startswith('job/') and ep.endswith('/cancel'):
                jid=ep.split('/')[1]
                if not core.one("SELECT id FROM jobs WHERE id=? AND project_id=? AND kind='simulate'",(jid,pid)):raise HTTPException(404)
                core.execute("UPDATE jobs SET status=CASE WHEN status='RUNNING' THEN 'CANCEL_REQUESTED' ELSE 'CANCELED' END WHERE id=? AND status IN ('RUNNING','QUEUED','WAITING_INPUT')",(jid,))
                data=as_job(core.decode(core.one('SELECT * FROM jobs WHERE id=?',(jid,))))
            elif ep=='bench':
                sensor=body.get('sensor','ir')
                if sensor not in mod.SENSOR_KEYS:raise ValueError('未知传感器')
                ladder=sorted({max(1,min(16,int(w))) for w in body.get('workers',[1,2,4])})[:4]
                j=jobs.submit(pid,'simulation.benchmark',{'sensor':sensor,'workers':ladder or [1]})
                deadline=time.monotonic()+190
                while time.monotonic()<deadline:
                    row=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
                    if row['status'] in {'SUCCEEDED','FAILED','CANCELED'}:break
                    time.sleep(.3)
                if row['status']!='SUCCEEDED':raise ValueError('性能检测未完成或失败，请查看任务：'+j['id'])
                data=row['result']
            elif ep in {'plan','preflight','estimate','still','preview','generate','place'}:
                mod,q,cfg=compose(pid,body)
                if ep=='plan':data=mod._plan_payload(q,cfg)
                elif ep=='preflight':data=mod._preflight_payload(q)
                elif ep=='estimate':data=mod._estimate_payload(q)
                else:
                    frames=1 if ep in {'still','place'} else min(8,q['frames']) if ep=='preview' else q['frames']
                    if ep=='place':
                        for v in cfg.get('clip',{}).get('views',[]):
                            ratio=min(1,480/max(1,v.get('width',640)));v['width']=max(64,int(v.get('width',640)*ratio));v['height']=max(64,int(v.get('height',480)*ratio))
                        for key in ('optical','ir_camera'):
                            if key in cfg.get('sensors',{}):cfg['sensors'][key].update(width=320,height=240)
                    payload={'scene':q['scene'],'name':q['name'] or q['scene'],'frames':frames,'seed':q['seed'],'mode':'batch' if ep=='generate' else 'preview','modalities':q['sensors'],'workers':min(q['workers'],frames) if ep=='generate' else 1,'timeout_seconds':7200,'_scene_config':cfg,'_studio_form':body}
                    j=jobs.submit(pid,'simulate',payload);data=as_job(j)
                    if ep=='place':
                        # Same controlled queue, cancellation and timeout as full renders.
                        deadline=time.monotonic()+180
                        while time.monotonic()<deadline:
                            row=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
                            if row['status'] in {'SUCCEEDED','FAILED','CANCELED','WAITING_INPUT'}:break
                            time.sleep(.3)
                        if row['status']!='SUCCEEDED':raise ValueError('布局预览尚未完成或失败，请在任务中心查看：'+j['id'])
                        root=Path(run_dir(pid,j['id']));images=list(root.glob('images/preview/*.png')) or list(root.glob('images/*/*.png'))
                        if not images:raise ValueError('布局预览没有图像')
                        data={'ok':True,'url':'/api/img/'+j['id']+'/'+images[0].relative_to(root).as_posix(),'seconds':0,'sensor':q['sensors'][0],'size':[320,240]}
            else:raise HTTPException(404,'未知仿真接口')
        if data is None:raise HTTPException(404,'没有此数据集')
        return JSONResponse(rewrite(mod._jsonable(data),pid))
    except mod.BadRequest as e:return JSONResponse({'error':str(e)},status_code=422)
    except ValueError as e:return JSONResponse({'error':str(e)},status_code=422)
