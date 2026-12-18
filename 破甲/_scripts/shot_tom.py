# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("wm_4adf99c711eb", "wm_2d57c18f18c1")
s = s.replace("'weapon-viewer'", "'weapon-viewer-tomahawk'")
io.open(p, 'w', encoding='utf-8').write(s)
print('target -> tomahawk')
