"""Workbench-owned authoring runtimes, diagnostics and bounded page rendering."""
import json,sys
from pathlib import Path
from fastapi import APIRouter
from . import core

router=APIRouter(prefix='/api/v1/authoring-tools',tags=['图式与排版环境'])
def paths():
    root=core.ROOT/'tools'
    return {'drawio':root/'drawio/draw.io.exe','node':root/'node/node.exe','python':root/'python/python.exe','office':root/'office/node_modules/@deepseek-ai/libreoffice-kit/lib/cli.js','office_engine':root/'office/node_modules/@deepseek-ai/libreoffice-kit-win32-x64/bin/dsoffice.exe','koffi_native':root/'office/node_modules/@koromix/koffi-win32-x64','tectonic':root/'tectonic/tectonic.exe','fonts':root/'fonts'}

@router.get('')
def status():
    values=paths();manifest=core.ROOT/'tools/authoring-components.json'
    versions={r['package']:r['version'] for r in json.loads(manifest.read_text('utf-8')).get('records',[]) if r.get('package')} if manifest.exists() else {}
    result=[{'id':key,'path':str(path),'ready':path.exists(),'version':versions.get('@deepseek-ai/libreoffice-kit') if key.startswith('office') else None} for key,path in values.items()]
    for name in ['latex2mathml','docx','lxml','PIL']:
        from importlib.util import find_spec
        result.append({'id':name,'ready':find_spec(name) is not None,'path':'平台 Python 环境'})
    return {'components':result,'ready':all(x['ready'] for x in result),'selftest':read_selftest()}

def read_selftest():
    path=core.RUNTIME/'authoring-selftest.json'
    return json.loads(path.read_text('utf-8')) if path.exists() else None

@router.post('/selftest',status_code=202)
def selftest(project_id:str):
    from . import jobs
    return jobs.submit(project_id,'authoring.selftest',{})

def render_docx(job,source,work):
    from . import jobs
    p=paths();out=work/'pages'
    # Render the print layout, rather than the office editor's math/object boundaries.
    pdf=work/'print-preview.pdf'
    rc,converted,_=jobs.command(job,[p['node'],p['office'],'convert','--input',source.resolve(),'--output',pdf.resolve(),'--font-directory',p['fonts'],'--timeout-ms','120000'],core.ROOT,150)
    if rc or not pdf.is_file():raise ValueError('Word 打印版转换失败：'+converted[-1500:])
    args=[p['node'],p['office'],'render','--input',pdf.resolve(),'--output-dir',out.resolve(),'--font-directory',p['fonts'],'--timeout-ms','120000']
    rc,text,_=jobs.command(job,args,core.ROOT,150)
    pages=sorted(out.glob('*.png')) if out.is_dir() else []
    # Renderer may write tiles under page subdirectories.
    if not pages and out.is_dir():pages=sorted(out.rglob('*.png'))
    if rc or not pages:raise ValueError('Word 页面渲染失败：'+text[-1500:])
    return {'name':'document_page_render','status':'PASS','pages':len(pages),'paths':pages,'log':(converted+'\n'+text)[-6000:],'human_review':'NOT_RUN','mode':'office_print_pdf_to_page_images'}

def run_selftest(job,work):
    from . import authoring_visuals as v,jobs
    body='输入样本经过质量校验后形成可追溯输出。'
    spec={'figures':[{'title':'流程自检','anchor':body,'kind':'flowchart','nodes':[{'id':'a','label':'输入样本','source':'输入样本'},{'id':'b','label':'质量校验','source':'质量校验'},{'id':'c','label':'可追溯输出','source':'可追溯输出'}],'edges':[{'source':'a','target':'b'},{'source':'b','target':'c'}]}],'formulas':[{'latex':r'z=\frac{1}{N}\sum_{i=1}^{N}x_i','anchor':body,'purpose':'均值关系的格式验收','variables':[{'symbol':'z','meaning':'均值'},{'symbol':'N','meaning':'样本数'},{'symbol':'x_i','meaning':'第 i 个样本'}]}],'gaps':[]}
    content,manifest=v.compile_assets('paper',body,spec,job,work/'assets-test')
    source=work/'自检.md';source.write_text('# 图式环境自检\n\n'+content,'utf-8')
    from .security import safe_markdown_images
    source.write_text(safe_markdown_images(source.read_text('utf-8'),job['project_id'],work),'utf-8')
    dest=work/'自检.docx'
    rc,_,_=jobs.command(job,[sys.executable,'-m','backend.rich_export',source,dest],core.ROOT,90)
    if rc:raise ValueError('图式 Word 导出自检失败')
    check=render_docx(job,dest,work);pages=check.pop('paths')
    result={'passed':True,'at':core.now(),'manifest':manifest,'render':check,'artifact_ids':[core.artifact(job['project_id'],job['id'],dest,'document',{'selftest':True})]+[core.artifact(job['project_id'],job['id'],path,'preview',{'selftest':True}) for path in pages]}
    (core.RUNTIME/'authoring-selftest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
    return result
