# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("wm_ce3cd6b8a1a2", "wm_4adf99c711eb")
io.open(p, 'w', encoding='utf-8').write(s)
print('id fixed')
