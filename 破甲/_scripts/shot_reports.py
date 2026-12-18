# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("await cap('http://127.0.0.1:8600/#weapons','weapons-list');", "await cap('http://127.0.0.1:8600/#reports?kind=intelligence','reports-src');")
s = s.replace("await cap('http://127.0.0.1:8600/#weapon-detail?id=wm_4adf99c711eb','weapons-detail');", "")
io.open(p, 'w', encoding='utf-8').write(s)
print('shot updated')
