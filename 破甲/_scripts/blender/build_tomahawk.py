# -*- coding: utf-8 -*-
"""build_tomahawk.py — 生成并渲染 tomahawk 型号（可重跑、幂等）
用法: blender.exe -b -P "build_tomahawk.py"
可选: blender.exe -b -P "build_tomahawk.py" -- --preview
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from missilelib import main

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
main("tomahawk", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
