# -*- coding: utf-8 -*-
"""_pipe.py — 参考图重建总管道（幂等）：建模 -> 正交对比 -> 同步到 web -> 刷新 index.json

用法:
  python _pipe.py                 # 三个型号全跑（f35a / m1a2 / ab_flight3）
  python _pipe.py f35a            # 只跑一个
  python _pipe.py f35a --preview  # 预览质量（16 采样，不标注）
"""
import json, os, shutil, subprocess, sys, time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = r"D:\work\天穹谋断\破甲"
BLENDER = r"D:\work\天穹谋断\tools\blender\blender-4.5.10-windows-x64\blender.exe"
PY = r"D:\work\天穹谋断\.venv\Scripts\python.exe"
HERE = os.path.join(BASE, "_scripts", "blender", "refbuild")
OUT = os.path.join(BASE, "模型_装备")
WEB = r"D:\work\天穹谋断\apps\web\public\models"
CODES = ["f35a", "m1a2", "ab_flight3"]
COPY = ["model.glb", "model.json", "parts.json", "anno.json", "exploded.png",
        "assembled.png", "exploded_raw.png", "assembled_raw.png", "_asm.png", "_exp.png",
        "compare_side.png", "compare_top.png", "compare.json",
        "ref_side.png", "ref_top.png",
        "compare_side_r2.png", "compare_top_r2.png",
        "compare_side_r3.png", "compare_top_r3.png", "build.py"]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    keep = [l for l in r.stdout.splitlines() if "[WQ]" in l or "IoU" in l or "Error" in l]
    print("\n".join(keep[-14:]))
    if r.returncode != 0:
        print("RC", r.returncode, r.stderr[-600:])
    return r.returncode


def patch_index():
    p = os.path.join(OUT, "index.json")
    if not os.path.exists(p):
        return
    idx = json.load(open(p, encoding="utf-8"))
    for m in idx["models"]:
        c = m["code"]
        mp = os.path.join(OUT, c, "model.json")
        pp = os.path.join(OUT, c, "parts.json")
        if not (os.path.exists(mp) and os.path.exists(pp)):
            continue
        mj = json.load(open(mp, encoding="utf-8"))
        pj = json.load(open(pp, encoding="utf-8"))
        for k in ("length_m", "width_m", "height_m", "span_m", "parts_count",
                  "explode_total_m", "explode_span_m", "engine"):
            if k in mj:
                m[k] = mj[k]
        m["parts"] = [{"key": x["key"], "name": x["name"], "offset": x["offset"],
                       "color": x["color"]} for x in pj]
        files = {}
        for fn in ("model.glb", "exploded.png", "assembled.png", "parts.json", "build.py"):
            fp = os.path.join(OUT, c, fn)
            if os.path.exists(fp):
                files[fn] = os.path.getsize(fp)
        m["bytes"] = files
    json.dump(idx, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("index.json patched")


def sync(code):
    src = os.path.join(OUT, code)
    dst = os.path.join(WEB, code)
    os.makedirs(dst, exist_ok=True)
    for fn in COPY:
        a = os.path.join(src, fn)
        if os.path.exists(a):
            shutil.copy2(a, os.path.join(dst, fn))
    print("synced ->", dst)


def main():
    argv = sys.argv[1:]
    codes = [a for a in argv if not a.startswith("--")] or CODES
    extra = [a for a in argv if a.startswith("--")]
    t0 = time.time()
    for c in codes:
        print("=== %s ===" % c, flush=True)
        t = time.time()
        run([BLENDER, "-b", "--python-exit-code", "1", "-P",
             os.path.join(HERE, "build_ref.py"), "--", c] + extra)
        if "--no-annotate" not in extra:
            shutil.copyfile(os.path.join(HERE, "build_ref.py"),
                            os.path.join(OUT, c, "build.py"))
        run([PY, os.path.join(HERE, "compare.py"), c, "side", "top"])
        sync(c)
        print("-> %.1fs" % (time.time() - t), flush=True)
    patch_index()
    print("TOTAL %.1fs" % (time.time() - t0))


main()
