# -*- coding: utf-8 -*-
import sys, os
from PIL import Image
base = r"D:\work\天穹谋断\破甲\模型_装备"
for c in os.listdir(base):
    d = os.path.join(base, c)
    if not os.path.isdir(d):
        continue
    a = os.path.join(d, "assembled.png")
    e = os.path.join(d, "exploded.png")
    if os.path.exists(a):
        Image.open(a).crop((400, 150, 2900, 1650)).resize((1500, 900)).save(os.path.join(d, "_asm.png"))
    if os.path.exists(e):
        Image.open(e).crop((450, 380, 2700, 1350)).resize((1500, 647)).save(os.path.join(d, "_exp.png"))
print("ok")
