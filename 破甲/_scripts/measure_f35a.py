# -*- coding: utf-8 -*-
"""把 F-35A 俯视/侧视轮廓量测结果存成 JSON，供建模放样使用。"""
from PIL import Image, ImageDraw
import numpy as np, json, os

BASE = r'D:\work\天穹谋断\破甲\_ref\f35a'
src = os.path.join(BASE, 'f35a_3view.png')
img = Image.open(src).convert('L')
W, H = img.size
arr = np.asarray(img).astype(np.uint8)
mask = (arr < 240).astype(np.uint8) * 255
mi = Image.fromarray(mask, 'L')

def component(seed, name):
    filled = mi.copy()
    ImageDraw.floodfill(filled, seed, 128, thresh=10)
    fa = np.asarray(filled)
    comp = (fa == 128)
    ys, xs = np.where(comp)
    if not len(xs):
        return None
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    sub = comp[y0:y1+1, x0:x1+1]
    h, w = sub.shape
    out = {'bbox': [int(x0), int(y0), int(x1), int(y1)], 'w': int(w), 'h': int(h), 'sections': []}
    for i in range(0, 41):
        xx = min(w-1, int(i/40*(w-1)))
        col = np.where(sub[:, xx])[0]
        if not len(col):
            out['sections'].append({'t': round(i/40, 3), 'chord': 0})
        else:
            out['sections'].append({'t': round(i/40, 3),
                                    'y0': round(float(col[0])/h, 4),
                                    'y1': round(float(col[-1])/h, 4),
                                    'chord': round(float(col[-1]-col[0])/h, 4)})
    print(name, 'bbox', out['bbox'], 'w/h', round(w/h, 3))
    return out

top = component((825, 11), 'top')
# 侧视图：机头约在 x=40, y=300
side = None
for y in range(250, 360):
    xs = np.where(mask[y] > 0)[0]
    xs = xs[(xs > 20) & (xs < 400)]
    if len(xs):
        side = component((int(xs[0]), y), 'side')
        break

data = {'source': os.path.basename(src), 'image': [W, H], 'top': top, 'side': side,
        'actual': {'length_m': 15.7, 'wingspan_m': 10.7, 'height_m': 4.38}}
out = os.path.join(BASE, 'measure.json')
json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('saved', out)
if top:
    print('span/length from image:', round(top['w']/top['h'], 3), 'actual:', round(10.7/15.7, 3))
    print('widest section:', max(top['sections'], key=lambda s: s['chord']))
