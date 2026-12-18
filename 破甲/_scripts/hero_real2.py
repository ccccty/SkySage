# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\portal-yuanting.css'
s = io.open(p, encoding='utf-8').read()

old_hero = """.portal-hero {
  background-color: #0a1430;
  background-image:
    linear-gradient(100deg, rgba(4, 10, 26, .95) 0%, rgba(7, 18, 44, .88) 38%, rgba(10, 26, 66, .55) 72%, rgba(12, 32, 82, .35) 100%),
    url('/hero/hero-satellite.webp');
  background-size: cover, cover;
  background-position: center, 82% 46%;"""
new_hero = """.portal-hero {
  background-color: #071026;
  background-image:
    linear-gradient(100deg, rgba(4, 10, 26, .92) 0%, rgba(6, 16, 40, .78) 34%, rgba(8, 20, 52, .45) 66%, rgba(10, 26, 66, .2) 100%),
    url('/hero/hero-satellite-wide.webp');
  background-size: cover, cover;
  background-position: center, 78% 62%;"""
if old_hero in s:
    s = s.replace(old_hero, new_hero); print('hero ok')
else:
    print('hero miss')

old_pad = ".portal-hero-inner { position: relative; z-index: 1; grid-template-columns: minmax(0, 1.55fr) minmax(260px, .45fr); gap: 28px; padding-block: 44px 40px; align-items: center; }"
new_pad = ".portal-hero-inner { position: relative; z-index: 1; grid-template-columns: minmax(0, 1.55fr) minmax(260px, .45fr); gap: 28px; padding-block: 58px 52px; align-items: center; }"
if old_pad in s:
    s = s.replace(old_pad, new_pad); print('padding ok')

old_card = """  background-image: linear-gradient(180deg, rgba(6, 14, 34, .18) 0%, rgba(6, 14, 34, .58) 58%, rgba(6, 14, 34, .92) 100%), url('/hero/card-rocket.webp');
  background-size: cover, cover;
  background-position: center, 50% 42%;"""
new_card = """  background-image: linear-gradient(180deg, rgba(6, 14, 34, .05) 0%, rgba(6, 14, 34, .35) 55%, rgba(6, 14, 34, .88) 100%), url('/hero/card-rocket.webp');
  background-size: cover, cover;
  background-position: center, 50% 34%;"""
if old_card in s:
    s = s.replace(old_card, new_card); print('card ok')
else:
    print('card miss')

io.open(p, 'w', encoding='utf-8').write(s)
