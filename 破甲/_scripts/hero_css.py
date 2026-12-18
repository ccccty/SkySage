# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()
old = ".portal-hero { background: linear-gradient(105deg, #0d1730 0%, #14295c 46%, #2254f4 130%); border-bottom: 1px solid var(--portal-line); color: #fff; }"
new = """.portal-hero {
  background-color: #0a1430;
  background-image:
    linear-gradient(100deg, rgba(4, 10, 26, .95) 0%, rgba(7, 18, 44, .88) 38%, rgba(10, 26, 66, .55) 72%, rgba(12, 32, 82, .35) 100%),
    url('/hero/tech-grid.webp');
  background-size: cover, cover;
  background-position: center, right center;
  background-repeat: no-repeat;
  border-bottom: 1px solid var(--portal-line);
  color: #fff;
}"""
if old in s:
    s = s.replace(old, new)
    print('hero bg applied')
else:
    print('hero rule not found')
io.open(p, 'w', encoding='utf-8').write(s)
