# -*- coding: utf-8 -*-
"""build_m1a2.py — 生成并渲染 m1a2 型号（可重跑、幂等）
用法: blender.exe -b --python-exit-code 1 -P "build_m1a2.py"
可选: ... -P "build_m1a2.py" -- --preview / --no-annotate
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vehiclelib as VL
from veh_ground import build_m1a2

VL.VEHICLES["m1a2"] = build_m1a2
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VL.main("m1a2", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
