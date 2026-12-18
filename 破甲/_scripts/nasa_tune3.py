# -*- coding: utf-8 -*-
import os
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw

SRC = r'D:\work\天穹谋断\破甲\_shot\candidates'
OUT = r'D:\work\天穹谋断\apps\web\public\hero'

def tune(img, blue_alpha=0.12, sat=0.92, contrast=1.08, brightness=0.94, vignette=0.3):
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

sat = Image.open(os.path.join(SRC, 'iss072e352045.jpg'))
W, H = sat.size
band_h = int(W * 720 / 2560)
y0 = int(H * 0.40)
box = (0, y0, W, min(H, y0 + band_h))
hero = sat.crop(box).resize((2560, 720), Image.LANCZOS)
hero = tune(hero)
hero.save(os.path.join(OUT, 'hero-satellite-wide.webp'), quality=86, method=6)
hero.save(os.path.join(OUT, 'hero-satellite-wide.jpg'), quality=86, optimize=True)
print('hero', hero.size, box, 'of', (W, H))
