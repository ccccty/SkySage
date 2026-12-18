# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("#weapons", "#weapons?has_model=1")
s = s.replace('catalog-final.png', 'catalog-modeled.png')
io.open(p, 'w', encoding='utf-8').write(s)
print('shot -> has_model')