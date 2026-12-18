# -*- coding: utf-8 -*-
import os
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw

SRC = r'D:\work\天穹谋断\破甲\_shot\candidates'
OUT = r'D:\work\天穹谋断\apps\web\public\hero'

def tune(img, blue_alpha=0.12, sat=0.9, contrast=1.1, brightness=0.9, vignette=0.4):
    img = img.convert('RGB')
    img = ImageEnhance.Color(img).enhance(sat)
    img = ImageEnhance.Contrast(img).enhance(contrast)
    img = ImageEnhance.Brightness(img).enhance(brightness)
    img = Image.blend(img, Image.new('RGB', img.size, (34, 84, 244)), blue_alpha)
    if vignette:
        w, h = img.size
        mask = Image.new('L', (w, h), 0)
        d = ImageDraw.Draw(mask)
        d.ellipse([-w * 0.15, -h * 0.5, w * 1.15, h * 1.5], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.1))
        img = Image.composite(img, Image.blend(img, Image.new('RGB', (w, h), (5, 11, 26)), vignette), mask)
    return img

def crop_box(img, tw, th, box):
    return img.crop(box).resize((tw, th), Image.LANCZOS)

# 首屏：2560×720 横带，收进太阳能板下缘 + 立方星 + 地球弧
sat = Image.open(os.path.join(SRC, 'iss072e352045.jpg'))
W, H = sat.size
box = (0, int(H * 0.30), W, int(H * 0.30) + int(W * 720 / 2560))
box = (box[0], box[1], box[2], min(H, box[3]))
hero = crop_box(sat, 2560, 720, box)
hero = tune(hero, blue_alpha=0.14, sat=0.92, contrast=1.08, brightness=0.92, vignette=0.35)
hero.save(os.path.join(OUT, 'hero-satellite-wide.webp'), quality=86, method=6)
hero.save(os.path.join(OUT, 'hero-satellite-wide.jpg'), quality=86, optimize=True)

# 态势卡：火箭主体，亮度提高
rocket = Image.open(os.path.join(SRC, 'KSC-04012026-Artemis_II_Launch-1.jpg'))
rw, rh = rocket.size
focus = rocket.crop((int(rw * 0.34), int(rh * 0.06), int(rw * 0.66), int(rh * 0.92)))
card = crop_box(focus, 1100, 620, (0, 0, focus.size[0], focus.size[1]))
card = tune(card, blue_alpha=0.22, sat=0.62, contrast=1.12, brightness=0.92, vignette=0.45)
card.save(os.path.join(OUT, 'card-rocket.webp'), quality=85, method=6)
card.save(os.path.join(OUT, 'card-rocket.jpg'), quality=85, optimize=True)

for f in ['hero-satellite-wide.webp', 'hero-satellite-wide.jpg', 'card-rocket.webp', 'card-rocket.jpg']:
    p = os.path.join(OUT, f)
    im = Image.open(p)
    print(f, im.size, round(os.path.getsize(p) / 1024), 'KB')
