# -*- coding: utf-8 -*-
"""compare.py — 参考图 vs 渲染 轮廓对比图（左：参考 / 中：渲染 / 右：叠加）

用法: python compare.py <code> [side|top ...]
产物: 模型_装备/<code>/compare_<view>.png + compare.json（IoU、包围盒偏差）
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = r"D:\work\天穹谋断\破甲"
REF = os.path.join(BASE, "_ref")
OUT = os.path.join(BASE, "模型_装备")
WEB = r"D:\work\天穹谋断\apps\web\public\models"
BG = (5, 8, 15)
W = 900


def font(sz, bold=False):
    for p in (r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def ref_path(code, view):
    for n in (view, "plan" if view == "top" else None):
        if not n:
            continue
        p = os.path.join(REF, code, "%s_ref.png" % n)
        if os.path.exists(p):
            return p
    return None


def ref_mask(code, view):
    """优先用 measure.py 判定的目标连通域掩膜（权威剪影）；否则回退到阈值+填实"""
    p = ref_path(code, view)
    im = Image.open(p).convert("RGB")
    mp = os.path.join(REF, code, "%s_mask.png" % ("plan" if view == "top" and
                    not os.path.exists(os.path.join(REF, code, "top_mask.png")) else view))
    if os.path.exists(mp):
        mm = np.asarray(Image.open(mp).convert("L"))
        return im, mm > 127
    a = np.asarray(im).astype(np.int32)
    lum = (a[..., 0] * 299 + a[..., 1] * 587 + a[..., 2] * 114) // 1000
    m = lum < 244
    import measure as ME
    m = ME.fill_shape(m)
    return im, m


def render_mask(code, view):
    p = os.path.join(OUT, code, "ref_%s.png" % view)
    im = Image.open(p).convert("RGB")
    a = np.asarray(im).astype(np.int32)
    d = np.abs(a - np.array(BG, dtype=np.int32)).max(2)
    m = d > 16
    return im, m


def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def norm(mask, target_w=W):
    x0, y0, x1, y1 = bbox(mask)
    sub = mask[y0:y1, x0:x1]
    h = max(int(round(sub.shape[0] * target_w / float(sub.shape[1]))), 8)
    im = Image.fromarray((sub.astype(np.uint8)) * 255).resize((target_w, h), Image.BILINEAR)
    return np.asarray(im) > 127


def panel_ref(maskn):
    return Image.fromarray(np.where(maskn, 232, 255).astype(np.uint8)).convert("RGB")


def panel_render(code, view, maskn):
    return Image.fromarray(np.where(maskn, 205, 26).astype(np.uint8)).convert("RGB")


def overlay(a, b):
    h = max(a.shape[0], b.shape[0])
    w = a.shape[1]
    A = np.zeros((h, w), bool); B = np.zeros((h, w), bool)
    A[:a.shape[0]] = a
    B[:b.shape[0]] = b
    out = np.full((h, w, 3), 12, np.uint8)
    out[A & B] = (245, 245, 245)
    out[A & ~B] = (225, 70, 60)
    out[~A & B] = (60, 190, 225)
    inter = int((A & B).sum()); union = int((A | B).sum())
    return Image.fromarray(out), (inter / max(union, 1))


def photo_panel(code, view):
    """无三视图的型号（m1a2）：参考照片与渲染同高并置，不做 IoU"""
    import glob
    cands = sorted(glob.glob(os.path.join(REF, code, "*sidephoto*")) or
                   glob.glob(os.path.join(REF, code, "*side*.jpg")))
    if not cands:
        print("  no photo for", code); return None
    ph = Image.open(cands[0]).convert("RGB").crop((0, 880, 3840, 1900))
    rp = os.path.join(OUT, code, "ref_side.png")
    if not os.path.exists(rp):
        print("  no render for", code); return None
    rn_im = Image.open(rp).convert("RGB")
    H = 460
    ph2 = ph.resize((int(ph.width * H / ph.height), H), Image.LANCZOS)
    rn2 = rn_im.resize((int(rn_im.width * H / rn_im.height), H), Image.LANCZOS)
    Wtot = ph2.width + rn2.width + 60
    canvas = Image.new("RGB", (Wtot, H + 92), BG)
    canvas.paste(ph2, (0, 46))
    canvas.paste(rn2, (ph2.width + 40, 46))
    d = ImageDraw.Draw(canvas)
    d.text((8, 10), "参考照片 REFERENCE PHOTO", font=font(22, True), fill=(255, 220, 140))
    d.text((ph2.width + 48, 10), "渲染 RENDER（正交侧视）", font=font(22, True), fill=(150, 220, 255))
    d.text((8, H + 54),
           "%s / %s：Commons 无 M1 侧视三视图，参考为侧视照片（下缘草丛遮挡、炮口出画、轻度透视），"
           "故不做轮廓 IoU，仅同高并置比对；特征位以 refbuild/grid.py 格点读数锚定。" % (code, view),
           font=font(15), fill=(200, 200, 200))
    p = os.path.join(OUT, code, "compare_%s.png" % view)
    canvas.save(p)
    print("  %s/%s photo-compare -> %s" % (code, view, os.path.basename(p)))
    return {"code": code, "view": view, "iou": None, "file": "compare_%s.png" % view}


def do(code, view):
    rim, rm = ref_mask(code, view)
    gim, gm = render_mask(code, view)
    rn, gn = norm(rm), norm(gm)
    h = max(rn.shape[0], gn.shape[0])
    ys, xs = np.nonzero(rm); rh = ys.max() - ys.min() + 1
    ys2, xs2 = np.nonzero(gm); gh = ys2.max() - ys2.min() + 1
    aspect_err = (gh / float(xs2.max() - xs2.min() + 1)) / (rh / float(xs.max() - xs.min() + 1)) - 1.0
    ov, iou = overlay(rn, gn)

    head = 46
    canvas = Image.new("RGB", (W * 3 + 80, h + head + 26), BG)
    canvas.paste(panel_ref(rn), (0, head))
    canvas.paste(panel_render(code, view, gn), (W + 40, head))
    canvas.paste(ov, (2 * W + 80, head))
    d = ImageDraw.Draw(canvas)
    t = "参考 REFERENCE"
    d.text((10, 12), t, font=font(24, True), fill=(255, 220, 140))
    d.text((W + 50, 12), "渲染 RENDER", font=font(24, True), fill=(150, 220, 255))
    d.text((2 * W + 90, 12), "叠加 OVERLAY  IoU=%.3f" % iou, font=font(24, True),
           fill=(230, 230, 230))
    d.text((10, head + h + 4),
           "%s / %s : 参考轮廓 %dx%d px，渲染轮廓 %dx%d px，缩放后高宽比偏差 %+.1f%%（白=重合 红=仅参考 青=仅渲染）"
           % (code, view, xs.max() - xs.min() + 1, rh, xs2.max() - xs2.min() + 1, gh, 100 * aspect_err),
           font=font(17), fill=(200, 200, 200))
    p = os.path.join(OUT, code, "compare_%s.png" % view)
    canvas.save(p)
    print("  %s/%s IoU=%.3f aspect_err=%+.1f%% -> %s" % (code, view, iou, 100 * aspect_err, os.path.basename(p)))
    return {"code": code, "view": view, "iou": round(iou, 4),
            "aspect_err_pct": round(100 * aspect_err, 2),
            "ref_px": [int(xs.max() - xs.min() + 1), int(rh)],
            "render_px": [int(xs2.max() - xs2.min() + 1), int(gh)],
            "file": "compare_%s.png" % view}


def main():
    argv = [a for a in sys.argv[1:]]
    codes = [a for a in argv if not a.startswith("--") and a in ("f35a", "m1a2", "ab_flight3")] or ["f35a"]
    views = [a for a in argv if a in ("side", "top")] or ["side", "top"]
    for code in codes:
        res = []
        if not os.path.exists(os.path.join(REF, code, "measure.json")):
            for v in ["side"]:
                r0 = photo_panel(code, v)
                if r0:
                    res.append(r0)
            if res:
                json.dump({r["view"]: r for r in res},
                          open(os.path.join(OUT, code, "compare.json"), "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            continue
        for v in views:
            if not os.path.exists(os.path.join(OUT, code, "ref_%s.png" % v)):
                continue
            if not ref_path(code, v):
                continue
            res.append(do(code, v))
        if res:
            p = os.path.join(OUT, code, "compare.json")
            old = {}
            if os.path.exists(p):
                try:
                    old = json.load(open(p, encoding="utf-8"))
                except Exception:
                    old = {}
            old.update({r["view"]: r for r in res})
            json.dump(old, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


main()