# -*- coding: utf-8 -*-
"""run_all.py — 批量重建 4 个型号（幂等）
用法: python run_all.py [--preview] [code ...]
"""
import os, subprocess, sys, time

BASE = r"D:\work\天穹谋断\破甲"
BLENDER = r"D:\work\天穹谋断\tools\blender\blender-4.5.10-windows-x64\blender.exe"
CODES = ["thaad", "tomahawk", "s400_48n6", "iskander"]

args = [a for a in sys.argv[1:] if not a.startswith("--")]
extra = [a for a in sys.argv[1:] if a.startswith("--")]
codes = args or CODES
t0 = time.time()
fail = []
for c in codes:
    script = os.path.join(BASE, "_scripts", "blender", "build_%s.py" % c)
    print("=== %s ===" % c, flush=True)
    t = time.time()
    r = subprocess.run([BLENDER, "-b", "--python-exit-code", "1", "-P", script] + (["--"] + extra if extra else []),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    keep = [l for l in r.stdout.splitlines() if "[WQ]" in l or "Traceback" in l or "Error" in l]
    print("\n".join(keep[-16:]))
    print("-> %.1fs rc=%d" % (time.time() - t, r.returncode), flush=True)
    if r.returncode != 0:
        fail.append(c)
print("TOTAL %.1fs  failed=%s" % (time.time() - t0, fail or "none"))
