# -*- coding: utf-8 -*-
"""ref_f35a.py — 按参考图量测重建 F-35A（三视图：File:Lockheed Martin F-35A Lightning II 3-view drawing.png）

数据来源：_ref/f35a/measure.json（side / top 两个视图，px_per_m=44.95，全长 15.75 m 标定）
几何：机身 = 侧视上下缘 + 俯视半宽 的截面放样；主翼/平尾/垂尾 = 俯视轮廓与侧视高度直接取点。
"""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, loft_y, ring, rrect,
                        cyl, airfoil, VKit, log, _obj, join)
from missilelib import _finish, nozzle
import refdata as RD

CODE = "f35a"
L = 15.75


# ---------------------------------------------------------------- 量测曲线
def hw_fus(x):
    """机身半宽：机头段用俯视实测；机翼段收窄到 1.45（外轮廓由主翼补足）；尾锥收束"""
    if x <= 4.30:
        return float(RD.sample(CODE, "top", x, "hi"))
    if x < 5.60:
        t = (x - 4.30) / 1.30
        return 1.19 + (1.45 - 1.19) * t
    if x <= 12.30:
        return 1.45
    return 1.45 - (1.45 - 0.56) * ((x - 12.30) / 2.75) ** 1.5


def z_top_fus(x):
    """机身顶（脊线）：座舱段用 windshield 基线插值（气泡舱盖为独立部件）"""
    if x <= 2.20:
        return float(RD.sample(CODE, "side", x, "hi", smooth_k=3))
    if x <= 7.00:
        return 2.10 + (2.24 - 2.10) * (x - 2.20) / 4.80
    if x <= 12.20:
        return float(RD.sample(CODE, "side", x, "hi", smooth_k=3))
    return float(RD.monotone_aft(x, 12.20, 15.05, 2.05, 1.90, 1.2))


def z_lo_fus(x):
    """腹部下缘：全段直接用侧视实测（12.3 之后是尾锥上收段），末段外插到喷口站位"""
    if x <= 14.81:
        return max(float(RD.sample(CODE, "side", x, "lo", smooth_k=3)), 0.0)
    return float(RD.monotone_aft(x, 14.81, 15.05, 1.07, 1.18, 1.0))


def measured_hi(x):
    return float(RD.sample(CODE, "side", x, "hi", smooth_k=1))


