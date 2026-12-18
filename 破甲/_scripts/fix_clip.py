# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\blender\refbuild\preview_asset.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("cd = bpy.data.cameras.new('c'); cd.lens = 60",
              "cd = bpy.data.cameras.new('c'); cd.lens = 60; cd.clip_start = 0.01; cd.clip_end = 1e6")
io.open(p, 'w', encoding='utf-8').write(s)
print('clip fixed')