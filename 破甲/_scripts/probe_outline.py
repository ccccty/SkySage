# -*- coding: utf-8 -*-
"""从三视图提取俯视轮廓，验证量测可行性。"""
from PIL import Image
import numpy as np, os, json

src = r'D:\work\天穹谋断\破甲\_ref\f35a\f35a_3view.png'
img = Image.open(src).convert('RGB')
W, H = img.size
print('image', W, H)

# 俯视图大致区域（右下），先粗裁再按内容自适应
crop = img.crop((int(W*0.50), 0, W, H))
crop.save(r'D:\work\天穹谋断\破甲\_ref\f35a\f35a_top_crop.png')
a = np.asarray(crop).astype(np.int16)
gray = a.mean(axis=2)
# 背景接近白/浅灰，机体更深；用 245 阈值区分，再取最大连通域（用行/列投影近似）
mask = gray < 242
cols = mask.any(axis=0)
rows = mask.any(axis=1)
xs = np.where(cols)[0]
ys = np.where(rows)[0]
if len(xs) == 0 or len(ys) == 0:
    print('nothing found')
else:
    x0, x1 = xs[0], xs[-1]
    y0, y1 = ys[0], ys[-1]
    print('bbox in crop', x0, x1, y0, y1, 'w', x1-x0, 'h', y1-y0)
    sub = mask[y0:y1+1, x0:x1+1]
    h, w = sub.shape
    print('normalized size', w, h, 'aspect', round(w/h, 3))
    # 沿 x 每 2% 取上下界
    samples = []
    for i in range(0, 51):
        xx = min(w-1, int(i/50*(w-1)))
        col = np.where(sub[:, xx])[0]
        if len(col) == 0:
            samples.append(None)
        else:
            samples.append({'t': round(i/50, 2), 'top': round(float(col[0])/h, 3), 'bot': round(float(col[-1])/h, 3),
                            'width_frac': round(float(len(col))/h, 3)})
    print(json.dumps(samples[:12], ensure_ascii=False))
    # 翼展位置（最宽处）
    widths = [(i, np.sum(sub[:, min(w-1, int(i/100*(w-1)))])) for i in range(0, 101)]
    peak = max(widths, key=lambda t: t[1])
    print('widest at', round(peak[0]/100, 2), 'of length; span_px', peak[1], '=> span/length', round(peak[1]/w, 3))
