# -*- coding: utf-8 -*-
"""build_t90m.py — 生成并渲染 t90m 型号（可重跑、幂等）
用法: blender.exe -b --python-exit-code 1 -P "build_t90m.py"
可选: ... -P "build_t90m.py" -- --preview / --no-annotate
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vehiclelib as VL
from veh_ground import build_t90m

VL.VEHICLES["t90m"] = build_t90m
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VL.main("t90m", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
