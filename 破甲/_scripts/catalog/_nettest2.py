# -*- coding: utf-8 -*-
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import catalog as CAT
for q in ["Scud", "SM-3", "PAC-3", "V-2", "F-16"]:
    d = CAT.cached_json("gvxs_" + __import__("hashlib").md5(q.encode()).hexdigest()[:16],
                        CAT.EN_API, {"action": "query", "list": "search", "srsearch": q,
                                     "srlimit": 3, "format": "json", "formatversion": 2})
    hits = [h["title"] for h in (d.get("query", {}).get("search") or [])]
    print(q, "->", hits)
