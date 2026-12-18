# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()
s = s.replace("padding-block: 58px 52px; align-items: center; }", "padding-block: 72px 62px; align-items: center; }")
s = s.replace("background-position: center, 78% 62%;", "background-position: center, 74% 56%;")
io.open(p, 'w', encoding='utf-8').write(s)
print('css updated')
