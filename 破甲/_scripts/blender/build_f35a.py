# -*- coding: utf-8 -*-
"""build_f35a.py — 生成并渲染 f35a 型号（可重跑、幂等）
用法: blender.exe -b --python-exit-code 1 -P "build_f35a.py"
可选: ... -P "build_f35a.py" -- --preview / --no-annotate
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vehiclelib as VL
from veh_air import build_f35a

VL.VEHICLES["f35a"] = build_f35a
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VL.main("f35a", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
