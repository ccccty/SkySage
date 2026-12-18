# -*- coding: utf-8 -*-
"""grid.py — 人工读格点工具：把参考图裁到目标区域并叠加百分比网格，供人眼读数
用法: python grid.py <code> <x0> <y0> <x1> <y1> <outname> <width>
坐标为原图像素（裁切框）；网格按裁切框的百分比绘制，每 2% 细线、每 10% 粗线带标签。
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont

BASE = r"D:\work\天穹谋断\破甲"
REF = os.path.join(BASE, "_ref")


def font(sz):
    for p in (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def main():
    code, x0, y0, x1, y1, outname, width = sys.argv[1:8]
    x0, y0, x1, y1, width = int(x0), int(y0), int(x1), int(y1), int(width)
    src = sys.argv[8] if len(sys.argv) > 8 else None
    if not src:
        cands = [f for f in os.listdir(os.path.join(REF, code)) if f.startswith(code + "_") and f.endswith((".jpg", ".png"))]
        src = sorted(cands)[-1]
    im = Image.open(os.path.join(REF, code, src)).convert("RGB")
    crop = im.crop((x0, y0, x1, y1))
    h = int(crop.height * width / float(crop.width))
    crop = crop.resize((width, h), Image.LANCZOS)
    ov = crop.copy()
    d = ImageDraw.Draw(ov, "RGBA")
    d.rectangle([0, 0, width - 1, h - 1], fill=(255, 255, 255, 60))
    f_small, f_big = font(13), font(18)
    for i in range(0, 51):
        t = i / 50.0
        x = t * (width - 1)
        major = (i % 5 == 0)
        d.line([(x, 0), (x, h)], fill=(220, 30, 30, 200 if major else 90), width=2 if major else 1)
        if major:
            d.text((x + 3, 2), "%.2f" % t, font=f_big, fill=(255, 255, 255, 255))
    for i in range(0, 51):
        t = i / 50.0
        y = t * (h - 1)
        major = (i % 5 == 0)
        d.line([(0, y), (width, y)], fill=(30, 120, 220, 200 if major else 90), width=2 if major else 1)
        if major:
            d.text((3, y + 1), "%.2f" % t, font=f_big, fill=(255, 255, 255, 255))
    out = Image.blend(crop, ov, 0.55)
    out.save(os.path.join(REF, code, outname))
    print("saved", outname, out.size)


main()
