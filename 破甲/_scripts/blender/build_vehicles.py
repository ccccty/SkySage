# -*- coding: utf-8 -*-
"""build_vehicles.py — 批量重建 6 个非导弹装备型号 + 生成 index.json（幂等）
用法: python build_vehicles.py [--preview] [code ...]
"""
import json, os, shutil, subprocess, sys, time

try:                                     # Windows 控制台默认 GBK，统一按 UTF-8 输出
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = r"D:\work\天穹谋断\破甲"
BLENDER = r"D:\work\天穹谋断\tools\blender\blender-4.5.10-windows-x64\blender.exe"
SCRIPTS = os.path.join(BASE, "_scripts", "blender")
OUT = os.path.join(BASE, "模型_装备")
CODES = ["f35a", "m1a2", "ab_flight3", "t90m", "b21", "ford_cvn"]

args = [a for a in sys.argv[1:] if not a.startswith("--")]
extra = [a for a in sys.argv[1:] if a.startswith("--")]
codes = args or CODES
t0 = time.time()
fail = []
for c in codes:
    script = os.path.join(SCRIPTS, "build_%s.py" % c)
    print("=== %s ===" % c, flush=True)
    t = time.time()
    r = subprocess.run([BLENDER, "-b", "--python-exit-code", "1", "-P", script] +
                       (["--"] + extra if extra else []),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    keep = [l for l in r.stdout.splitlines() if "[WQ]" in l or "Traceback" in l or "Error" in l]
    print("\n".join(keep[-10:]))
    print("-> %.1fs rc=%d" % (time.time() - t, r.returncode), flush=True)
    if r.returncode != 0:
        fail.append(c)
    else:
        shutil.copyfile(script, os.path.join(OUT, c, "build.py"))

# ---------------- index.json
models = []
for c in CODES:
    d = os.path.join(OUT, c)
    mj = os.path.join(d, "model.json")
    if not os.path.exists(mj):
        continue
    with open(mj, encoding="utf-8") as f:
        m = json.load(f)
    with open(os.path.join(d, "parts.json"), encoding="utf-8") as f:
        pj = json.load(f)
    files = {}
    for fn in ("model.glb", "exploded.png", "assembled.png", "parts.json", "build.py"):
        fp = os.path.join(d, fn)
        if os.path.exists(fp):
            files[fn] = os.path.getsize(fp)
    models.append({
        "code": m["code"], "title": m["title"], "title_en": m["title_en"],
        "category": m.get("category", ""), "axis": m["axis"],
        "length_m": m["length_m"], "width_m": m.get("width_m"),
        "span_m": m.get("span_m"), "height_m": m.get("height_m"),
        "parts_count": m["parts_count"], "explode_total_m": m["explode_total_m"],
        "explode_span_m": m["explode_span_m"], "engine": m["engine"],
        "dir": "破甲/模型_装备/" + c,
        "files": {"model": "model.glb", "exploded": "exploded.png",
                  "assembled": "assembled.png", "parts": "parts.json"},
        "parts": [{"key": p["key"], "name": p["name"], "offset": p["offset"],
                   "color": p["color"]} for p in pj],
        "bytes": files,
        "render_seconds": m.get("render_seconds", {}),
    })

index = {
    "schema": "tianqiong/pojia/equipment@1",
    "generated_by": "blender-4.5.10-procedural",
    "background": "#05080f",
    "units": "m",
    "axis_note": "axis 字段为该型号的爆炸主轴：舰船/坦克/飞机为 +X（纵向），"
                 "航母为 +Z（垂直分层）。GLB 内各部件为根节点子节点，几何已烘焙在型号根坐标系；"
                 "前端把 parts.json 的 offset 向量加到对应节点 position 即为爆炸态。",
    "models": models,
}
with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
    json.dump(index, f, ensure_ascii=False, indent=2)
print("TOTAL %.1fs  failed=%s  models=%d" % (time.time() - t0, fail or "none", len(models)))