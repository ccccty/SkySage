# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\main.py'
s = io.open(p, encoding='utf-8').read()
if 'weapons' not in s:
    s = s.replace(",intelligence_content,collect_plan", ",intelligence_content,collect_plan,weapons")
    s = s.replace("app.include_router(intel_hub.router)", "app.include_router(intel_hub.router)\napp.include_router(weapons.router)")
    io.open(p, 'w', encoding='utf-8').write(s)
    print('weapons registered')
else:
    print('already present')
print('collect_plan' in s, 'weapons' in s)
