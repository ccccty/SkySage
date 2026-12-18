"""Create repeatable, hash-checked local snapshots. Original files are read only."""
from pathlib import Path
import hashlib,json,shutil,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.core import ROOT,file_hash,now

SOURCES=[('dataset',Path(r'D:\work\多模态数据集生成\dataest\海陆空1109v1')),
 ('paper',Path(r'D:\资产_产出\工作流\论文产出')),('proposal',Path(r'D:\资产_产出\工作流\项目书产出')),
 ('patent',Path(r'D:\资产_产出\工作流\专利产出'))]
ALLOWED={'.md','.txt','.pdf','.docx','.doc','.tex','.bib','.cls','.sty','.png','.jpg','.jpeg','.webp','.json','.yaml','.xlsx','.drawio','.zip'}
def main():
    dest=ROOT/'成果库';dest.mkdir(exist_ok=True);items=[];skipped=[]
    for kind,source in SOURCES:
        if not source.exists():skipped.append(str(source));continue
        groups=[source] if kind=='dataset' else sorted(p for p in source.iterdir() if p.is_dir() and not p.name.startswith(('.','_')))
        for group in groups:
            ident='pf_'+hashlib.sha256((kind+'/'+group.name).encode()).hexdigest()[:16];files=[]
            for src in sorted(group.rglob('*')):
                if not src.is_file() or src.is_symlink():continue
                rel=src.relative_to(group)
                if any(x.startswith(('.','__')) for x in rel.parts) or any(x in {'node_modules','_preview','env','.venv'} for x in rel.parts):continue
                if kind!='dataset' and src.suffix.lower() not in ALLOWED:continue
                if src.stem.startswith(('_tmp','tmp_')):continue
                target=dest/ident/rel;target.parent.mkdir(parents=True,exist_ok=True)
                digest=file_hash(src)
                if not target.exists() or file_hash(target)!=digest:shutil.copy2(src,target)
                if file_hash(target)!=digest:raise RuntimeError('复制校验失败: '+str(src))
                files.append({'id':'f_'+hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16],'name':src.name,'relative':rel.as_posix(),'snapshot':target.relative_to(dest).as_posix(),'size':src.stat().st_size,'sha256':digest,'ext':src.suffix.lower()})
            if not files:continue
            docs=[f for f in files if f['ext'] in {'.docx','.pdf'}]
            mainfiles=sorted(docs,key=lambda f:(len(Path(f['relative']).parts),any(w in f['name'] for w in ['核实','模板','预览']),-f['size']))
            covers=[f['id'] for f in files if f['ext'] in {'.png','.jpg','.jpeg'} and (f['name'].startswith('contact_') or kind!='dataset')][:6]
            title=Path(mainfiles[0]['name']).stem if group.name.lower() in {'xxx','test','untitled'} and mainfiles else group.name
            status='已有成果 · 未经平台复核' if docs or kind=='dataset' else '已有研究材料 · 未见成品文档'
            items.append({'id':ident,'kind':kind,'title':title,'source':str(group),'files':files,'file_count':len(files),'bytes':sum(f['size'] for f in files),'main_file':mainfiles[0]['id'] if mainfiles else next((f['id'] for f in files if f['name']=='README.md'),files[0]['id']),'covers':covers,'status':status,'copied_at':now()})
    out={'version':1,'imported_at':now(),'items':items,'links':[{'title':'RGB / SAR / LiDAR 仿真在线演示','url':'https://ccccty.github.io/RGB_SAR_LIDAR_SIMU/','description':'你已有的公开演示，点击在新窗口打开。'}],'missing_sources':skipped}
    temp=dest/'catalog.tmp';temp.write_text(json.dumps(out,ensure_ascii=False,indent=2),'utf-8');temp.replace(dest/'catalog.json')
    print(json.dumps({'items':len(items),'files':sum(x['file_count'] for x in items),'bytes':sum(x['bytes'] for x in items),'missing':skipped},ensure_ascii=False))
if __name__=='__main__':main()
