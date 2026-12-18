# -*- coding: utf-8 -*-
"""measure.py — 参考图 -> 归一化量测表（Pillow + numpy）

流程: 载入 -> 二值化(去背景) -> 连通域标注 -> 取目标视图最大连通域 -> 逐列/逐行提取外轮廓
      -> 以实际米长为标尺归一化(px_per_m) -> 沿主轴每 2% 采一次截面 -> measure.json

用法: python measure.py [code ...]
产物: 破甲/_ref/<code>/measure.json  以及 <view>_mask.png / <view>_ref.png (调试图)
"""
import glob, json, os, sys
import numpy as np
from PIL import Image

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = r"D:\work\天穹谋断\破甲"
REF = os.path.join(BASE, "_ref")

CFG = {
    "f35a": {
        "glob": "*3_view*.png", "length_m": 15.75, "span_m": 10.70,
        "views": {"side": {"pick": "aspect_max", "t0": "left"},
                  "top": {"pick": "aspect_min", "t0": "top"}},
        "thr": 238,
    },
    "ab_flight3": {
        # 参考：burke.gif（FAS 转载的美国海军 DDG-51 侧视 + 平面二视图，船首朝右）
        "glob": "*burke.gif", "length_m": 154.9, "span_m": 20.1,
        "views": {"side": {"pick": "topmost", "t0": "right"},
                  "plan": {"pick": "bottommost", "t0": "right", "mode": "plan_h"}},
        "thr": 200,
    },
    "m1a2": {
        "glob": "*sidephoto*", "length_m": 9.77, "span_m": 3.66,
        "views": {"side": {"pick": "aspect_max", "t0": "left"}},
        "thr": 110, "photo": True,
    },
}


# ---------------------------------------------------------------- 连通域
def label(mask):
    """行程编码 + 并查集标注 8 连通域；返回 (labels_map, comps)"""
    h, w = mask.shape
    parent = []

    def find(a):
        r = a
        while parent[r] != r:
            r = parent[r]
        while parent[a] != r:
            parent[a], a = r, parent[a]
        return r

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    runs = []                     # (y, s, e, id)
    prev = []
    padded = np.zeros(w + 2, np.int8)
    for y in range(h):
        padded[1:-1] = mask[y]
        d = np.flatnonzero(np.diff(padded))
        cur = []
        for i in range(0, len(d), 2):
            s, e = int(d[i]), int(d[i + 1])
            rid = len(parent)
            parent.append(rid)
            cur.append((s, e, rid))
            for (ps, pe, pid) in prev:
                if ps <= e and s <= pe:          # 8 连通：允许斜接
                    union(rid, pid)
                elif ps > e + 1:
                    break
            runs.append((y, s, e, rid))
        prev = cur
    roots = {}
    for (y, s, e, rid) in runs:
        r = find(rid)
        if r not in roots:
            roots[r] = []
        roots[r].append((y, s, e))
    comps = []
    for r, rr in roots.items():
        area = sum(e - s for (y, s, e) in rr)
        ys = [x[0] for x in rr]; xs0 = [x[1] for x in rr]; xs1 = [x[2] for x in rr]
        comps.append({"id": r, "area": area, "runs": rr,
                      "bbox": (min(xs0), min(ys), max(xs1), max(ys))})
    comps.sort(key=lambda c: -c["area"])
    return comps


def fill_shape(mask):
    """把闭合轮廓线内部的空白填实（线图 -> 实心剪影）；外部背景不填。"""
    h, w = mask.shape
    comps = label(~mask)
    res = mask.copy()
    for c in comps:
        x0, y0, x1, y1 = c["bbox"]
        if x0 <= 0 or y0 <= 0 or x1 >= w - 1 or y1 >= h - 1:
            continue                       # 与图边相连 = 外部背景
        if c["area"] < 8:
            continue
        res |= comp_mask(c, mask.shape)
    return res


def comp_mask(comp, shape):
    m = np.zeros(shape, bool)
    for (y, s, e) in comp["runs"]:
        m[y, s:e] = True
    return m


# ---------------------------------------------------------------- 外轮廓
def edges_along_x(m):
    """逐列上下缘：返回 (x_list, top, bot) 像素"""
    cols = np.flatnonzero(m.any(0))
    xs, top, bot = [], [], []
    for x in cols:
        ys = np.flatnonzero(m[:, x])
        xs.append(int(x)); top.append(int(ys[0])); bot.append(int(ys[-1]))
    return np.array(xs), np.array(top), np.array(bot)


