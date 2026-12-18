"""Actual diagram, editable-math, Word/PDF and page-layout integration checks."""
import json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,jobs

BODY='输入样本经过质量校验后形成可追溯输出。'
SYSTEM='样本接收单元将输入交给校验单元，由输出单元形成结果。'
def spec(patent=False):
    figures=[{'title':'样本处理流程','anchor':BODY,'kind':'flowchart','nodes':[{'id':'a','label':'输入样本','source':'输入样本'},{'id':'b','label':'质量校验','source':'质量校验'},{'id':'c','label':'可追溯输出','source':'可追溯输出'}],'edges':[{'source':'a','target':'b'},{'source':'b','target':'c'}]}]
    if patent:figures.append({'title':'系统结构','anchor':SYSTEM,'kind':'block_diagram','nodes':[{'id':'a','label':'样本接收单元','source':'样本接收单元'},{'id':'b','label':'校验单元','source':'校验单元'},{'id':'c','label':'输出单元','source':'输出单元'}],'edges':[{'source':'a','target':'b'},{'source':'b','target':'c'}]})
    return {'figures':figures,'formulas':[{'latex':r'z=\frac{1}{N}\sum_{i=1}^{N}x_i','anchor':BODY,'purpose':'定义样本均值','variables':[{'symbol':'z','meaning':'均值'},{'symbol':'N','meaning':'样本数'},{'symbol':'x_i','meaning':'第 i 个样本值'}]}],'gaps':[]}

def execute(j):
    core.execute("UPDATE jobs SET status='RUNNING',attempt=attempt+1 WHERE id=?",(j['id'],));jobs.run_job(core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],))))
    row=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
    if row['status']!='SUCCEEDED':
        for entry in core.rows('SELECT message FROM job_logs WHERE job_id=?',(j['id'],)):print(entry['message'][-2000:],flush=True)
        raise RuntimeError(row['error'])
    return row

def main():
    if core.RUNTIME==core.ROOT/'runtime':raise RuntimeError('请设置 TQ_RUNTIME 到 audit 目录，不能将样例写入生产数据')
    core.init();pid='prj_visuals_qa'
    if not core.one('SELECT id FROM projects WHERE id=?',(pid,)):core.execute('INSERT INTO projects VALUES(?,?,?,?)',(pid,'图式导出验收','仅测试排版，不作为研究结论。',core.now()))
    records=[]
    for kind in ['proposal','paper','patent']:
        title='图式与公式格式验收 '+kind
        body='# '+title+'\n\n## 研究目标\n\n验证图像与公式的输出格式。\n\n## 方法\n\n'+BODY+'\n\n## 实验与结论\n\n这里只验证软件输出格式，不报告研究实验结果。'
        if kind=='patent':body='::: 摘要\n\n一种样本处理方法。\n\n::: 摘要附图\n\n::: 权利要求书\n\n1. 一种样本处理方法，包括：S1、输入样本；S2、质量校验；S3、可追溯输出。\n\n2. 一种处理装置，包括样本接收单元、校验单元和输出单元。\n\n::: 说明书\n\n# '+title+'\n\n## 技术领域\n\n涉及数据质量处理。\n\n## 背景技术\n\n样本处理需要保留过程记录。\n\n## 发明内容\n\n'+SYSTEM+'\n\n## 附图说明\n\n图1为处理流程，图2为系统结构。\n\n## 具体实施方式\n\n'+BODY+'\n\n::: 说明书附图\n'
        mid=core.uid('ms');meta={'status':'draft','evidence_ids':[]}
        with core.connect() as c:
            c.execute('INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)',(mid,pid,kind,title,body,1,core.dump(meta),core.now(),core.now()))
            c.execute('INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)',(core.uid('mv'),mid,1,body,core.dump(meta),core.now()))
        visual=execute(jobs.submit(pid,'writing.visuals',{'manuscript_id':mid,'base_revision':1,'kind':kind,'body':body,'spec':spec(kind=='patent')}))
        for fmt in (['docx','pdf'] if kind=='paper' else ['docx']):
            exported=execute(jobs.submit(pid,'export',{'manuscript_id':mid,'revision':2,'format':fmt}))
            result={'kind':kind,'format':fmt,'manuscript_id':mid,'job_id':exported['id'],'status':exported['status'],'visual_job_id':visual['id'],'checks':exported['result']['quality']['checks']}
            records.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
    (core.RUNTIME/'authoring-acceptance.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf-8')
if __name__=='__main__':main()