# ---------------------------------------------------------------- 主构建
def build_f35a():
    k = VKit()
    S = RD.load(CODE)
    log("f35a ref", S["file"], "px_per_m", S["views"]["side"]["px_per_m"],
        "height", S["views"]["side"]["height_m"], "span", S["views"]["top"]["span_m_measured"])

    # ---------- 机身：侧视上下缘 + 俯视半宽 的截面放样
    xs = list(np.linspace(0.06, 15.05, 34))
    secs = []
    for x in xs:
        hw = max(hw_fus(x), 0.05)
        zl, zt = z_lo_fus(x), z_top_fus(x)
        if zt - zl < 0.06:
            zt = zl + 0.06
        secs.append((x, ring(2 * hw, zt - zl, e=2.9, n=30, z0=(zl + zt) / 2.0)))
    fus = loft_x("fuselage", secs, mat="skin", bevel=0.006, smooth=42)

    # ---------- 座舱盖：顶缘取侧视实测（气泡轮廓），底缘压进脊线
    csec = []
    for x in np.linspace(2.15, 6.35, 14):
        ztop = measured_hi(min(x, 6.30))
        zbase = z_top_fus(x) - 0.04
        if ztop - zbase < 0.05:
            ztop = zbase + 0.05
        hwc = 0.60 * min(1.0, (1.0 - ((x - 4.15) / 2.20) ** 2) * 1.6 + 0.35)
        hwc = max(hwc, 0.16)
        csec.append((x, ring(2 * hwc, ztop - zbase, e=2.0, n=22, z0=(ztop + zbase) / 2.0)))
    canopy = loft_x("canopy", csec, mat="glass", bevel=0.004, smooth=44)

    # ---------- 主翼：俯视轮廓实测（LE 点列 / 翼尖弦 / TE 点列）
    Xt, hlo, hhi = RD.prof(CODE, "top")
    half = 0.5 * (hlo + hhi)
    le_idx = [i for i, x in enumerate(Xt) if 7.25 <= x <= 10.08]
    te_idx = [i for i, x in enumerate(Xt) if 11.66 <= x <= 12.60]
    le = [(float(Xt[i]), float(half[i])) for i in le_idx]
    te = [(float(Xt[i]), float(half[i])) for i in te_idx]
    le[0] = (7.25, 1.40)                       # 翼根压进机身
    te[-1] = (12.60, 1.40)
    tip_le, tip_te = 10.08, 11.50
    z_w, t_w = 0.62, 0.30

    def thick(x, y):
        u = min(abs(y) / 5.40, 1.0)
        return t_w * (1.0 - 0.62 * u)

    wpts = [(x, y) for (x, y) in le] + [(tip_te, 5.40)] + [(x, y) for (x, y) in reversed(te)]
    wpts_r = [(x, y) for (x, y) in wpts]
    wpts_l = [(x, -y) for (x, y) in reversed(wpts)]
    wing = var_slab("main_wing", [(x, y) for (x, y) in wpts_r] + [(x, y) for (x, y) in wpts_l],
                    lambda x, y: z_w + thick(x, y) / 2.0,
                    lambda x, y: z_w - thick(x, y) / 2.0,
                    mat="skin2", bevel=0.010, smooth=36)

    # ---------- 垂尾：侧视轮廓（LE 12.30->13.86 升至 3.67，顶弦至 14.85，TE 回落），外倾 25°
    cant = math.tan(math.radians(25.0))
    y_base = 0.44
    # 垂尾前缘/顶弦直接用侧视实测点（12.29->13.86 抬升，顶弦至 15.00，尾缘近垂直）
    fin_pts = [(12.29, 2.21), (12.60, 2.55), (12.92, 2.90), (13.23, 3.26),
               (13.55, 3.62), (13.86, 3.67), (15.00, 3.66), (15.10, 1.95)]

    def fin_poly(side):
        return [(x, side * (y_base + (z - 2.10) * cant), z) for (x, z) in fin_pts]

    def fin(side):
        """按翼面法向给厚度的垂尾板（法向由 25° 外倾角决定）"""
        p = fin_poly(side)
        if side < 0:
            p = list(reversed(p))
        nrm = Vector((0.0, -side * math.sin(math.radians(25.0)),
                      math.cos(math.radians(25.0)))) * 0.075
        bm = bmesh.new()
        o = nrm * -0.5                    # 对称给出厚度，避免顶缘多抬 0.075 m
        A = [bm.verts.new(Vector(q) + o) for q in p]
        B = [bm.verts.new(Vector(q) + o + nrm) for q in p]
        bm.faces.new(A)
        bm.faces.new(list(reversed(B)))
        n = len(p)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((A[i], B[i], B[j], A[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return _obj("vt_%d" % side, bm, "skin_d", 0.005, 2, 38, False)

    vtail = _finish(join([fin(1), fin(-1)], "vertical_tail"), 0.005, 2, 38)

    # ---------- 平尾：俯视轮廓（LE 12.90->14.49 展至 3.66，TE 15.05->15.55 收回），侧视 z=1.28
    def hstab(side):
        pts = [(12.90, side * 0.95), (14.49, side * 3.66),
               (15.12, side * 3.66), (15.72, side * 1.15)]
        if side < 0:
            pts = list(reversed(pts))
        zc = 1.26
        th = lambda x, y: 0.34 * (1.0 - 0.62 * min(abs(y) / 3.66, 1.0))
        return var_slab("hs_%d" % side, [(x, y) for (x, y) in pts],
                        lambda x, y: zc + th(x, y) / 2.0,
                        lambda x, y: zc - th(x, y) / 2.0,
                        mat="skin_d", bevel=0.006, smooth=38, finish=False)
    htail = _finish(join([hstab(1), hstab(-1)], "horizontal_tail"), 0.006, 2, 38)

    # ---------- 进气道：外缘半宽取俯视实测（4.4~7.25 段 1.55->1.85），DSI 鼓包 + 唇口
    def duct(side):
        secs2 = []
        for x in np.linspace(4.35, 7.25, 8):
            hw = float(RD.sample(CODE, "top", x, "hi")) - 0.03
            z0 = 0.60 + 0.10 * (x - 4.35) / 2.9
            h = 0.92 + 0.10 * (x - 4.35) / 2.9
            secs2.append((x, ring(0.80, h, e=3.6, n=20,
                                  y0=side * (hw - 0.40), z0=z0 + h / 2.0)))
        body = loft_x("dk_%d" % side, secs2, mat="skin2", bevel=0.006, smooth=38,
                      finish=False)
        hw0 = float(RD.sample(CODE, "top", 4.35, "hi")) - 0.03
        mouth = slab("mo_%d" % side,
                     [(4.33, side * 0.80, 0.62), (4.33, side * (hw0 - 0.02), 0.66),
                      (4.33, side * (hw0 - 0.02), 1.44), (4.33, side * 0.80, 1.52)],
                     (0.03, 0.0, 0.0), mat="darker", bevel=0.0, smooth=38, finish=False)
        return [body, mouth]
    intake = _finish(join(duct(1) + duct(-1), "intake"), 0.006, 2, 38)

    # ---------- F135 尾喷管（收敛-扩张 + 内锥），轴向 15.05->15.75
    noz = nozzle("noz_o", 14.58, 15.04, 0.42, 0.455, wall=0.020, mat="dark", n=22,
                 finish=False)
    noz.data.transform(Matrix.Translation(Vector((0.0, 0.0, 1.52))))   # nozzle() 以轴线为原点
    noz.data.update()
    inner = cyl("noz_i", "x", 14.62, 14.98, 0.30, 0.36, center=(0.0, 1.52),
                mat="copper", n=18, bevel=0.0, finish=False)
    f135 = _finish(join([noz, inner], "nozzle_f135"), 0.004, 2, 42)

    # ---------- 内置弹舱（腹部舱门 + 舱腔）
    zb = z_lo_fus(8.0) + 0.005          # 舱门与腹部齐平，舱腔向上（不破坏侧视轮廓）
    d1 = box("bay_l", 6.60, 10.40, -0.52, -0.02, zb, zb + 0.09, mat="darker",
             bevel=0.004, finish=False)
    d2 = box("bay_r", 6.60, 10.40, 0.02, 0.52, zb, zb + 0.09, mat="darker",
             bevel=0.004, finish=False)
    cav = box("bay_c", 6.70, 10.30, -0.50, 0.50, zb + 0.07, zb + 0.32, mat="rubber",
              bevel=0.004, finish=False)
    bay = _finish(join([d1, d2, cav], "weapon_bay"), 0.004, 2, 38)

    k.add("fuselage", "机身", "单块复合材料承力机身，内置油箱与任务设备舱", fus, "silver",
          off=(0.0, 0.0, 0.0))
    k.add("canopy", "座舱盖", "整体式无框座舱盖，镀膜降低雷达与红外特征", canopy, "glass",
          off=(1.2, 0.0, 3.4))
    k.add("main_wing", "主翼", "后掠梯形翼，翼身融合承担主要升力", wing, "silver2",
          off=(3.6, 0.0, -4.2))
    k.add("intake", "进气道", "两侧 DSI 无附面层隔道进气道，为 F135 供气", intake, "dark",
          off=(5.8, 0.0, 3.2))
    k.add("weapon_bay", "内置弹舱", "腹部双开内置弹舱，隐身构型下挂载空空/空地弹药", bay, "darker",
          off=(7.8, 0.0, -2.8))
    k.add("vertical_tail", "垂尾", "双垂尾外倾 25°，兼顾偏航稳定与侧向隐身", vtail, "accent",
          off=(9.8, 0.0, 3.6))
    k.add("horizontal_tail", "平尾", "全动平尾，提供俯仰操纵与配平", htail, "accent",
          off=(11.8, 0.0, -2.4))
    k.add("nozzle_f135", "F135 尾喷管", "F135-PW-100 涡扇发动机收敛-扩张喷管", f135, "copper",
          off=(13.4, 0.0, 0.0))

    return {
        "kit": k, "length": L, "span": 10.70, "width": 3.70, "height": 3.70,
        "axis": "+X",
        "aux_note": "主轴 +X 纵向分级位移；叠层部件（座舱盖 / 主翼 / 尾翼）另加 ±Z 法向抽离以便分离",
        "title": "F-35A · 闪电II 隐身多用途战斗机",
        "title_en": "F-35A LIGHTNING II STEALTH MULTIROLE FIGHTER",
        "category": "空中平台 / AIR",
        "spec": "8 PARTS · L=15.75 m · SPAN=10.70 m",
        "explode_ratio": 0.85,
        "cam_dir": (0.86, -1.00, 0.40),
        "fit_rect": (0.150, 0.850, 0.315, 0.712),
        "kv": [["机长", "15.75 m"], ["翼展", "10.70 m"], ["部件", "8 组"],
               ["爆炸比", "0.85 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿机体纵轴 +X 按装配站位逐级分离：机身保持基准，其余部件按站位",
            "依次向 +X 平移，叠层件（座舱盖、主翼、平垂尾）叠加 ±Z 法向抽离，",
            "使各部件互不遮挡。总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.85 × 机长 15.75 m",
    }