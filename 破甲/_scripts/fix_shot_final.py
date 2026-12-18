# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace('catalog-332.png', 'catalog-final.png')
io.open(p, 'w', encoding='utf-8').write(s)
print('ok')