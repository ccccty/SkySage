"""Inspect real Word/PDF/draw.io delivery archives in an isolated QA runtime."""
import io,json,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from backend import core,main

def main_check():
    if core.RUNTIME==core.ROOT/'runtime':raise RuntimeError('请将 TQ_RUNTIME 指向已有的 audit 验收目录')
    client=TestClient(main.app)
    originals={a['path']:core.file_hash(a['path']) for a in core.rows("SELECT path FROM artifacts WHERE kind='bundle'")}
    response=client.get('/api/v1/deliveries?project_id=prj_visuals_qa')
    assert response.status_code==200,response.text
    cards=response.json();assert {c['kind'] for c in cards}=={'proposal','paper','patent'}
    report=[]
    for card in cards:
        assert card['formats']==['Word','PDF','draw.io','配图'],card
        response=client.get(card['download_url']);assert response.status_code==200,response.text
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            names=archive.namelist()
            assert len(names)==card['file_count']
            assert all(name.startswith(('文书/','图源/','配图/')) for name in names)
            assert not any(name.endswith(('.md','.json','.tex','.log','.zip')) for name in names)
            from docx import Document
            from pypdf import PdfReader
            word=Document(io.BytesIO(archive.read(next(n for n in names if n.endswith('.docx')))))
            pdf=PdfReader(io.BytesIO(archive.read(next(n for n in names if n.endswith('.pdf')))))
            assert len(word.paragraphs)>0 and len(pdf.pages)>0
            import xml.etree.ElementTree as ET
            for name in names:
                if name.endswith('.drawio'):assert ET.fromstring(archive.read(name)).tag=='mxfile'
        report.append({'kind':card['kind'],'revision':card['revision'],'formats':card['formats'],'files':names,'merged_export_count':card['source_count'],'download_status':response.status_code})
    assert all(core.file_hash(path)==digest for path,digest in originals.items())
    result={'passed':True,'original_bundles_unchanged':len(originals),'deliveries':report}
    (core.RUNTIME.parent/'delivery-acceptance.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main_check()
