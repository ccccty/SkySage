# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()
pairs = [
  (".portal-hero-inner { grid-template-columns: minmax(0, 1.55fr) minmax(260px, .45fr); gap: 28px; padding-block: 30px 26px; align-items: center; }",
   ".portal-hero-inner { position: relative; z-index: 1; grid-template-columns: minmax(0, 1.55fr) minmax(260px, .45fr); gap: 28px; padding-block: 44px 40px; align-items: center; }"),
  ("  background-position: center, right center;", "  background-position: center, 76% 46%;"),
]
for old, new in pairs:
    if old in s:
        s = s.replace(old, new)
        print('patched:', old[:40])
    else:
        print('miss:', old[:40])
io.open(p, 'w', encoding='utf-8').write(s)
