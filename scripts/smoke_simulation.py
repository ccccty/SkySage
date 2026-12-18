"""Actual copied-engine integration check; all output stays in runtime/verification."""
import json
from backend import core,jobs

def main():
    project='prj_verification'
    core.init()
    if not core.one('SELECT id FROM projects WHERE id=?',(project,)):
        core.execute('INSERT INTO projects VALUES(?,?,?,?)',(project,'接入验收项目','实际引擎联调数据；非研究实验结论。',core.now()))
    for modalities in [['ir','lidar'],['optical','radar','sar']]:
        j=jobs.submit(project,'simulate',{'name':'引擎联调 · '+','.join(modalities),'scene':'platform_demo.json','frames':1,'seed':42,'modalities':modalities,'mode':'preview','timeout_seconds':1200})
        core.execute("UPDATE jobs SET status='RUNNING',attempt=1 WHERE id=?",(j['id'],))
        job=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
        jobs.run_job(job)
        result=core.decode(core.one('SELECT * FROM jobs WHERE id=?',(j['id'],)))
        print(json.dumps({'id':j['id'],'modalities':modalities,'status':result['status'],'error':result['error'],'result':result['result']},ensure_ascii=True),flush=True)
        if result['status']!='SUCCEEDED':
            for log in core.rows('SELECT message FROM job_logs WHERE job_id=?',(j['id'],)):print(log['message'][-3000:],flush=True)

if __name__=='__main__':main()
