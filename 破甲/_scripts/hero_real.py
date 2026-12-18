# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()

s = s.replace("    url('/hero/tech-grid.webp');\n  background-size: cover, cover;\n  background-position: center, 76% 46%;",
              "    url('/hero/hero-satellite.webp');\n  background-size: cover, cover;\n  background-position: center, 82% 46%;")

s = s.replace("""  background-image: linear-gradient(180deg, rgba(6, 14, 34, .1) 0%, rgba(6, 14, 34, .62) 62%, rgba(6, 14, 34, .9) 100%), url('/hero/tech-grid.webp');
  background-size: cover, 240%;
  background-position: center, 74% 38%;""",
"""  background-image: linear-gradient(180deg, rgba(6, 14, 34, .18) 0%, rgba(6, 14, 34, .58) 58%, rgba(6, 14, 34, .92) 100%), url('/hero/card-rocket.webp');
  background-size: cover, cover;
  background-position: center, 50% 42%;""")

io.open(p, 'w', encoding='utf-8').write(s)
print('satellite hero:', 'hero-satellite.webp' in s)
print('rocket card:', 'card-rocket.webp' in s)
