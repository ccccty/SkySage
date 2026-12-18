# -*- coding: utf-8 -*-
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(r"D:\work\天穹谋断\破甲\_scripts\catalog")))
sys.stdout.reconfigure(encoding="utf-8")
import governance as G
c = G.Corpus()
for t in ["Scud", "THAAD", "SM-3", "PAC-3", "V-2", "F-16", "Iskander", "Pershing", "Patriot", "Tomahawk"]:
    ex = c.get_en(t)
    print("==", t, "len", len(ex))
    print("   ", (ex or "")[:220].replace("\n", " "))
