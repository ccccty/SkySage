# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\blender\refbuild\build_f15_v2.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("bsdf.inputs['Base Color'].default_value = (0.46, 0.49, 0.54, 1)",
              "bsdf.inputs['Base Color'].default_value = (0.56, 0.59, 0.64, 1)")
s = s.replace("bsdf.inputs['Metallic'].default_value = 0.75", "bsdf.inputs['Metallic'].default_value = 0.28")
s = s.replace("bsdf.inputs['Roughness'].default_value = 0.33", "bsdf.inputs['Roughness'].default_value = 0.46")
s = s.replace("bg.inputs[0].default_value = (0.022, 0.028, 0.040, 1); bg.inputs[1].default_value = 1.1",
              "bg.inputs[0].default_value = (0.10, 0.12, 0.16, 1); bg.inputs[1].default_value = 1.8")
s = s.replace("c_iso = cam('c_iso', (-L*0.95, -L*1.35, L*0.62), 70)",
              "c_iso = cam('c_iso', (-L*0.75, -L*1.15, L*0.42), 72)")
io.open(p, 'w', encoding='utf-8').write(s)
print('tuned')