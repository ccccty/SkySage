# -*- coding: utf-8 -*-
"""annotate.py — 在爆炸渲染图上叠加编号圆点 / 部件清单（含部件参数）/ 型号参数 SPEC 卡片 /
爆炸关系 / 尺寸线 / 比例尺 / 页脚。

版面以 2560×1440 为设计基准（design unit），坐标全部乘以 S = 输出宽/2560，
因此 3200×1800 与 2560×1440 输出等比，字号/线宽/留白不跑版。

用法:
  python annotate.py --model-dir "<型号目录>"
  python annotate.py --model-dir ... --width 3200 --height 1800
"""
import argparse, json, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BG = (5, 8, 15, 255)
INK = (230, 236, 245, 255)
DIM = (127, 139, 158, 255)
FAINT = (74, 86, 104, 255)
ACCENT = (86, 168, 232, 255)
PARAM = (143, 163, 191, 255)          # #8fa3bf 参数行
LINE = (28, 40, 56, 255)
DOTBG = (10, 18, 32, 255)
SS = 2                                 # 超采样倍数
DESIGN_W = 2560.0

S = 1.0                                # design → output 缩放，annotate() 里赋值

FONTS = {
    "bold": ("C:/Windows/Fonts/msyhbd.ttc", 0),
    "reg": ("C:/Windows/Fonts/msyh.ttc", 0),
    "mono": ("C:/Windows/Fonts/consola.ttf", 0),
    "monob": ("C:/Windows/Fonts/consolab.ttf", 0),
}
_cached = {}


def font(kind, size):
    key = (kind, size)
    if key in _cached:
        return _cached[key]
    path, idx = FONTS[kind]
    f = ImageFont.truetype(path, max(int(round(size * S * SS)), 6), index=idx)
    _cached[key] = f
    return f


