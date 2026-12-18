# -*- coding: utf-8 -*-
"""build_ref.py — 参考图重建入口（Blender headless）

用法: blender.exe -b --python-exit-code 1 -P build_ref.py -- <code> [--preview] [--no-ortho]
流程: 注册 ref_<code> 构建器 -> vehiclelib.main（合体+爆炸渲染+GLB+JSON+标注）-> 正交侧/俯视渲染
"""
import os, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))     # _scripts/blender（vehiclelib / missilelib）
sys.path.insert(0, HERE)                      # refbuild

import bpy
import vehiclelib as VL
import refrender as RR
from missilelib import log

MAP = {"f35a": ("ref_f35a", "build_f35a"),
       "m1a2": ("ref_m1a2", "build_m1a2"),
       "ab_flight3": ("ref_ab", "build_ab_flight3")}

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
codes = [a for a in argv if not a.startswith("--")]
code = codes[0] if codes else "f35a"
preview = "--preview" in argv
skip_ortho = "--no-ortho" in argv

modname, fn = MAP[code]
mod = __import__(modname)
builder = getattr(mod, fn)
VL.VEHICLES[code] = builder

out = VL.main(code, preview=preview, skip_annotate=("--no-annotate" in argv))
out_dir = os.path.join(VL.OUT_ROOT, code)

if not skip_ortho:
    scene = bpy.context.scene
    top_axis = "top_h" if code in ("ab_flight3", "ford_cvn") else "top"
    for view, axis in (("side", "side"), ("top", top_axis)):
        refp = os.path.join(os.path.dirname(HERE), "..", "..", "_ref", code, "%s_ref.png" % view)
        refp = os.path.abspath(refp)
        aspect = 2.0
        if os.path.isfile(refp):
            im = bpy.data.images.load(refp)
            w, h = im.size
            aspect = float(w) / max(h, 1)
            bpy.data.images.remove(im)
        else:
            log("no ref crop for", view, refp)
        RR.ortho_render(scene, os.path.join(out_dir, "ref_%s.png" % view), axis, aspect)
    log("ortho done")
log("BUILD_REF_OK", code)