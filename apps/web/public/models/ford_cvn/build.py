# -*- coding: utf-8 -*-
"""build_ford_cvn.py — 生成并渲染 ford_cvn 型号（可重跑、幂等）
用法: blender.exe -b --python-exit-code 1 -P "build_ford_cvn.py"
可选: ... -P "build_ford_cvn.py" -- --preview / --no-annotate
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vehiclelib as VL
from veh_sea import build_ford_cvn

VL.VEHICLES["ford_cvn"] = build_ford_cvn
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VL.main("ford_cvn", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
