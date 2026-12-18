# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_panels.mjs'
s = io.open(p, encoding='utf-8').read()
import re
s = re.sub(r"#weapon-detail\?id=[a-z0-9_]+", '#weapons', s)
s = s.replace('m1a2-detail.png', 'catalog-332.png')
s = s.replace('window.scrollTo(0, 240)', 'window.scrollTo(0, 0)')
io.open(p, 'w', encoding='utf-8').write(s)
print('url now:', re.search(r"Page.navigate',{url:'([^']+)'", s).group(1))
print('file:', re.search(r"writeFile\('([^']+)'", s).group(1))