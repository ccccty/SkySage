# -*- coding: utf-8 -*-
"""build_s400_48n6.py — 生成并渲染 s400_48n6 型号（可重跑、幂等）
用法: blender.exe -b -P "build_s400_48n6.py"
可选: blender.exe -b -P "build_s400_48n6.py" -- --preview
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from missilelib import main

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
main("s400_48n6", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
