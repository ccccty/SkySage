# -*- coding: utf-8 -*-
"""grab.py — 按确切文件名抓取单张参考图（Commons），带 429 退避。
用法: python grab.py <code> <outname> <width> "<File:Title>" [more titles...]
"""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refetch as R

code, outname, width = sys.argv[1], sys.argv[2], int(sys.argv[3])
titles = sys.argv[4:]
d = os.path.join(R.REF, code)
os.makedirs(d, exist_ok=True)
mj = os.path.join(d, "manifest.json")
man = json.load(open(mj, encoding="utf-8")) if os.path.isfile(mj) else []
have = {m.get("out") for m in man}
for i, t in enumerate(titles):
    try:
        it = R.info(t)
    except Exception as e:
        print("info FAIL", t, repr(e)); continue
    if not it:
        print("no imageinfo", t); continue
    ext = {"image/png": "png", "image/jpeg": "jpg"}.get(it["mime"], "png")
    fn = "%s_%s.%s" % (code, outname if len(titles) == 1 else outname + str(i + 1), ext)
    if fn in have:
        print("skip existing", fn); continue
    url = it.get("thumburl") or it["url"]
    if width and width < it["w"]:
        url = R.API  # placeholder
        url = ("https://upload.wikimedia.org/wikipedia/commons/thumb/%s/%s/%s/%dpx-%s.png"
               % (it["url"].split("/wikipedia/commons/")[1].split("/")[0],
                  it["url"].split("/wikipedia/commons/")[1].split("/")[1],
                  it["url"].split("/")[-1], width, os.path.basename(it["url"])))
    path = os.path.join(d, fn)
    try:
        n = R.download(url, path)
    except Exception as e:
        # 退回 thumburl
        try:
            n = R.download(it.get("thumburl") or it["url"], path)
        except Exception as e2:
            print("dl FAIL", t, repr(e2)); continue
    print("saved %s %.1f KB  (%dx%d)" % (fn, n / 1024.0, it["w"], it["h"]))
    it2 = dict(it); it2["file"] = fn; it2["out"] = fn; it2["bytes"] = n
    man.append(it2)
json.dump(man, open(mj, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
R.write_sources()
