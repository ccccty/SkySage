# -*- coding: utf-8 -*-
import re, json, base64, gzip, os
src = open(r'D:\work\天穹谋断\七部\快速飞行器数据库查询系统-知识库增强版.html', encoding='utf-8').read()
m = re.search(r'const D_GZ = "([A-Za-z0-9+/=]+)"', src)
print('found', bool(m), 'len', len(m.group(1)) if m else 0)
raw = base64.b64decode(m.group(1))
data = json.loads(gzip.decompress(raw).decode('utf-8'))
print('top keys:', list(data.keys())[:30])
for k, v in data.items():
    if isinstance(v, list):
        print(f'  {k}: list[{len(v)}]')
        if v and isinstance(v[0], dict):
            print('     fields:', list(v[0].keys()))
    elif isinstance(v, dict):
        print(f'  {k}: dict[{len(v)}] keys={list(v.keys())[:12]}')
    else:
        print(f'  {k}: {type(v).__name__} = {str(v)[:60]}')
out = r'D:\work\天穹谋断\七部\_fvdb.json'
open(out, 'w', encoding='utf-8').write(json.dumps(data, ensure_ascii=False))
print('saved', out, round(os.path.getsize(out)/1024/1024, 1), 'MB')
