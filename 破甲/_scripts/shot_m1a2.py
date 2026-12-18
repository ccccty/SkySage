# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("#weapons", "#weapon-detail?id=wm_4f8ab550fbf0")
s = s.replace("'D:/work/天穹谋断/破甲/_shot/catalog-list.png'", "'D:/work/天穹谋断/破甲/_shot/m1a2-detail.png'")
s = s.replace("window.scrollTo(0, 0)", "window.scrollTo(0, 240)")
io.open(p, 'w', encoding='utf-8').write(s)
print('shot -> m1a2')