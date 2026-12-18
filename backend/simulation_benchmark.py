"""Run the original benchmark inside one bounded, cancellable process tree."""
import json,sys
from . import core

def run(job,work):
    from . import jobs
    output=work/'benchmark.json';p=job['payload']
    code="import sys,json;from simkit.bench import measure,recommend;r=recommend(bench=measure(workers=tuple(json.loads(sys.argv[2])),sensor=sys.argv[3]),sensor=sys.argv[3]);open(sys.argv[1],'w',encoding='utf-8').write(json.dumps(r,ensure_ascii=False))"
    rc,_,_=jobs.command(job,[sys.executable,'-c',code,output,json.dumps(p['workers']),p['sensor']],core.ROOT/'engines/simulation',180)
    if rc or not output.exists():raise ValueError('原引擎性能检测失败，请查看任务日志')
    data=json.loads(output.read_text('utf-8'));data['artifact_id']=core.artifact(job['project_id'],job['id'],output,'benchmark',{})
    return data
