# -*- coding: utf-8 -*-
"""ref_ab.py — 阿利·伯克级 Flight III 重建（参考：FAS 转载的美国海军 DDG-51 侧视+平面二视图）

参考图：_ref/ab_flight3/burke.gif（船首朝右，侧视 + 平面图）
  px_per_m(side)=3.21，px_per_m(plan)=3.15，全长标定 154.9 m
限制：该图为 Flight I/II 形态。Flight III 的差异按公开资料在本文件中修正并标注：
  1) 取消后桅（原 Flight I/II 后部 SPQ-9/SPS-67 桅杆），只保留前部主桅；
  2) SPY-6(V)1 阵面 4.27 m 见方（原 SPY-1D 3.65 m），阵面位置前移到甲板室上缘；
  3) 机库/飞行甲板加长，舰艉封闭式。
"""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector
from math import radians, cos, sin, pi

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, loft_y, ring, rrect,
                        cyl, hull_ring, panel, VKit, log, _obj, join)
from missilelib import _finish, mat_of
import refdata as RD

CODE = "ab_flight3"
L = 154.9
BEAM = 20.1


_PL = RD.load("ab_flight3")["views"]["plan"]["sections"]
_PX = np.array([q["x"] for q in _PL])
_PH = np.array([min(q["half_y"], 10.4) for q in _PL])     # 平面图含横桁/索具，钳位到型宽
_PH = np.convolve(np.r_[np.repeat(_PH[0], 2), _PH, np.repeat(_PH[-1], 2)],
                  np.ones(5) / 5.0, mode="valid")


def half_beam(x):
    """平面图实测半宽（含舷侧外飘），首尾收窄"""
    return float(np.interp(x, _PX, _PH))


def z_kee(x):
    return max(float(RD.sample(CODE, "side", x, "lo", smooth_k=3)), 0.0)


def z_top(x):
    return float(RD.sample(CODE, "side", x, "hi", smooth_k=1))


