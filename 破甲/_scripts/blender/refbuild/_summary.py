import json, os
from PIL import Image
OUT = r"D:\work\天穹谋断\破甲\模型_装备"
WEB = r"D:\work\天穹谋断\apps\web\public\models"
for c in ("f35a","m1a2","ab_flight3"):
    d = os.path.join(OUT, c)
    mj = json.load(open(os.path.join(d,"model.json"), encoding="utf-8"))
    pj = json.load(open(os.path.join(d,"parts.json"), encoding="utf-8"))
    cj = {}
    p = os.path.join(d,"compare.json")
    if os.path.exists(p): cj = json.load(open(p, encoding="utf-8"))
    print("### " + c)
    print("  L=%.2f W=%.2f H=%.2f SPAN=%.2f parts=%d explode=%.2f %s" % (
        mj["length_m"], mj.get("width_m",0), mj.get("height_m",0), mj.get("span_m",0),
        mj["parts_count"], mj["explode_total_m"], mj["engine"]))
    print("  keys: " + ", ".join(x["key"] for x in pj))
    for f in ("model.glb","exploded.png","assembled.png","compare_side.png","compare_top.png"):
        fp = os.path.join(d,f)
        if os.path.exists(fp):
            dim = ""
            if f.endswith(".png"):
                dim = " %dx%d" % Image.open(fp).size
            print("   %-18s %8.1f KB%s" % (f, os.path.getsize(fp)/1024.0, dim))
    for v, vv in cj.items():
        print("   compare %-5s IoU=%s aspect=%s" % (v, vv.get("iou"), vv.get("aspect_err_pct")))
    w = os.path.join(WEB, c)
    print("  web: " + str(sorted(os.listdir(w))))
