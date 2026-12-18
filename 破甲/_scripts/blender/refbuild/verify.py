# -*- coding: utf-8 -*-
"""verify.py — 轮廓逐站偏差表（参考 vs 渲染），单位 m，按全长百分比给出
用法: python verify.py <code> [side|top]
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare as C

BASE = C.BASE


def prof(mask, n=21):
    """沿水平轴归一化 0..1 取 上缘/下缘（相对 bbox 顶/底，单位=bbox宽）"""
    x0, y0, x1, y1 = C.bbox(mask)
    sub = mask[y0:y1, x0:x1]
    w = sub.shape[1]
    top, bot = np.zeros(len(sub[0])), np.zeros(len(sub[0]))
    for i in range(w):
        ys = np.nonzero(sub[:, i])[0]
        top[i] = ys.min() if len(ys) else np.nan
        bot[i] = ys.max() if len(ys) else np.nan
    t = np.linspace(0, 1, n)
    idx = (t * (w - 1)).astype(int)
    return t, top[idx] / w, bot[idx] / w, sub


def run(code, view, L):
    _, rm = C.ref_mask(code, view)
    _, gm = C.render_mask(code, view)
    t, rt, rb, rs = prof(rm)
    _, gt, gb, gs = prof(gm)
    print("== %s / %s  (长度基准 %.2f m)  参考高/宽=%.3f 渲染高/宽=%.3f" % (
        code, view, L, rs.shape[0] / float(rs.shape[1]), gs.shape[0] / float(gs.shape[1])))
    print("  t     参考上/下(m)      渲染上/下(m)      Δ上     Δ下")
    worst = 0.0
    for i in range(len(t)):
        d1 = (gt[i] - rt[i]) * L
        d2 = (gb[i] - rb[i]) * L
        worst = max(worst, abs(d1), abs(d2))
        print("  %.2f   %6.2f %6.2f    %6.2f %6.2f   %+5.2f  %+5.2f" % (
            t[i], (rs.shape[0] / float(rs.shape[1]) - rt[i]) * L,
            (rs.shape[0] / float(rs.shape[1]) - rb[i]) * L,
            (gs.shape[0] / float(gs.shape[1]) - gt[i]) * L,
            (gs.shape[0] / float(gs.shape[1]) - gb[i]) * L, d1, d2))
    print("  max |Δ| = %.2f m = %.1f%% 全长" % (worst, 100 * worst / L))


if __name__ == "__main__":
    code = sys.argv[1] if len(sys.argv) > 1 else "f35a"
    views = [a for a in sys.argv[2:] if a in ("side", "top")] or ["side"]
    L = float(json.load(open(os.path.join(C.REF, code, "measure.json"), encoding="utf-8"))["length_m"])
    for v in views:
        run(code, v, L)