def roof(x, k=8):
    """甲板室顶（对 z_hi 做中值滤波，滤掉细桅杆）"""
    xs = np.linspace(max(x - k * 1.2, 0.0), min(x + k * 1.2, L), 9)
    v = np.sort([z_top(v_) for v_ in xs])
    return float(v[len(v) // 2])


def deck_line(x):
    """主甲板线：首部/尾部用侧视实测，中部（被上层建筑遮挡）单调插值"""
    if x <= 22.0:
        return z_top(x) if x > 2.0 else 10.6
    if x >= 128.0:
        return max(z_top(x), 4.6)
    t = (x - 22.0) / (128.0 - 22.0)
    return 9.6 + (5.6 - 9.6) * (t ** 0.85)


def build_ab_flight3():
    k = VKit()
    log("ab ref", "px_per_m", RD.load(CODE)["views"]["side"]["px_per_m"],
        "beam_plan", RD.load(CODE)["views"]["plan"]["beam_m_measured"])

    # ---------- 舰体：平面实测半宽 + 侧视龙骨线/甲板线 -> 船体横剖面放样
    st = []
    for x in np.linspace(1.5, L - 1.0, 30):
        bd = max(half_beam(x), 0.35)
        zk = z_kee(x)
        zd = max(deck_line(x), zk + 0.8)
        st.append((float(x), float(bd), zk, float(zd)))
    hull = loft_x("hull", [(x, hull_ring(bd, bd * 0.62, zk, zd, n=8, camber=0.10,
                                        flare=0.55, deck_pinch=0.86))
                           for (x, bd, zk, zd) in st],
                  mat="navy", bevel=0.010, smooth=40)

    # ---------- 上层建筑：分段甲板室（顶高取 roof() 中值轮廓）
    sup_x = (30.0, 128.0)
    houses = []
    for (x0, x1, shrink) in ((29.0, 48.5, 0.72), (47.5, 63.0, 0.62),
                             (61.0, 84.5, 0.68), (83.5, 108.5, 0.72),
                             (107.5, 129.0, 0.64)):
        zs = deck_line(x0) - 0.2
        zr = roof((x0 + x1) / 2.0)
        zr = max(zr, zs + 1.2)
        hb = max(half_beam((x0 + x1) / 2.0) - 0.6, 2.0) * shrink
        houses.append(loft_z("h_%.0f" % x0, [
            (zs, rrect((x1 - x0) * 0.98, hb * 2.0, cx=(x0 + x1) / 2.0, cy=0.0, e=7.0, n=22)),
            (zr, rrect((x1 - x0) * 0.90, hb * 1.86, cx=(x0 + x1) / 2.0, cy=0.0, e=7.0, n=22)),
        ], mat="navy2", bevel=0.012, smooth=34, finish=False))
    # 舰桥窗带
    houses.append(box("win", 47.6, 48.4, -3.6, 3.6, deck_line(48) + 4.0,
                      deck_line(48) + 5.1, mat="glass", bevel=0.004, finish=False))
    # 主桅（位置取侧视 z_hi 最高处）
    xs = np.linspace(20.0, 130.0, 221)
    mx = float(xs[int(np.argmax([z_top(v) for v in xs]))])
    hmax = float(RD.load(CODE)["views"]["side"].get("z_hi_max", 38.0))
    mast = cyl("mast", "z", roof(mx) - 0.4, hmax, 0.42, 0.13,
               center=(mx, 0.0), mat="navy_d", n=10, bevel=0.0, finish=False)
    houses.append(mast)
    houses.append(box("yard", mx - 3.4, mx + 3.4, -3.0, 3.0, hmax - 8.0,
                      hmax - 7.4, mat="navy_d", bevel=0.006, finish=False))
    sup = _finish(join(houses, "superstructure"), 0.010, 2, 34)

    # ---------- SPY-6 四面阵（Flight III：4.27 m 阵面，前甲板室四角）
    pn = []
    for (xc, xdir) in ((46.5, 1.0), (63.5, -1.0)):
        zc = roof(xc) - 2.4
        for sy in (1.0, -1.0):
            c = (xc, 3.0 * sy, zc)
            nf = (xdir, 0.55 * sy, 0.05)
            pn.append(panel("f_%d_%d" % (int(xc), int(sy)), c, nf, (0, 0, 1),
                            4.27, 4.27, 0.16, mat="navy2", finish=False))
            pn.append(panel("p_%d_%d" % (int(xc), int(sy)),
                            (xc + 0.20 * xdir, 2.95 * sy, zc), nf, (0, 0, 1),
                            3.70, 3.70, 0.26, mat="navy_d", finish=False))
    spy = _finish(join(pn, "spy6_array"), 0.006, 2, 36)

    # ---------- MK-41（前 32 + 后 64）：舱段位置按 Flight I/II 布置，前后各一块
    cells = []

    def vls_block(x0, y0, nx, ny, name, zd):
        cells.append(box(name + "_b", x0 - 0.6, x0 + nx * 0.66 + 0.6, y0 - 0.6,
                         y0 + ny * 0.66 + 0.6, zd - 0.35, zd + 0.15,
                         mat="navy_d", bevel=0.008, finish=False))
        for i in range(nx):
            for j in range(ny):
                xx = x0 + i * 0.66
                yy = y0 + j * 0.66
                cells.append(box("%s_%d_%d" % (name, i, j), xx, xx + 0.56, yy, yy + 0.56,
                                 zd + 0.15, zd + 0.28, mat="navy2", bevel=0.004,
                                 finish=False))
    vls_block(26.0, -2.0, 8, 4, "v1", deck_line(30.0))
    vls_block(112.0, -3.0, 8, 8, "v2", deck_line(116.0))
    vls = _finish(join(cells, "mk41_vls"), 0.004, 2, 36)

    # ---------- 127 mm 舰炮（Mk 45 Mod 4）：首部甲板，位置取侧视首部甲板室前缘
    gx, gz = 18.0, deck_line(18.0)
    gs = [(gz - 0.30, rrect(9.0, 6.0, cx=gx, cy=0.0, e=6.0, n=18)),
          (gz + 2.1, rrect(7.6, 5.0, cx=gx + 0.2, cy=0.0, e=6.0, n=18)),
          (gz + 4.4, rrect(5.6, 3.4, cx=gx + 0.5, cy=0.0, e=6.0, n=18))]
    gbase = loft_z("gb", gs, mat="navy2", bevel=0.010, smooth=30, finish=False)
    barrel = cyl("gbl", "x", gx + 3.2, gx + 9.4, 0.14, 0.115, center=(0.0, gz + 3.9),
                 mat="navy_d", n=18, bevel=0.0, finish=False)
    muzzle = cyl("gm", "x", gx + 9.0, gx + 9.8, 0.165, 0.16, center=(0.0, gz + 3.9),
                 mat="darker", n=18, bevel=0.0, finish=False)
    gun = _finish(join([gbase, barrel, muzzle], "main_gun"), 0.006, 2, 38)

    # ---------- 烟囱（两个，位置由 roof 轮廓的两个局部高点给出）
    fns = []
    for (x0, x1) in ((74.0, 80.5), (92.0, 98.5)):
        h = max(roof(x0) - deck_line(x0), 3.0) + 1.2
        fns.append(loft_z("fn", [
            (deck_line(x0) - 0.2, rrect(x1 - x0, 5.2, cx=(x0 + x1) / 2.0, cy=0.0, e=9.0, n=16)),
            (deck_line(x0) + h, rrect((x1 - x0) * 0.74, 3.4, cx=(x0 + x1) / 2.0, cy=0.0,
                                      e=9.0, n=16)),
        ], mat="navy2", bevel=0.010, smooth=28, finish=False))
        fns.append(box("fc", x0 + 1.0, x1 - 1.0, -1.5, 1.5,
                       deck_line(x0) + h - 0.3, deck_line(x0) + h,
                       mat="darker", bevel=0.004, finish=False))
    funnel = _finish(join(fns, "funnel"), 0.006, 2, 36)

    # ---------- 机库 + 直升机甲板（Flight III 加长，封闭式舰艉）
    hd = slab("hd", [(132.0, -8.6, deck_line(132) + 0.05),
                     (L - 1.0, -7.4, deck_line(L - 2) + 0.05),
                     (L - 1.0, 7.4, deck_line(L - 2) + 0.05),
                     (132.0, 8.6, deck_line(132) + 0.05)],
              (0.0, 0.0, -0.30), mat="deck", bevel=0.010, finish=False)
    hgr = loft_z("hg", [(deck_line(112) - 0.2, rrect(19.0, 13.0, cx=122.0, cy=0.0, e=6.0, n=20)),
                        (deck_line(112) + 6.4, rrect(18.0, 12.2, cx=122.0, cy=0.0, e=6.0, n=20))],
                 mat="navy2", bevel=0.008, smooth=36, finish=False)
    hdoor = box("hdr", 131.2, 131.9, -5.8, 5.8, deck_line(131) + 0.2,
                deck_line(131) + 6.0, mat="darker", bevel=0.004, finish=False)
    helo = _finish(join([hd, hgr, hdoor], "helo_deck"), 0.006, 2, 36)

    k.add("hull", "舰体", "钢质舰体，舷弧与方尾，满载排水量 9,700 t 级", hull, "navy",
          off=(0.0, 0.0, 0.0))
    k.add("superstructure", "上层建筑", "封闭式上层建筑与主桅，集成指挥与电子设备", sup, "navy2",
          off=(12.0, 0.0, 10.0))
    k.add("spy6_array", "SPY-6 四面阵", "SPY-6(V)1 四面有源相控阵，每面 37 个 RMA", spy, "navy_d",
          off=(26.0, 0.0, 15.0))
    k.add("mk41_vls", "MK-41 垂直发射系统", "96 单元 MK-41 垂发（前 32 + 后 64），热发射", vls,
          "navy2", off=(38.0, 0.0, 6.5))
    k.add("main_gun", "127 mm 舰炮", "Mk 45 Mod 4 127 mm 舰炮，兼顾对海/对陆火力", gun, "navy_d",
          off=(50.0, 0.0, 8.0))
    k.add("funnel", "烟囱", "双烟囱排气舱，燃气轮机排气与红外抑制", funnel, "navy2",
          off=(62.0, 0.0, 14.0))
    k.add("helo_deck", "直升机甲板", "双机库与直升机甲板，可搭载 2 架 MH-60R", helo, "deck",
          off=(74.0, 0.0, 4.0))

    return {
        "kit": k, "length": L, "width": BEAM, "height": 38.0, "span": BEAM,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 前后分级位移；上层建筑与甲板以上构件另加 +Z 抬升以脱离舰体轮廓",
        "title": "阿利·伯克级 Flight III · 导弹驱逐舰",
        "title_en": "ARLEIGH BURKE CLASS FLIGHT III GUIDED MISSILE DESTROYER",
        "category": "水面平台 / SURFACE",
        "spec": "7 PARTS · L=154.9 m · B=20.1 m",
        "explode_ratio": 0.48,
        "cam_dir": (0.62, -1.00, 0.34),
        "fit_rect": (0.145, 0.855, 0.315, 0.700),
        "kv": [["舰长", "154.9 m"], ["舰宽", "20.1 m"], ["部件", "7 组"],
               ["爆炸比", "0.48 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿舰体纵轴 +X 按总段自艏向艉分级分离：舰体为基准，上层建筑、四面阵、",
            "垂发、舰炮、烟囱与机库依次向 +X 平移并叠加 +Z 抬升，脱离舰体轮廓。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.48 × 舰长 154.9 m",
    }