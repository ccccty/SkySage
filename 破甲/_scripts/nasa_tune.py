# -*- coding: utf-8 -*-
import os
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw

SRC = r'D:\work\天穹谋断\破甲\_shot\candidates'
OUT = r'D:\work\天穹谋断\apps\web\public\hero'
os.makedirs(OUT, exist_ok=True)

def tune(img, blue=(34, 84, 244), blue_alpha=0.10, sat=0.82, contrast=1.12, brightness=0.92, vignette=0.55):
    img = img.convert('RGB')
    img = ImageEnhance.Color(img).enhance(sat)
    img = ImageEnhance.Contrast(img).enhance(contrast)
    img = ImageEnhance.Brightness(img).enhance(brightness)
    overlay = Image.new('RGB', img.size, blue)
    img = Image.blend(img, overlay, blue_alpha)
    if vignette:
        w, h = img.size
        mask = Image.new('L', (w, h), 0)
        d = ImageDraw.Draw(mask)
        d.ellipse([-w * 0.18, -h * 0.28, w * 1.18, h * 1.28], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.12))
        dark = Image.new('RGB', (w, h), (5, 11, 26))
        img = Image.composite(img, Image.blend(img, dark, vignette), mask)
    return img

def crop_ratio(img, tw, th, focus_y=0.42):
    w, h = img.size
    target = tw / th
    if w / h > target:
        nw = int(h * target)
        left = (w - nw) // 2
        box = (left, 0, left + nw, h)
    else:
        nh = int(w / target)
        top = int((h - nh) * focus_y)
        box = (0, top, w, top + nh)
    return img.crop(box).resize((tw, th), Image.LANCZOS)

sat = Image.open(os.path.join(SRC, 'iss072e352045.jpg'))
w, h = sat.size
band = sat.crop((0, int(h * 0.12), w, int(h * 0.94)))
hero = crop_ratio(band, 2560, 1280, focus_y=0.5)
hero = tune(hero, blue_alpha=0.16, sat=0.9, contrast=1.1, brightness=0.86, vignette=0.45)
hero.save(os.path.join(OUT, 'hero-satellite.webp'), quality=86, method=6)
hero.save(os.path.join(OUT, 'hero-satellite.jpg'), quality=86, optimize=True)

rocket = Image.open(os.path.join(SRC, 'KSC-04012026-Artemis_II_Launch-1.jpg'))
rw, rh = rocket.size
focus = rocket.crop((int(rw * 0.30), int(rh * 0.08), int(rw * 0.70), int(rh * 0.94)))
card = crop_ratio(focus, 1200, 760, focus_y=0.45)
card = tune(card, blue_alpha=0.30, sat=0.55, contrast=1.14, brightness=0.72, vignette=0.6)
card.save(os.path.join(OUT, 'card-rocket.webp'), quality=84, method=6)
card.save(os.path.join(OUT, 'card-rocket.jpg'), quality=84, optimize=True)

for f in ['hero-satellite.webp', 'hero-satellite.jpg', 'card-rocket.webp', 'card-rocket.jpg']:
    p = os.path.join(OUT, f)
    im = Image.open(p)
    print(f, im.size, round(os.path.getsize(p) / 1024), 'KB')
