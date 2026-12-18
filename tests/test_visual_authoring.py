import json,xml.etree.ElementTree as ET
from pathlib import Path
import pytest
from test_platform import client,run_job
from backend import core,authoring_visuals as v,rich_export,workflows

BODY='输入样本经过质量校验后形成可追溯输出。'
def spec():return {'figures':[{'title':'处理流程','anchor':BODY,'kind':'flowchart','nodes':[{'id':'a','label':'输入样本','source':'输入样本'},{'id':'b','label':'质量校验','source':'质量校验'},{'id':'c','label':'可追溯输出','source':'可追溯输出'}],'edges':[{'source':'a','target':'b'},{'source':'b','target':'c'}]}],'formulas':[{'latex':r'z=\frac{1}{N}\sum_{i=1}^{N}x_i','anchor':BODY,'purpose':'定义样本均值','variables':[{'symbol':'z','meaning':'均值'},{'symbol':'N','meaning':'样本数'},{'symbol':'x_i','meaning':'样本值'}]}],'gaps':[]}

def test_schema_rejects_invented_nodes_and_ambiguous_anchor():
    s=spec();s['figures'][0]['nodes'][0]['source']='不存在的输入'
    with pytest.raises(ValueError,match='追溯'):v.validate_spec('paper',BODY,v.Manifest.model_validate(s))
    with pytest.raises(ValueError,match='唯一'):v.validate_spec('paper',BODY+BODY,v.Manifest.model_validate(spec()))

@pytest.mark.parametrize('expression',[r'\input{C:/Windows/win.ini}',r'\write18{whoami}',r'\newcommand{\x}{1}',r'\href{https://example.org}{x}',r'\unknown{x}',r'^^5cinput{secret}'])
def test_math_commands_cannot_read_files_or_run_code(expression):
    with pytest.raises(ValueError):v.validate_math(expression)

def test_drawio_has_valid_ids_and_dag(tmp_path):
    s=v.Manifest.model_validate(spec());v.validate_spec('paper',BODY,s)
    p=tmp_path/'flow.drawio';v.drawio(s.figures[0],'paper',p);root=ET.parse(p)
    ids=[x.get('id') for x in root.findall('.//mxCell')];assert len(ids)==len(set(ids));assert ids[:2]==['0','1']
    s.figures[0].edges.append(v.Edge(source='c',target='a'))
    with pytest.raises(ValueError,match='无环'):v.validate_spec('paper',BODY,s)

def test_patent_step_count_order_and_no_branches():
    body='::: 权利要求书\n1. 一种处理方法：S1、输入样本；S2、质量校验；S3、可追溯输出。\n::: 说明书\n'+BODY+'\n::: 说明书附图'
    s=v.Manifest.model_validate(spec());v.validate_spec('patent',body,s)
    s.figures[0].edges.append(v.Edge(source='a',target='c'))
    with pytest.raises(ValueError,match='单列'):v.validate_spec('patent',body,s)
    with pytest.raises(ValueError):v.validate_math(r'\hat{x}=y','patent')

def test_word_equations_figures_and_captions_are_real(tmp_path):
    from PIL import Image
    Image.new('RGB',(500,200),'white').save(tmp_path/'flow.png')
    content='# 格式验收\n\n## 方法\n\n'+BODY+'\n\n![图1 处理流程](flow.png)\n\n$$\nz=\\frac{1}{N}\\sum_{i=1}^{N}x_i\n$$ (1)\n\n其中 $z$ 为均值，$N$ 为样本数，$x_i$ 为样本值。'
    src=tmp_path/'source.md';src.write_text(content,'utf-8');dest=tmp_path/'test.docx';rich_export.write(src,dest)
    result=rich_export.audit_docx(dest,content);assert result['status']=='PASS' and result['omml_count']==4 and result['drawing_count']==1
    from docx import Document
    doc=Document(dest);assert any(p.text=='图1 处理流程' for p in doc.paragraphs)
    assert doc.sections[0].page_width.cm==pytest.approx(21,abs=.01)
    assert any('(1)' in p.text for p in doc.paragraphs)

def test_latex_preserves_equations_and_embeds_safe_images():
    text=rich_export.latex('# 方法\n\n$$\nx=\\frac{a}{b}\n$$ (1)\n\n其中 $x$ 为比值。\n\n![图1 方法](assets/art_123.png)\n\n| A | B |\n|---|---|\n| 1 | 2 |')
    assert r'\frac{a}{b}' in text and r'\tag{1}' in text and r'\includegraphics' in text and r'p{0.430\linewidth}' in text
    assert r'\textbackslash{}frac' not in text
    with pytest.raises(ValueError):rich_export.latex('$$\\input{secret}$$')

def test_paper_extended_math_remains_editable(tmp_path):
    content='## 方法\n\n$$\n\\mathcal{L}=\\frac{1}{N}\\sum_{i=1}^{N}x_i\n$$ (1)\n\n其中 $N$ 为样本数。'
    v.validate_math(r'\mathcal{L}=x','paper')
    src=tmp_path/'paper.md';src.write_text(content,'utf-8');dest=tmp_path/'paper.docx'
    rich_export.write(src,dest,'paper')
    assert rich_export.audit_docx(dest,content)['status']=='PASS'

def test_visual_api_freezes_body_and_guards_project_version(client,monkeypatch):
    m=client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':'paper','title':'测试图式'}).json()
    client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':1,'content':BODY})
    r=client.post('/api/v1/manuscripts/'+m['id']+'/visuals',json={'revision':1});assert r.status_code==409
    r=client.post('/api/v1/manuscripts/'+m['id']+'/visuals',json={'revision':2,'spec':spec()});assert r.status_code==202
    monkeypatch.setattr(v,'enrich',lambda *args:(BODY+'\n\n候选图式',{'artifact_ids':[],'figure_count':0,'formula_count':0,'gaps':[]}))
    client.patch('/api/v1/manuscripts/'+m['id'],json={'revision':2,'content':'人工后续编辑'})
    result=run_job(r.json()['id']);assert result['status']=='SUCCEEDED' and result['result']['conflict']
    assert core.one('SELECT content FROM manuscripts WHERE id=?',(m['id'],))['content']=='人工后续编辑'

def test_full_workflow_calls_assets_compiler_at_assembly(client,monkeypatch):
    from backend import model_gateway
    m=client.post('/api/v1/manuscripts',json={'project_id':'prj_default','kind':'paper','title':'整流程图式'}).json()
    monkeypatch.setattr(model_gateway,'chat',lambda messages:('<正文>\n## 方法\n'+BODY+'\n</正文><核实>无</核实>',{}))
    calls=[]
    def enrich(kind,body,job,work,profile):calls.append(kind);return body+'\n图式编排已触发',{'artifact_ids':[],'gaps':[]}
    monkeypatch.setattr(v,'auto_enrich',enrich)
    j=client.post('/api/v1/manuscripts/'+m['id']+'/workflow',json={'revision':1}).json()
    assert run_job(j['id'])['status']=='SUCCEEDED' and calls==['paper']

def test_chapter_local_equation_numbers_and_references_become_global():
    first='关系见式（1）。\n\n$$\nx=a+b\n$$ (1)'
    second='另一关系见式 (1)。\n\n$$\ny=c+d\n$$ (1)'
    a,b=workflows.number_equations([first,second])
    assert '式（1）' in a and '$$ (1)' in a
    assert '式 (2)' in b and '$$ (2)' in b
    with pytest.raises(ValueError,match='重复公式编号'):workflows.number_equations([first+'\n\n'+first])
