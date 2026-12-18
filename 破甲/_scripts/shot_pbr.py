# -*- coding: utf-8 -*-
import io, re
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
s = re.sub(r"await cap\('[^']*','[^']*'(?:, \d+)?\);", "await cap('http://127.0.0.1:8600/#weapon-detail?id=wm_4adf99c711eb','viewer-pbr', 9000);", s)
io.open(p, 'w', encoding='utf-8').write(s)
print('ok')
