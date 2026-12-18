# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()
s = s.replace('.portal h1[tabindex="-1"]:focus { outline: none; }',
              '.portal h1[tabindex="-1"]:focus, .portal h1[tabindex="-1"]:focus-visible { outline: none; }')
s = s.replace('.portal h1[tabindex="-1"]:focus-visible { outline: 2px solid var(--portal-accent); outline-offset: 4px; }', '')
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', len(s))