def edges_along_y(m):
    """逐行左右缘"""
    rows = np.flatnonzero(m.any(1))
    ys, le, ri = [], [], []
    for y in rows:
        xs = np.flatnonzero(m[y])
        ys.append(int(y)); le.append(int(xs[0])); ri.append(int(xs[-1]))
    return np.array(ys), np.array(le), np.array(ri)


def _rs(t, v, n=51):
    """按 t 单调重排后重采样（t0='right' 时 t 递减，np.interp 需要递增）"""
    order = np.argsort(t)
    return np.interp(np.linspace(0, 1, n), t[order], np.asarray(v)[order])


def resample(t_src, v_src, n=51, t0=0.0, t1=1.0):
    tt = np.linspace(t0, t1, n)
    return np.interp(tt, t_src, v_src)


def do(code):
    cfg = CFG[code]
    files = sorted(glob.glob(os.path.join(REF, code, cfg["glob"])))
    if not files:
        raise SystemExit("no ref image for %s (%s)" % (code, cfg["glob"]))
    f = files[-1]
    im = Image.open(f).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    alpha = a[..., 3]
    if cfg.get("photo"):
        # 照片：坦克为深色迷彩 / 亮色装甲，背景树木与草为中等亮度 —— 用亮度+饱和度混合阈值
        mx = a[..., :3].max(2); mn = a[..., :3].min(2)
        sat = (mx - mn) / np.maximum(mx, 1)
        mask = (lum < cfg["thr"]) & (sat < 0.55) & (alpha > 10)
    else:
        mask = (lum < cfg["thr"]) & (alpha > 10)
    mask = remove_specks(mask)
    mask = fill_shape(mask)          # 线图：把轮廓线围出的内部填实，得到真正的剪影
    comps = label(mask)
    big = [c for c in comps if c["area"] > 0.02 * comps[0]["area"]]
    print("[%s] %s comps=%d  big=%s" % (code, os.path.basename(f), len(comps),
                                        [(c["area"], c["bbox"]) for c in big[:5]]))
    out = {"code": code, "file": os.path.basename(f),
           "image": [im.width, im.height], "length_m": cfg["length_m"],
           "span_m": cfg["span_m"], "views": {}}

    def aspect(c):
        x0, y0, x1, y1 = c["bbox"]
        return (x1 - x0) / max(y1 - y0, 1)

    used = []
    for vname, vc in cfg["views"].items():
        cand = [c for c in big if all(abs(c["id"] - u["id"]) > 0 for u in used)]
        if not cand:
            continue
        if vc["pick"] == "aspect_max":
            c = max(cand, key=aspect)
        elif vc["pick"] == "aspect_min":
            tall = [x for x in cand if aspect(x) < 1.35] or cand
            c = min(tall, key=aspect)
        elif vc["pick"] == "topmost":
            big = [x for x in cand if x["area"] > 0.06 * cand[0]["area"]] or cand
            c = min(big, key=lambda x: x["bbox"][1])
        elif vc["pick"] == "bottommost":
            big = [x for x in cand if x["area"] > 0.06 * cand[0]["area"]] or cand
            c = max(big, key=lambda x: x["bbox"][3])
        else:
            c = cand[0]
        used.append(c)
        m = comp_mask(c, mask.shape)
        x0, y0, x1, y1 = c["bbox"]
        sub = m[y0:y1 + 1, x0:x1 + 1]
        Image.fromarray((sub * 255).astype(np.uint8)).save(
            os.path.join(REF, code, "%s_mask.png" % vname))
        crop = im.crop((x0, y0, x1 + 1, y1 + 1))
        bg = Image.new("RGBA", crop.size, (255, 255, 255, 255))
        bg.alpha_composite(crop)
        bg.convert("RGB").save(os.path.join(REF, code, "%s_ref.png" % vname))

        if vc.get("mode") == "plan_h":
            # 平面图：横向为舰长，纵向为宽度
            xs, top, bot = edges_along_x(sub)
            px_per_m = (xs[-1] - xs[0]) / cfg["length_m"]
            t = ((xs[-1] - xs) if vc["t0"] == "right" else (xs - xs[0])) / float(xs[-1] - xs[0])
            ctr = float(np.median((top + bot) / 2.0))
            half = np.abs(bot - top) / 2.0 / px_per_m
            n = 51
            out["views"]["plan"] = {
                "px_per_m": round(px_per_m, 4),
                "beam_m_measured": round(float(half.max() * 2), 3),
                "sections": [{"x": round(float(xx) * cfg["length_m"], 3),
                              "half_y": round(float(h), 3)}
                             for xx, h in zip(np.linspace(0, 1, n),
                                              _rs(t, half))],
            }
        elif vname == "top":
            ys, le, ri = edges_along_y(sub)
            px_per_m = (ys[-1] - ys[0]) / cfg["length_m"]
            if vc["t0"] == "top":
                t = (ys - ys[0]) / float(ys[-1] - ys[0])
            else:
                t = (ys[-1] - ys) / float(ys[-1] - ys[0])
            ctr = (le + ri) / 2.0
            ctr = float(np.median(ctr))
            half_hi = np.abs(ri - ctr) / px_per_m
            half_lo = np.abs(le - ctr) / px_per_m
            n = 51
            out["views"]["top"] = {
                "px_per_m_len": round(px_per_m, 4),
                "px_per_m_span": round((ri.max() - le.min()) / (2 * cfg["span_m"] / 2.0), 4),
                "span_m_measured": round(float(max(half_hi.max(), half_lo.max()) * 2), 3),
                "sections": [{"x": round(float(xx) * cfg["length_m"], 3),
                              "half_y_lo": round(float(l), 3),
                              "half_y_hi": round(float(h), 3)}
                             for xx, l, h in zip(np.linspace(0, 1, n),
                                                 np.interp(np.linspace(0, 1, n), t, half_lo),
                                                 np.interp(np.linspace(0, 1, n), t, half_hi))],
            }
        else:
            xs, top, bot = edges_along_x(sub)
            px_per_m = (xs[-1] - xs[0]) / cfg["length_m"]
            if vc["t0"] == "left":
                t = (xs - xs[0]) / float(xs[-1] - xs[0])
            else:
                t = (xs[-1] - xs) / float(xs[-1] - xs[0])
            zlo = (bot.max() - bot) / px_per_m
            zhi = (bot.max() - top) / px_per_m
            n = 51
            tt = np.linspace(0, 1, n)
            out["views"]["side"] = {
                "px_per_m": round(px_per_m, 4),
                "height_m": round(float((bot - top).max() / px_per_m), 3),
                "z_hi_max": round(float(zhi.max()), 3),
                "z_hi_max_x": round(float(xs[int(np.argmax(zhi))]) * cfg["length_m"] / (xs[-1] - xs[0]), 3),
                "sections": [{"x": round(float(xx) * cfg["length_m"], 3),
                              "z_lo": round(float(a1), 3), "z_hi": round(float(a2), 3)}
                             for xx, a1, a2 in zip(tt, _rs(t, zlo), _rs(t, zhi))],
            }
        print("   %-5s px_per_m=%.3f  bbox=%s" % (vname, px_per_m, (x0, y0, x1, y1)))
    with open(os.path.join(REF, code, "measure.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("   -> measure.json")
    return out


def remove_specks(mask, minruns=2):
    """去掉孤立像素（上下都没有邻居的 1 像素线）"""
    m = mask.copy()
    up = np.zeros_like(m); up[1:] = m[:-1]
    dn = np.zeros_like(m); dn[:-1] = m[1:]
    lf = np.zeros_like(m); lf[:, 1:] = m[:, :-1]
    rt = np.zeros_like(m); rt[:, :-1] = m[:, 1:]
    nb = up.astype(np.int8) + dn + lf + rt
    m &= nb >= minruns
    return m


if __name__ == "__main__":
    codes = [a for a in sys.argv[1:] if not a.startswith("-")] or ["f35a"]
    for c in codes:
        try:
            o = do(c)
            for v, d in o["views"].items():
                secs = d["sections"]
                print("   %s: %d sections, first=%s mid=%s last=%s" % (
                    v, len(secs), secs[0], secs[len(secs) // 2], secs[-1]))
        except Exception as e:
            import traceback; traceback.print_exc()