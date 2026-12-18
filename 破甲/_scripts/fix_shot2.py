# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("window.scrollTo(0, 820)", "window.scrollTo(0, 300)")
s = s.replace("pp: document.querySelectorAll(\".wm-pp-group\").length",
              "pp: document.querySelectorAll(\".wm-pp-group\").length, anchors: document.querySelectorAll(\".wm-anchor\").length")
io.open(p, 'w', encoding='utf-8').write(s)
print('ok')
