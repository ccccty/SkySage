# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
if 'scrollTo' not in s:
    s = s.replace("  await sleep(wait);\n  const s=await send('Page.captureScreenshot'",
                  "  await sleep(wait);\n  await send('Runtime.evaluate',{expression:'window.scrollTo(0, 760)'});\n  await new Promise(r=>setTimeout(r,900));\n  const s=await send('Page.captureScreenshot'")
io.open(p, 'w', encoding='utf-8').write(s)
print('scroll added', 'scrollTo' in s)
