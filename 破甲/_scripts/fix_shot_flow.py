# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
# 去掉会破坏 hash 路由的 v= 参数
s = s.replace("  url = url + (url.includes('?') ? '&' : '?') + 'v=' + Date.now();\n", "")
# 先到空白页再导航，强制重新加载
s = s.replace("async function cap(url,name,wait=5500){\n  await send('Page.navigate',{url});",
              "async function cap(url,name,wait=5500){\n  await send('Page.navigate',{url:'about:blank'});\n  await new Promise(r=>setTimeout(r,400));\n  await send('Page.navigate',{url});")
io.open(p, 'w', encoding='utf-8').write(s)
print('shot flow fixed:', 'about:blank' in s, "v=' + Date.now()" not in s)
