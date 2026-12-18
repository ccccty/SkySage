# -*- coding: utf-8 -*-
"""生成科技感首屏底图：深蓝态势网 + 线框地球 + 粒子网络。"""
import math, random, os
from PIL import Image, ImageDraw, ImageFilter

W, H = 2560, 1280
random.seed(20261123)
img = Image.new('RGB', (W, H), (7, 16, 38))
dr = ImageDraw.Draw(img, 'RGBA')

# 1) 垂直渐变底
for y in range(H):
    t = y / H
    r = int(6 + 8 * t); g = int(14 + 16 * t); b = int(34 + 40 * t)
    dr.line([(0, y), (W, y)], fill=(r, g, b, 255))

# 2) 右侧蓝色光晕
glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
for i in range(26):
    rad = 980 - i * 32
    alpha = int(3 + i * 0.7)
    gd.ellipse([W * 0.72 - rad, H * 0.42 - rad, W * 0.72 + rad, H * 0.42 + rad], fill=(34, 84, 244, alpha))
img = Image.alpha_composite(img.convert('RGBA'), glow).convert('RGB')
dr = ImageDraw.Draw(img, 'RGBA')

# 3) 细网格
step = 56
for x in range(0, W, step):
    dr.line([(x, 0), (x, H)], fill=(90, 140, 235, 16), width=1)
for y in range(0, H, step):
    dr.line([(0, y), (W, y)], fill=(90, 140, 235, 16), width=1)
for x in range(0, W, step * 4):
    dr.line([(x, 0), (x, H)], fill=(110, 165, 255, 26), width=1)
for y in range(0, H, step * 4):
    dr.line([(0, y), (W, y)], fill=(110, 165, 255, 26), width=1)

# 4) 线框地球（右侧偏中）
cx, cy, R = int(W * 0.70), int(H * 0.44), 430
for i in range(1, 15):
    rx = int(R * math.cos(math.pi * i / 15))
    dr.ellipse([cx - abs(rx), cy - R, cx + abs(rx), cy + R], outline=(120, 170, 255, 34), width=2)
for i in range(-5, 6):
    ry = int(R * i / 6)
    rw = int(R * math.sqrt(max(0.0, 1 - (ry / R) ** 2)))
    dr.ellipse([cx - rw, cy + ry - 16, cx + rw, cy + ry + 16], outline=(120, 170, 255, 30), width=2)
dr.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(140, 190, 255, 90), width=3)

# 5) 粒子网络
nodes = []
for _ in range(230):
    ang = random.uniform(0, math.tau)
    rad = random.uniform(R * 0.15, R * 1.75)
    x = cx + math.cos(ang) * rad
    y = cy + math.sin(ang) * rad * 0.78
    if 0 < x < W and 0 < y < H:
        nodes.append((x, y))
for i, (x1, y1) in enumerate(nodes):
    for x2, y2 in nodes[i + 1:]:
        d = math.hypot(x1 - x2, y1 - y2)
        if d < 132:
            a = int(46 * (1 - d / 132))
            dr.line([(x1, y1), (x2, y2)], fill=(120, 175, 255, a), width=1)
for x, y in nodes:
    s = random.choice([1, 1, 1, 2, 2, 3])
    dr.ellipse([x - s, y - s, x + s, y + s], fill=(170, 215, 255, random.randint(120, 215)))

# 6) 左下有节奏的数据曲线
for band in range(3):
    pts = []
    base = H * (0.74 + band * 0.07)
    for i in range(0, 900, 8):
        pts.append((i, base - math.sin(i / 90 + band) * 26 - random.uniform(0, 8)))
    dr.line(pts, fill=(90, 150, 245, 40), width=2)

# 7) 暗角 + 左侧压暗保证文字对比
vignette = Image.new('L', (W, H), 0)
vd = ImageDraw.Draw(vignette)
vd.ellipse([-W * 0.25, -H * 0.4, W * 1.25, H * 1.4], fill=255)
vignette = vignette.filter(ImageFilter.GaussianBlur(260))
dark = Image.new('RGBA', (W, H), (3, 8, 20, 255))
img = Image.composite(img, Image.alpha_composite(img.convert('RGBA'), dark).convert('RGB'), vignette).convert('RGBA')
veil = Image.new('RGBA', (W, H), (0, 0, 0, 0))
vdr = ImageDraw.Draw(veil)
for x in range(W):
    t = max(0.0, (0.62 - x / W) / 0.62)
    vdr.line([(x, 0), (x, H)], fill=(4, 10, 26, int(150 * t)))
img = Image.alpha_composite(img, veil)

out = r'D:\work\天穹谋断\apps\web\public\hero'
os.makedirs(out, exist_ok=True)
img.convert('RGB').save(os.path.join(out, 'tech-grid.png'), optimize=True)
img.convert('RGB').save(os.path.join(out, 'tech-grid.webp'), quality=88, method=6)
print('saved', [f for f in os.listdir(out)])
for f in os.listdir(out):
    print(f, round(os.path.getsize(os.path.join(out, f)) / 1024), 'KB')
