# -*- coding: utf-8 -*-
"""fetch_patient.py — 耐心抓取（upload.wikimedia.org 会 429 限流）：每轮只试一次，轮间长睡。
用法: python fetch_patient.py [rounds]
"""
import os, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refetch as R

TARGETS = [
    ("ab_flight3", "ab_flight3_line.png",
     "https://upload.wikimedia.org/wikipedia/commons/c/c0/Arleigh_Burke_class_destroyer_Flight_1_line_drawing.png"),
    ("m1a2", "m1a2_sil.png",
     "https://upload.wikimedia.org/wikipedia/commons/1/14/M1_Abrams_vs_FMBT_silhouette_comparison_flank.png"),
    ("m1a2", "m1a2_tusk.png",
     "https://upload.wikimedia.org/wikipedia/commons/8/8c/M1_Abrams-TUSK_%28hy%29.png"),
]


def variants(url):
    return [url,
            url.replace("/commons/", "/commons/thumb/") + "/640px-" + url.split("/")[-1]]


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    todo = list(TARGETS)
    for r in range(rounds):
        still = []
        for (code, fn, url) in todo:
            path = os.path.join(R.REF, code, fn)
            if os.path.exists(path) and os.path.getsize(path) > 4096:
                print("done already", fn); continue
            ok = False
            for u in variants(url):
                try:
                    n = R.download(u, path, tries=1)
                    print("%s OK %s %d" % (time.strftime("%H:%M:%S"), fn, n)); ok = True; break
                except Exception as e:
                    print("%s fail %s %s" % (time.strftime("%H:%M:%S"), fn, str(e)[:80]))
            if not ok:
                still.append((code, fn, url))
        todo = still
        if not todo:
            print("ALL DONE"); break
        time.sleep(45)
    print("left:", [t[1] for t in todo])


main()
