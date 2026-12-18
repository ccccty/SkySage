import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core, model_gateway
cfg = core.settings(True)
keys = ['llm_mode','model_base_url','model','api_key','local_model_base_url','local_model_name','local_api_key']
out = {}
for k in keys:
    v = cfg.get(k,'')
    if k.endswith('api_key') and v: v = v[:6]+'***'+str(len(v))
    out[k]=v
print(json.dumps(out, ensure_ascii=False, indent=1))
try:
    base,model,key,local = model_gateway.model_config()
    print('RESOLVED', base, model, 'local=',local)
except Exception as e:
    print('NEEDS_INPUT:', e)