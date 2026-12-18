# -*- coding: utf-8 -*-
"""build_thaad.py — 生成并渲染 thaad 型号（可重跑、幂等）
用法: blender.exe -b -P "build_thaad.py"
可选: blender.exe -b -P "build_thaad.py" -- --preview
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from missilelib import main

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
main("thaad", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv))
