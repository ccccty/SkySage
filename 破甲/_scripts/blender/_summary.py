# -*- coding: utf-8 -*-
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, r"D:\work\天穹谋断\破甲\_scripts\blender")
import vehicleparams as VP
from PIL import Image

base = r"D:\work\天穹谋断\破甲\模型_装备"
codes = ["f35a", "m1a2", "ab_flight3", "t90m", "b21", "ford_cvn"]
tot_m = tot_p = 0
print("code,glb_kb,png_w,png_h,exploded_kb,assembled_kb,parts,model_params,part_params,param_sum,null_fields,axis,engine")
for c in codes:
    d = os.path.join(base, c)
    m = json.load(open(os.path.join(d, "model.json"), encoding="utf-8"))
    p = json.load(open(os.path.join(d, "parts.json"), encoding="utf-8"))
    im = Image.open(os.path.join(d, "exploded.png"))
    st = VP.stats(c) if hasattr(VP, "stats") else None
    nm = len(VP.model_params(c))
    npv = sum(len(VP.part_params(c, k)) for k in VP.PART_PARAMS.get(c, {}))
    tot_m += nm; tot_p += npv
    print("%s,%.1f,%d,%d,%.1f,%.1f,%d,%d,%d,%d,%d,%s,%s" % (
        c, os.path.getsize(os.path.join(d, "model.glb")) / 1024.0, im.size[0], im.size[1],
        os.path.getsize(os.path.join(d, "exploded.png")) / 1024.0,
        os.path.getsize(os.path.join(d, "assembled.png")) / 1024.0,
        len(p), nm, npv, nm + npv, len(VP.NULL_FIELDS.get(c, [])),
        m["axis"], m["engine"]))
    print("   files:", sorted(os.listdir(d)))
    print("   keys:", " | ".join("%s=%s" % (x["key"], x["name"]) for x in p))
print("TOTAL model_params=%d part_params=%d all=%d" % (tot_m, tot_p, tot_m + tot_p))
idx = json.load(open(os.path.join(base, "index.json"), encoding="utf-8"))
print("index models:", [(x["code"], x["parts_count"], x["explode_total_m"]) for x in idx["models"]])
