# -*- coding: utf-8 -*-
"""build.py — 重新生成 s400_48n6 型号全部产物（幂等，可反复重跑）

用法（Windows 命令行，路径含中文需加引号）：
  "D:\work\天穹谋断\tools\blender\blender-4.5.10-windows-x64\blender.exe" -b -P "D:\work\天穹谋断\破甲\模型\s400_48n6\build.py"

产出：model.glb / exploded.png / assembled.png / parts.json / model.json / anno.json
真实建模与渲染代码位于：D:\work\天穹谋断\破甲\_scripts\blender\missilelib.py
"""
import sys, os

BASE = r"D:\work\天穹谋断\破甲"
sys.path.insert(0, os.path.join(BASE, "_scripts", "blender"))
from missilelib import main  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
main("s400_48n6", preview=("--preview" in argv), skip_annotate=("--no-annotate" in argv),
     out_dir=os.path.dirname(os.path.abspath(__file__)))