def hexrgb(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def px(v):
    return v * S * SS


def text(d, xy, s, fnt, fill, anchor="la"):
    d.text((px(xy[0]), px(xy[1])), s, font=fnt, fill=fill, anchor=anchor)


def track_text(d, xy, s, fnt, fill, tracking=0.0, anchor="la"):
    """带字距的文本（用于英文小标题）。"""
    x, y = px(xy[0]), px(xy[1])
    tr = tracking * S * SS
    if anchor == "ra":
        w = sum(d.textlength(ch, font=fnt) for ch in s) + tr * max(len(s) - 1, 0)
        x -= w
    for ch in s:
        d.text((x, y), ch, font=fnt, fill=fill, anchor="la")
        x += d.textlength(ch, font=fnt) + tr


def run_width(d, s, mf, rf):
    w = 0.0
    for ch in s:
        w += d.textlength(ch, font=(rf if ord(ch) > 127 else mf))
    return w


def draw_runs(d, xy, s, mf, rf, fill, anchor="la"):
    """CJK 用 msyh、ASCII 用 consola 混排：等宽数字右对齐同时不出现豆腐块。"""
    x, y = px(xy[0]), px(xy[1])
    if anchor != "la":
        w = run_width(d, s, mf, rf)
        x -= w if anchor == "ra" else w / 2.0
    for ch in s:
        fnt = rf if ord(ch) > 127 else mf
        d.text((x, y), ch, font=fnt, fill=fill, anchor="la")
        x += d.textlength(ch, font=fnt)


def wrap(d, s, fnt, maxw):
    lines, cur = [], ""
    for ch in s:
        if d.textlength(cur + ch, font=fnt) > maxw * S * SS:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def pack(d, segs, fnt, maxw, maxlines=2, sep=" · "):
    """把若干「名称 数值」段压成 maxlines 行紧凑文本（放不下就截断丢尾）。"""
    lines, cur = [], ""
    for seg in segs:
        cand = seg if not cur else cur + sep + seg
        if d.textlength(cand, font=fnt) <= maxw * S * SS:
            cur = cand
            continue
        if cur:
            lines.append(cur)
            if len(lines) >= maxlines:
                return lines
        cur = seg
        while d.textlength(cur, font=fnt) > maxw * S * SS and len(cur) > 6:
            cur = cur[:-2] + "…"
    if cur and len(lines) < maxlines:
        lines.append(cur)
    return lines[:maxlines]


def measure_runs(d, s, mf, rf):
    return sum(d.textlength(ch, font=(rf if ord(ch) > 127 else mf)) for ch in s)


def pack_runs(d, segs, mf, rf, maxw, maxlines=2, sep=" · "):
    """按 CJK/ASCII 混排真实宽度压行，保证不溢出列宽。"""
    limit = maxw * S * SS
    lines, cur = [], ""
    for seg in segs:
        cand = seg if not cur else cur + sep + seg
        if measure_runs(d, cand, mf, rf) <= limit:
            cur = cand
            continue
        if cur:
            lines.append(cur)
            if len(lines) >= maxlines:
                return lines
        cur = seg
        while measure_runs(d, cur, mf, rf) > limit and len(cur) > 6:
            cur = cur[:-2] + "…"
    if cur and len(lines) < maxlines:
        lines.append(cur)
    return lines[:maxlines]


def hline(d, x0, x1, y, fill, w=1):
    d.line([(px(x0), px(y)), (px(x1), px(y))], fill=fill, width=max(int(w * S * SS), 1))


def vline(d, x, y0, y1, fill, w=1):
    d.line([(px(x), px(y0)), (px(x), px(y1))], fill=fill, width=max(int(w * S * SS), 1))


def circle(d, cx, cy, r, fill=None, outline=None, w=2):
    d.ellipse([px(cx - r), px(cy - r), px(cx + r), px(cy + r)],
              fill=fill, outline=outline, width=max(int(w * S * SS), 1))


def rect(d, x0, y0, x1, y1, fill=None, outline=None, w=1):
    d.rectangle([px(x0), px(y0), px(x1), px(y1)], fill=fill, outline=outline,
                width=max(int(w * S * SS), 1))


def compose(base_path, size, bg=BG):
    img = Image.open(base_path).convert("RGBA")
    if img.size != size:
        img = img.resize(size, Image.LANCZOS)
    b = Image.new("RGBA", size, bg)
    return Image.alpha_composite(b, img)


def glow(size, center, radius, color, alpha=42):
    g = Image.new("RGBA", (size[0] // 4, size[1] // 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    c = (center[0] / 4, center[1] / 4)
    r = radius / 4
    for i in range(12, 0, -1):
        k = i / 12.0
        d.ellipse([c[0] - r * k, c[1] - r * k * 0.42, c[0] + r * k, c[1] + r * k * 0.42],
                  fill=(color[0], color[1], color[2], int(alpha * (1 - k) ** 1.4)))
    g = g.filter(ImageFilter.GaussianBlur(6))
    return g.resize(size, Image.BICUBIC)


def dither(img):
    """±0.5 LSB 三角分布抖动：8-bit 输出也不出现色带（无 numpy 时原样返回）。"""
    try:
        import numpy as np
    except Exception:
        return img
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    rng = np.random.default_rng(20261124)
    noise = (rng.random(a.shape, dtype=np.float32) + rng.random(a.shape, dtype=np.float32) - 1.0)
    out = np.clip(a + np.round(noise * 0.5).astype(np.int16), 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def param_segments(P, i, limit=3, clip=30):
    """取某部件的 2–3 条参数，压成「名称 数值」短段。"""
    rows = (P[i].get("params") or [])[:limit]
    segs = []
    for p in rows:
        v = p.get("value")
        u = p.get("unit") or ""
        if isinstance(v, float):
            vs = ("%.2f" % v).rstrip("0").rstrip(".")
        else:
            vs = str(v)
        if u and u not in vs:
            vs = "%s %s" % (vs, u)
        if len(vs) > clip:
            vs = vs[:clip] + "…"
        segs.append("%s %s" % (p.get("name", ""), vs))
    return segs


def annotate(model_dir, src, dst, W, H):
    global S
    S = W / DESIGN_W
    _cached.clear()

    with open(os.path.join(model_dir, "anno.json"), encoding="utf-8") as f:
        A = json.load(f)
    with open(os.path.join(model_dir, "parts.json"), encoding="utf-8") as f:
        P = json.load(f)
    if isinstance(P, dict):
        P = P.get("parts") or []
    # anno.json 里的 dots/dim 是"输出像素"坐标（建模时按 RES_X/RES_Y 投影），
    # 这里换回设计单位，绘制时统一乘 S。
    for dot in A.get("dots", []):
        for k in ("x", "y", "top", "r"):
            if isinstance(dot.get(k), (int, float)):
                dot[k] = dot[k] / S
    size = (W, H)
    base = compose(os.path.join(model_dir, src), size)
    base = Image.alpha_composite(base, glow(size, (W * 0.5, H * 0.50), W * 0.42,
                                            (40, 80, 130), 30))
    ov = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # ---------- 顶部
    text(d, (78, 54), A["title"], font("bold", 56), INK)
    track_text(d, (80, 132), A.get("title_en", ""), font("mono", 21), ACCENT, tracking=2.6)
    hline(d, 78, 2482, 176, LINE, 1)
    hline(d, 78, 300, 176, hexrgb("#3f6f9e"), 2)
    text(d, (78, 190), A.get("spec", ""), font("mono", 21), DIM)
    tag = os.path.basename(model_dir).upper().replace("_", "-")
    track_text(d, (2482, 196), "EXPLODED VIEW / %s" % tag, font("mono", 19), FAINT,
               tracking=2.2, anchor="ra")

    # ---------- 左侧部件清单（列宽较原版收窄 8%）
    LX, LW = 78, 346 * 0.92            # 列宽 346 -> 318
    RX0 = LX + LW
    TXX = LX + 46
    TW = RX0 - TXX - 6
    text(d, (LX, 286), A["left_header"], font("bold", 21), ACCENT)
    hline(d, LX, RX0, 320, LINE, 1)
    # 行高自适应：8 件型号（S-400）也不会压到页脚 / 比例尺
    n_items = min(len(A["dots"]), len(P))
    y = 336
    step = min(122.0, (1288.0 - y) / max(n_items, 1))
    note_sz = 14 if step >= 118 else 13.2
    name_sz = 25 if step >= 118 else 23.5
    par_sz = 11.5 if step >= 118 else 11.0
    for i in range(n_items):
        p = P[i]
        yy = y
        circle(d, LX + 17, yy + 14, 15, fill=hexrgb("#0a1420"), outline=hexrgb(p["color"]), w=2)
        text(d, (LX + 17, yy + 14), "%02d" % (i + 1), font("monob", 14), INK, anchor="mm")
        text(d, (TXX, yy - 2), p["name"], font("bold", name_sz), INK)
        text(d, (TXX, yy + 27), p["key"], font("mono", 14), hexrgb(p["color"]))
        nl = wrap(d, p["note"], font("reg", note_sz), TW)
        lead = note_sz * 1.18
        has_par = bool(P[i].get("params"))
        note_lines = 1 if has_par else 2
        for j, ln in enumerate(nl[:note_lines]):
            text(d, (TXX, yy + 44 + j * lead), ln, font("reg", note_sz), DIM)
        # 部件参数：小一号字、#8fa3bf、紧凑排列（最多 2 行），起点随 note 行数下移
        plines = pack_runs(d, param_segments(P, i), font("mono", par_sz),
                           font("reg", par_sz), TW, 2)
        par_y = yy + 44 + note_lines * lead + 8
        for j, ln in enumerate(plines):
            draw_runs(d, (TXX, par_y + j * (par_sz * 1.30)), ln,
                      font("mono", par_sz), font("reg", par_sz), PARAM)
        hline(d, LX, RX0, y + step - 3, LINE, 1)
        y += step

    # ---------- 右上角型号参数 SPEC 卡片
    RX, RW = 2132, 350
    card = A.get("spec_card") or []
    try:      # 以参数库为准（anno.json 可能是旧构建产物）
        import partparams as _PP
        _rows = _PP.spec_rows(os.path.basename(model_dir.rstrip("\\/")), 6)
        if _rows:
            card = [{"name": r["name"], "text": r["card_text"]} for r in _rows]
    except Exception:
        pass
    cy0 = 268
    rows_h = len(card) * 26
    cy1 = cy0 + 44 + rows_h + 8
    rect(d, RX - 16, cy0, 2490, cy1, fill=(9, 15, 26, 235), outline=(38, 58, 84, 255), w=1)
    hline(d, RX - 16, 2490, cy0, hexrgb("#3f6f9e"), 2)
    text(d, (RX, cy0 + 14), "型号参数 / SPEC", font("bold", 19), ACCENT)
    ry = cy0 + 42
    for r in card:
        text(d, (RX, ry), r["name"], font("reg", 15), FAINT)
        draw_runs(d, (2472, ry - 1), r["text"], font("mono", 15), font("reg", 15),
                  (196, 208, 224, 255), anchor="ra")
        ry += 26
    text(d, (RX, cy1 + 6), "参数口径：公开资料 / 库内文献（详见 parts.json）",
         font("reg", 13), (60, 74, 92, 255))

    # ---------- 右侧爆炸关系（顺延到卡片下方）
    yy = cy1 + 46
    text(d, (RX, yy), A["right_header"], font("bold", 21), ACCENT)
    hline(d, RX, 2482, yy + 34, LINE, 1)
    yy += 54
    for ln in A.get("paragraph", []):
        for sub in wrap(d, ln, font("reg", 19), RW):
            text(d, (RX, yy), sub, font("reg", 19), (183, 194, 210, 255))
            yy += 27
        yy += 2
    yy += 12
    hline(d, RX, 2482, yy, LINE, 1)
    yy += 16
    text(d, (RX, yy), "位移", font("reg", 17), FAINT)
    track_text(d, (RX + 40, yy + 1), "/ DISPLACEMENT", font("mono", 15), FAINT, tracking=1.4)
    yy += 26
    for o in A.get("offsets", []):
        text(d, (RX, yy), "%02d" % o["n"], font("monob", 16), DIM)
        text(d, (RX + 34, yy), o["key"][:16], font("mono", 16), (150, 162, 180, 255))
        text(d, (2482, yy), "%+.2f m" % o["v"], font("mono", 16), INK, anchor="ra")
        yy += 24
    yy += 14
    hline(d, RX, 2482, yy, LINE, 1)
    yy += 16
    for k, v in (("总爆炸位移", "%.2f m" % max(o["v"] for o in A["offsets"])),
                 ("部件数", "%d" % len(P)),
                 ("数据格式", "parts.json / GLB")):
        text(d, (RX, yy), k, font("reg", 17), FAINT)
        text(d, (2482, yy), v, font("mono", 17), (150, 162, 180, 255), anchor="ra")
        yy += 26

    # ---------- 编号圆点 + 引线
    for dot in A["dots"]:
        x, yc, top, r = dot["x"], dot["y"], dot["top"], dot["r"]
        above = (top - 62) > 250
        dy = (top - 52) if above else (yc + 62)
        r_dot = 15
        y_from = dy + (r_dot + 3) if above else dy - (r_dot + 3)
        y_to = (top - r - 6) if above else (yc + r + 6)
        d.line([(px(x), px(y_from)), (px(x), px(y_to))],
               fill=(150, 178, 208, 120), width=max(int(1.2 * S * SS), 1))
        circle(d, x, yc, max(r, 4) + 5, outline=(120, 160, 200, 55), w=1)
        circle(d, x, dy, r_dot, fill=hexrgb("#0a1420"), outline=ACCENT, w=2)
        text(d, (x, dy), "%02d" % dot["n"], font("monob", 14), INK, anchor="mm")

    # ---------- 爆炸位移尺寸线（轴线关系标注）
    dd = A.get("dots", [])
    if dd and A.get("dim", {}).get("axis") == "z":
        # 垂直分层爆炸（航母）：画竖向尺寸线，避免与舰体长度线混淆
        xl = max(d0["x"] + d0["r"] for d0 in dd) + 64
        y0 = min(d0["y"] - d0["r"] for d0 in dd) - 8
        y1 = max(d0["y"] + d0["r"] for d0 in dd) + 8
        for d0 in dd:
            d.line([(px(d0["x"] + d0["r"] + 6), px(d0["y"])), (px(xl), px(d0["y"]))],
                   fill=(120, 152, 190, 70), width=max(int(1 * S * SS), 1))
            circle(d, xl, d0["y"], 2.4, fill=(150, 182, 215, 170))
        vline(d, xl, y0, y1, (140, 172, 205, 130), 1.2)
        for yy0 in (y0, y1):
            d.line([(px(xl - 7), px(yy0)), (px(xl + 7), px(yy0))],
                   fill=(160, 190, 220, 170), width=max(int(1.2 * S * SS), 1))
        lab = A.get("dim", {}).get("label", "")
        if lab:
            mid = (y0 + y1) / 2.0
            wlab = d.textlength(lab, font=font("reg", 17))
            d.rectangle([(px(xl + 10), px(mid) - px(12)), (px(xl + 10) + wlab + px(24), px(mid) + px(12))],
                        fill=BG)
            text(d, (xl + 22, mid - 10), lab, font("reg", 17), (166, 186, 210, 255), anchor="la")
    elif dd:
        xs = [d0["x"] for d0 in dd]
        x0, x1 = min(xs), max(xs)
        DY = max(d0["y"] + d0["r"] for d0 in dd) + 92
        for d0 in dd:
            d.line([(px(d0["x"]), px(d0["y"] + d0["r"] + 10)), (px(d0["x"]), px(DY))],
                   fill=(120, 152, 190, 70), width=max(int(1 * S * SS), 1))
            circle(d, d0["x"], DY, 2.4, fill=(150, 182, 215, 170))
        hline(d, x0, x1, DY, (140, 172, 205, 130), 1.2)
        for xx in (x0, x1):
            d.line([(px(xx), px(DY - 7)), (px(xx), px(DY + 7))],
                   fill=(160, 190, 220, 170), width=max(int(1.2 * S * SS), 1))
        dim = A.get("dim", {})
        lab = dim.get("label", "")
        if lab:
            mid = (x0 + x1) / 2.0
            wlab = d.textlength(lab, font=font("reg", 17))
            d.rectangle([(px(mid) - wlab / 2 - px(12), px(DY + 8)),
                         (px(mid) + wlab / 2 + px(12), px(DY + 32))], fill=BG)
            text(d, (mid, DY + 13), lab, font("reg", 17), (166, 186, 210, 255), anchor="ma")

    # ---------- 底部数据条
    kv = A.get("kv", [])
    if kv:
        KX0, KX1, KY = 486, 2076, 1012
        hline(d, KX0, KX1, KY - 26, LINE, 1)
        n = len(kv)
        step = (KX1 - KX0) / float(n)
        for i, (k, v) in enumerate(kv):
            x = KX0 + step * i
            if i:
                vline(d, x - 26, KY - 10, KY + 78, LINE, 1)
            text(d, (x, KY), k, font("reg", 16), FAINT)
            text(d, (x, KY + 24), v, font("bold", 33), INK)
            text(d, (x, KY + 78), "SPEC / %02d" % (i + 1), font("mono", 13), (60, 72, 88, 255))

    # ---------- 比例尺
    sc = A.get("scale", {})
    ppm = sc.get("px_per_m", 0)
    if ppm:
        ppm_d = ppm / S        # 设计单位下的 px/m（anno.json 按设计分辨率给出）
        bx, by = 520, 1256      # 数据条下方的空白带，避开左侧清单与页脚
        seg = ppm_d * 1.0
        text(d, (bx, by - 30), "SCALE", font("mono", 15), FAINT)
        for t in (0, 0.5, 1.0):
            xx = bx + seg * t
            d.line([(px(xx), px(by - 9)), (px(xx), px(by))], fill=DIM, width=max(int(S * SS), 1))
        hline(d, bx, bx + seg, by - 9, DIM, 1.2)
        text(d, (bx + seg + 12, by - 12), "1 m", font("mono", 16), DIM)
        text(d, (bx, by + 4), "0", font("mono", 14), FAINT)

    # ---------- 页脚
    hline(d, 78, 2482, 1320, LINE, 1)
    text(d, (78, 1334), A.get("footer", ""), font("reg", 17), FAINT)
    text(d, (2482, 1334), "CONFIDENTIAL / 内部研判用", font("reg", 17), FAINT, anchor="ra")

    out = base.copy()
    out = Image.alpha_composite(out, ov.resize(size, Image.LANCZOS))
    out = dither(out)
    out.save(dst, optimize=True)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--in", dest="src", default="exploded_raw.png")
    ap.add_argument("--out", dest="dst", default="exploded.png")
    ap.add_argument("--width", type=int, default=3200)
    ap.add_argument("--height", type=int, default=1800)
    ap.add_argument("--also-assembled", action="store_true", default=True)
    a = ap.parse_args()
    md = a.model_dir
    dst = annotate(md, a.src, os.path.join(md, a.dst), a.width, a.height)
    print("wrote", dst, os.path.getsize(dst))
    # 合体图：仅合成背景（保留 16-bit 原始图的可读性，输出抖动抑制色带）
    asm_raw = os.path.join(md, "assembled_raw.png")
    if a.also_assembled and os.path.exists(asm_raw):
        img = compose(asm_raw, (a.width, a.height))
        p = os.path.join(md, "assembled.png")
        dither(img).save(p, optimize=True)
        print("wrote", p, os.path.getsize(p))


if __name__ == "__main__":
    main()