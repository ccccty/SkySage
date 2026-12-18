# -*- coding: utf-8 -*-
import os
from PIL import Image
base = r"D:\work\天穹谋断\破甲\模型_装备"
for c in ("ford_cvn", "b21", "f35a", "ab_flight3"):
    d = os.path.join(base, c)
    im = Image.open(os.path.join(d, "exploded.png"))
    im.crop((300, 300, 2900, 1400)).resize((1700, 720)).save(os.path.join(d, "_qc.png"))
print("ok")
