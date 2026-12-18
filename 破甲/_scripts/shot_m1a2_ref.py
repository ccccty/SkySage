# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace('id=wm_736429a22afa', 'id=wm_4f8ab550fbf0')
s = s.replace('catalog-modeled.png', 'm1a2-ref-detail.png')
io.open(p, 'w', encoding='utf-8').write(s)
print('m1a2 shot ready')