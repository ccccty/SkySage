# -*- coding: utf-8 -*-
"""用 flood fill 分离俯视图，提取轮廓截面。"""
from PIL import Image, ImageDraw
import numpy as np, json

src = r'D:\work\天穹谋断\破甲\_ref\f35a\f35a_3view.png'
img = Image.open(src).convert('L')
W, H = img.size
arr = np.asarray(img).astype(np.uint8)
mask = (arr < 240).astype(np.uint8) * 255
mi = Image.fromarray(mask, 'L')

# 从俯视图机头附近起始点 flood fill（目测机头约在 x=795, y=30）
seed = None
for y in range(0, 120):
    xs = np.where(mask[y] > 0)[0]
    xs = xs[xs > 600]
    if len(xs):
        seed = (int(xs[len(xs)//2]), y)
        break
print('seed', seed)
if seed:
    filled = mi.copy()
    ImageDraw.floodfill(filled, seed, 128, thresh=10)
    fa = np.asarray(filled)
    comp = (fa == 128)
    ys, xs = np.where(comp)
    if len(xs):
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        sub = comp[y0:y1+1, x0:x1+1]
        h, w = sub.shape
        print('top-view bbox', x0, x1, y0, y1, 'w', w, 'h', h, 'span/length', round(w/h, 3))
        samples = []
        for i in range(0, 21):
            xx = min(w-1, int(i/20*(w-1)))
            col = np.where(sub[:, xx])[0]
            if not len(col):
                samples.append({'t': round(i/20, 2), 'none': True})
            else:
                samples.append({'t': round(i/20, 2),
                                'top': round(float(col[0])/h, 3),
                                'bot': round(float(col[-1])/h, 3),
                                'chord': round(float(col[-1]-col[0])/h, 3)})
        print(json.dumps(samples, ensure_ascii=False))
        # 存一份裁剪图便于核对
        Image.fromarray((sub*255).astype(np.uint8)).save(r'D:\work\天穹谋断\破甲\_ref\f35a\f35a_top_mask.png')
