# -*- coding: utf-8 -*-
"""build_iskander.py — 生成并渲染 iskander 型号（可重跑、幂等）
用法: blender.exe -b -P "build_iskander.py"
可选: blender.exe -b -P "build_iskander.py" -- --preview
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from missilelib import main

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
main("iskander", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
