# -*- coding: utf-8 -*-
import io, re
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = re.sub(r"#weapon-detail\?id=[a-z0-9_]+", '#weapons', s)
s = s.replace("window.scrollTo(0, 300)", "window.scrollTo(0, 0)")
s = s.replace("'D:/work/天穹谋断/破甲/_shot/weapon-panels.png'", "'D:/work/天穹谋断/破甲/_shot/catalog-list.png'")
io.open(p, 'w', encoding='utf-8').write(s)
print('shot -> catalog')