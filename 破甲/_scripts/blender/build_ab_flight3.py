# -*- coding: utf-8 -*-
"""build_ab_flight3.py — 生成并渲染 ab_flight3 型号（可重跑、幂等）
用法: blender.exe -b --python-exit-code 1 -P "build_ab_flight3.py"
可选: ... -P "build_ab_flight3.py" -- --preview / --no-annotate
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vehiclelib as VL
from veh_sea import build_ab_flight3

VL.VEHICLES["ab_flight3"] = build_ab_flight3
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VL.main("ab_flight3", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
