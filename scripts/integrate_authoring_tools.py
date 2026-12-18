"""Copy installed publishing components into the workbench; never alter sources."""
import json,shutil,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import ROOT,file_hash,now

RUNTIME=Path(r'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1117-835-0_26.1117.835.0_x64__3k8sg7r9htsxt\dependencies')
DSH=Path(r'D:\work\deepseekherness\resources\app.asar.unpacked\dsh\node_modules')

def copy(src,dest):
    if src.is_dir():shutil.copytree(src,dest,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','.cache'))
    else:dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)

def main():
    tools=ROOT/'tools';records=[]
    for src,dest in [(Path(r'D:\devtools\drawio'),tools/'drawio'),(RUNTIME/'node/bin/node.exe',tools/'node/node.exe'),(RUNTIME/'native/poppler',tools/'poppler'),(Path(r'D:\devtools\fonts'),tools/'fonts')]:
        if not src.exists():raise RuntimeError('已安装组件缺失：'+str(src))
        copy(src,dest);records.append({'source':str(src),'copy':str(dest),'type':'directory' if src.is_dir() else 'file'})
    target=tools/'office/node_modules';target.mkdir(parents=True,exist_ok=True);seen=set()
    def package(name,parent=DSH):
        candidate=parent/name
        if not candidate.is_dir():
            for folder in [parent,*parent.parents]:
                cand=folder/'node_modules'/name
                if cand.is_dir():candidate=cand;break
        manifest=candidate/'package.json'
        if not manifest.is_file():raise RuntimeError('缺少依赖包：'+name)
        info=json.loads(manifest.read_text('utf-8'));identity=info['name']+'@'+info['version']
        if identity in seen:return
        seen.add(identity);copy(candidate,target/name)
        records.append({'package':info['name'],'version':info['version'],'source':str(candidate),'copy':str(target/name),'manifest_sha256':file_hash(manifest)})
        for dep in info.get('dependencies',{}):package(dep,candidate)
    for name in ['@deepseek-ai/libreoffice-kit','@deepseek-ai/libreoffice-kit-win32-x64','koffi','@koromix/koffi-win32-x64']:package(name)
    for pattern in ['simsun*','simhei*','simkai*','simfang*','msyh*','cambria*','times*','cour*']:
        for src in Path('C:/Windows/Fonts').glob(pattern):
            if src.is_file() and src.suffix.lower() in {'.ttf','.ttc','.otf'}:copy(src,tools/'fonts'/src.name)
    # Keep the already-installed project packages, with a local base interpreter.
    python=tools/'python';python.mkdir(exist_ok=True)
    for src in (RUNTIME/'python').iterdir():
        if src.is_file():copy(src,python/src.name)
    for name in ['DLLs','Lib']:
        shutil.copytree(RUNTIME/'python'/name,python/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('site-packages','__pycache__'))
    cfg=ROOT/'.venv/pyvenv.cfg'
    if cfg.exists():
        backup=ROOT/'.venv/pyvenv.pre-integrated.cfg'
        if not backup.exists():shutil.copy2(cfg,backup)
        content=cfg.read_text('utf-8')
        import re
        content=re.sub(r'^home = .*$',lambda m:'home = '+str(python),content,flags=re.M)
        content=re.sub(r'^executable = .*$',lambda m:'executable = '+str(python/'python.exe'),content,flags=re.M)
        cfg.write_text(content,'utf-8')
    records.append({'component':'python','copy':str(python),'version':sys.version.split()[0]})
    from xml.sax.saxutils import escape
    font_dir=tools/'fonts';cache_dir=ROOT/'runtime/tool-state/fontconfig-cache';cache_dir.mkdir(parents=True,exist_ok=True)
    (font_dir/'fonts.conf').write_text('<?xml version="1.0"?>\n<fontconfig><dir>'+escape(font_dir.as_posix())+'</dir><cachedir>'+escape(cache_dir.as_posix())+'</cachedir></fontconfig>','utf-8')
    (tools/'authoring-components.json').write_text(json.dumps({'copied_at':now(),'records':records},ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps({'packages':len(seen),'components':len(records),'location':str(tools)},ensure_ascii=False))
if __name__=='__main__':main()
