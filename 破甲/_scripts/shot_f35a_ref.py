# -*- coding: utf-8 -*-
import io, re
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
s = re.sub(r"#weapon[s]?(\?[^'\"]*)?", '#weapon-detail?id=wm_736429a22afa', s)
s = s.replace('catalog-final.png', 'f35a-ref-detail.png')
s = s.replace('window.scrollTo(0, 0)', 'window.scrollTo(0, 220)')
io.open(p, 'w', encoding='utf-8').write(s)
print('ok')