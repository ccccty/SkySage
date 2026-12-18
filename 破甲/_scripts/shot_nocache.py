# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
if 'setCacheDisabled' not in s:
    s = s.replace("await send('Page.enable');", "await send('Page.enable');\nawait send('Network.enable');\nawait send('Network.setCacheDisabled',{cacheDisabled:true});")
if '?v=' not in s:
    s = s.replace("async function cap(url,name,wait=5500){", "async function cap(url,name,wait=5500){\n  url = url + (url.includes('?') ? '&' : '?') + 'v=' + Date.now();")
io.open(p, 'w', encoding='utf-8').write(s)
print('cache-bust added')
