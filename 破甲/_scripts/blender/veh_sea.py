# -*- coding: utf-8 -*-
"""veh_sea.py — 水面平台：ab_flight3（阿利·伯克级 Flight III 驱逐舰）、ford_cvn（福特级航母）
纯程序化几何：舰体横剖面放样、上层建筑分层放样、四面阵天线板、垂发单元阵列、飞行甲板多边形。
"""
import bpy, bmesh, math
from mathutils import Vector
from math import radians, cos, sin, pi

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, loft_y, ring, rrect,
                        cyl, hull_ring, panel, VKit, log, _obj, join)
from missilelib import _finish, mat_of


def deck_plan(x0, x1, y0, y1, e=8.0, n=28):
    return rrect(x1 - x0, y1 - y0, cx=(x0 + x1) / 2.0, cy=(y0 + y1) / 2.0, e=e, n=n)


# ================================================================ 阿利·伯克 Flight III
def build_ab_flight3():
    k = VKit()
    L, B, D = 155.0, 20.0, 9.4

    # ---------- 舰体（艏柱外飘、方尾、舷弧）
    st = [
        (0.0, 0.30, 0.24, 3.20, 7.60),
        (7.0, 3.20, 2.40, 1.40, 7.40),
        (16.0, 5.80, 4.60, -1.60, 7.00),
        (28.0, 7.80, 6.40, -4.80, 6.40),
        (46.0, 9.00, 7.40, -6.80, 6.00),
        (78.0, 9.80, 8.00, -7.00, 5.80),
        (112.0, 10.00, 8.20, -6.90, 5.80),
        (140.0, 9.60, 7.80, -6.40, 5.70),
        (155.0, 9.00, 7.00, -5.80, 5.60),
    ]
    hull = loft_x("hull", [(x, hull_ring(bd, bk, zk, zd, n=7, camber=0.12))
                           for (x, bd, bk, zk, zd) in st],
                  mat="navy", bevel=0.010, smooth=40)
    # ---------- 上层建筑（三级盒式 + 舰桥 + 主桅）
    t1 = box("d1", 36.0, 88.0, -7.0, 7.0, 5.60, 8.90, mat="navy2", bevel=0.030, finish=False)
    t2 = box("d2", 40.0, 84.0, -6.1, 6.1, 8.90, 11.30, mat="navy2", bevel=0.028, finish=False)
    t3 = box("d3", 43.0, 71.0, -4.6, 4.6, 11.30, 13.30, mat="navy2", bevel=0.026, finish=False)
    win = box("win", 42.7, 43.3, -4.2, 4.2, 12.10, 12.95, mat="glass",
              bevel=0.004, finish=False)
    mast = cyl("mast", "z", 13.30, 22.60, 0.42, 0.14, center=(56.0, 0.0),
               mat="navy_d", n=10, bevel=0.0, finish=False)
    yard = box("yard", 52.4, 59.6, -3.4, 3.4, 19.40, 19.90, mat="navy_d",
               bevel=0.008, finish=False)
    sup = _finish(join([t1, t2, t3, win, mast, yard], "superstructure"), 0.010, 2, 34)

    # ---------- SPY-6 四面阵（4.27 m 见方，前后各两块）
    pn = []
    for (xc, ny) in ((35.5, -1.0), (88.5, 1.0)):
        for sy in (1.0, -1.0):
            c = (xc, 3.30 * sy, 9.90)
            nf = (ny, 0.42 * sy, 0.06)
            pn.append(panel("f_%d_%d" % (int(xc), int(sy)), c, nf, (0, 0, 1),
                            4.90, 4.90, 0.14, mat="navy2", finish=False))
            pn.append(panel("p_%d_%d" % (int(xc), int(sy)),
                            (xc + 0.18 * ny, 3.22 * sy, 9.90), nf, (0, 0, 1),
                            4.27, 4.27, 0.26, mat="navy_d", finish=False))
    spy = _finish(join(pn, "spy6_array"), 0.006, 2, 36)

    # ---------- MK-41 垂直发射系统（前 32 + 后 64 = 96 单元）
    cells = []
    def vls_block(x0, y0, nx, ny, name):
        base = box(name + "_b", x0 - 0.5, x0 + nx * 0.75 + 0.5, y0 - 0.5,
                   y0 + ny * 0.75 + 0.5, 5.60, 6.15, mat="navy_d", bevel=0.008,
                   finish=False)
        cells.append(base)
        for i in range(nx):
            for j in range(ny):
                x = x0 + i * 0.75
                y = y0 + j * 0.75
                cells.append(box("%s_%d_%d" % (name, i, j), x, x + 0.63, y, y + 0.63,
                                 6.15, 6.30, mat="navy2", bevel=0.004, finish=False))
    vls_block(25.0, -1.5, 8, 4, "v1")          # 前 32 单元
    vls_block(97.0, -3.0, 8, 8, "v2")          # 后 64 单元
    vls = _finish(join(cells, "mk41_vls"), 0.004, 2, 36)

    # ---------- 127 mm 舰炮（Mk 45 Mod 4）
    gs = [(5.62, deck_plan(12.0, 21.0, -3.0, 3.0, e=6.0, n=18)),
          (8.10, deck_plan(12.6, 20.4, -2.7, 2.7, e=6.0, n=18)),
          (10.60, deck_plan(13.6, 18.8, -1.9, 1.9, e=6.0, n=18))]
    gbase = loft_z("gb", gs, mat="navy2", bevel=0.010, smooth=30, finish=False)
    barrel = cyl("gb", "x", 18.6, 29.8, 0.135, 0.110, center=(0.0, 9.30),
                 mat="navy_d", n=18, bevel=0.0, finish=False)
    muzzle = cyl("gm", "x", 29.4, 30.2, 0.160, 0.155, center=(0.0, 9.30),
                 mat="darker", n=18, bevel=0.0, finish=False)
    gun = _finish(join([gbase, barrel, muzzle], "main_gun"), 0.006, 2, 38)

    # ---------- 烟囱（双桅杆排气舱）
    fns = []
    for (x0, x1, h) in ((73.0, 79.6, 15.4), (84.6, 91.2, 15.0)):
        fns.append(loft_z("fn", [
            (5.60, deck_plan(x0, x1, -3.6, 3.6, e=9.0, n=16)),
            (10.60, deck_plan(x0 + 0.4, x1 - 0.4, -3.0, 3.0, e=9.0, n=16)),
            (h, deck_plan(x0 + 0.9, x1 - 0.9, -2.1, 2.1, e=9.0, n=16)),
        ], mat="navy2", bevel=0.010, smooth=28, finish=False))
        fns.append(box("fc", x0 + 0.8, x1 - 0.8, -1.9, 1.9, h - 0.35, h,
                       mat="darker", bevel=0.004, finish=False))
    funnel = _finish(join(fns, "funnel"), 0.006, 2, 36)

    # ---------- 舷侧细节（舷墙折角与舷侧排气口）
    det = []
    for x in (30.0, 46.0, 62.0, 78.0, 94.0, 110.0, 126.0):
        det.append(box("rl_%d" % int(x), x, x + 1.6, -10.05, 10.05, 3.9, 4.35,
                       mat="navy_d", bevel=0.006, finish=False))
    rail = _finish(join(det, "deck_rail"), 0.004, 2, 30)

    # ---------- 直升机甲板 + 双机库
    hd = slab("hd", [(130.0, -8.4, 5.62), (154.6, -8.0, 5.62),
                     (154.6, 8.0, 5.62), (130.0, 8.4, 5.62)],
              (0.0, 0.0, -0.22), mat="deck", bevel=0.010, finish=False)
    hgr = loft_z("hg", [(5.60, deck_plan(112.0, 130.0, -7.4, 7.4, e=6.0, n=20)),
                        (10.20, deck_plan(112.6, 129.4, -7.0, 7.0, e=6.0, n=20))],
                 mat="navy2", bevel=0.008, smooth=36, finish=False)
    hdoor = box("hdr", 129.4, 130.1, -6.0, 6.0, 5.8, 9.6, mat="darker",
                bevel=0.004, finish=False)
    helo = _finish(join([hd, hgr, hdoor], "helo_deck"), 0.006, 2, 36)

    hull = _finish(join([hull, rail], "hull"), 0.008, 2, 36)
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
        "kit": k, "length": L, "width": B, "height": 22.0, "span": B,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 前后分级位移；上层建筑与甲板以上构件另加 +Z 抬升以脱离舰体轮廓",
        "title": "阿利·伯克级 Flight III · 导弹驱逐舰",
        "title_en": "ARLEIGH BURKE CLASS FLIGHT III GUIDED MISSILE DESTROYER",
        "category": "水面平台 / SURFACE",
        "spec": "7 PARTS · L=155.0 m · B=20.0 m",
        "cam_dir": (0.62, -1.00, 0.34),
        "fit_rect": (0.145, 0.855, 0.315, 0.700),
        "kv": [["舰长", "155.0 m"], ["舰宽", "20.0 m"], ["部件", "7 组"],
               ["爆炸比", "0.48 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿舰体纵轴 +X 按总段自艏向艉分级分离：舰体为基准，上层建筑、四面阵、",
            "垂发、舰炮、烟囱与机库依次向 +X 平移并叠加 +Z 抬升，脱离舰体轮廓。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.48 × 舰长 155.0 m",
    }


# ================================================================ 福特级 CVN
def build_ford_cvn():
    k = VKit()
    L, B, D = 337.0, 78.0, 12.0

    st = [
        (0.0, 0.6, 0.5, -5.5, 15.0),
        (9.0, 6.2, 5.2, -11.2, 17.0),
        (24.0, 12.5, 10.5, -12.0, 18.4),
        (55.0, 18.5, 16.5, -12.0, 19.0),
        (110.0, 20.5, 18.5, -12.0, 19.0),
        (200.0, 20.5, 18.5, -12.0, 19.0),
        (280.0, 20.0, 17.0, -11.8, 19.0),
        (320.0, 19.0, 15.0, -11.0, 18.8),
        (337.0, 18.0, 13.0, -10.4, 18.6),
    ]
    hull = loft_x("hull", [(x, hull_ring(bd, bk, zk, zd, n=6, camber=0.0))
                           for (x, bd, bk, zk, zd) in st],
                  mat="navy", bevel=0.012, smooth=40)

    # ---------- 球鼻艏声呐导流罩
    bs = []
    for (x, w, h, zc) in ((3.0, 0.8, 0.8, -6.4), (7.0, 3.4, 3.0, -6.6),
                          (13.0, 5.6, 4.6, -6.4), (20.0, 6.2, 4.8, -6.0),
                          (27.0, 4.6, 3.4, -5.6), (32.0, 2.4, 1.8, -5.4)):
        bs.append((x, ring(w, h, e=2.4, n=18, z0=zc)))
    bulb = loft_x("bulb", bs, mat="navy2", bevel=0.010, smooth=42)

    # ---------- 飞行甲板（含斜角甲板外飘）
    deck_pl = [(1.0, 0.0), (22.0, -8.0), (48.0, -20.0), (86.0, -33.0),
               (150.0, -37.0), (232.0, -37.0), (300.0, -31.0), (330.0, -21.0),
               (337.0, -13.0), (337.0, 13.0), (330.0, 21.0), (300.0, 31.0),
               (208.0, 37.0), (118.0, 37.0), (54.0, 30.0), (16.0, 15.0)]
    fdeck = slab("fdeck", [(x, y, 19.0) for (x, y) in deck_pl], (0.0, 0.0, -2.5),
                 mat="deck2", bevel=0.012, smooth=36)

    # ---------- 舰岛（右舷，分层）
    isl = []
    for (z0, z1, x0, x1, y0, y1) in ((19.0, 30.0, 206.0, 264.0, 14.0, 28.0),
                                     (30.0, 34.0, 208.0, 258.0, 15.0, 26.5),
                                     (34.0, 38.5, 212.0, 250.0, 16.0, 25.0)):
        isl.append(loft_z("is", [(z0, deck_plan(x0, x1, y0, y1, e=7.0, n=22)),
                                 (z1, deck_plan(x0 + 1.0, x1 - 1.0, y0 + 0.6, y1 - 0.6,
                                                e=7.0, n=22))],
                          mat="navy2", bevel=0.008, smooth=36, finish=False))
    isl.append(cyl("imast", "z", 38.0, 47.5, 0.9, 0.35, center=(232.0, 21.0),
                   mat="navy_d", n=12, bevel=0.0, finish=False))
    isl.append(box("ibr", 222.0, 244.0, 26.2, 27.6, 30.5, 36.0, mat="navy_d",
                   bevel=0.006, finish=False))
    island = _finish(join(isl, "island"), 0.008, 2, 36)

    # ---------- 电磁弹射器 EMALS（4 条：艏部 2 条 + 斜角甲板 2 条）
    cats = []
    for (x0, x1, y) in ((26.0, 108.0, 7.0), (26.0, 108.0, -7.0)):
        cats.append(box("c", x0, x1, y - 0.6, y + 0.6, 19.0, 19.5,
                        mat="navy_d", bevel=0.004, finish=False))
    for (dx, y0, y1) in ((0.0, -12.0, -26.0), (-6.0, -16.0, -29.0)):
        cats.append(box("c", 110.0 + dx, 208.0 + dx, y0, y1, 19.0, 19.5,
                        mat="navy_d", bevel=0.004, finish=False))
    emals = _finish(join(cats, "catapult_emals"), 0.004, 2, 34)

    # ---------- 舷侧升降机（2 右舷 + 1 左舷）
    els = []
    for (x0, x1, y0, y1) in ((150.0, 172.0, 33.0, 40.0), (236.0, 258.0, 33.0, 40.0),
                             (72.0, 94.0, -40.0, -33.0)):
        els.append(box("e", x0, x1, y0, y1, 18.6, 19.6, mat="deck2",
                       bevel=0.006, finish=False))
    elev = _finish(join(els, "deck_elevator"), 0.006, 2, 34)

    k.add("bulbous_bow", "球鼻艏", "球鼻艏声呐导流罩，改善阻力并容纳舰壳声呐", bulb, "navy2",
          off=(0.0, 0.0, -24.0))
    k.add("hull", "舰体", "钢质舰体，满载排水量 10 万吨级，双层船壳", hull, "navy",
          off=(0.0, 0.0, 0.0))
    k.add("flight_deck", "飞行甲板", "78 m 宽飞行甲板，含斜角甲板与 4 道阻拦索", fdeck, "deck2",
          off=(0.0, 0.0, 30.0))
    k.add("deck_elevator", "舰载机升降机", "3 部舷侧升降机（右舷 2 + 左舷 1）", elev, "deck2",
          off=(0.0, 0.0, 46.0))
    k.add("catapult_emals", "电磁弹射器", "EMALS 电磁弹射器 4 条（艏部 2 + 斜角甲板 2）", emals,
          "navy_d", off=(0.0, 0.0, 58.0))
    k.add("island", "舰岛", "右舷舰岛，集成双波段雷达与航行舰桥", island, "navy2",
          off=(0.0, 0.0, 74.0))

    return {
        "kit": k, "length": L, "width": B, "height": 40.0, "span": B,
        "axis": "+Z", "up": "+Z",
        "aux_note": "航母按水平分层沿 +Z 垂直爆炸：球鼻艏下移，甲板以上各层依次抬升",
        "title": "福特级 · 核动力航空母舰",
        "title_en": "GERALD R. FORD CLASS NUCLEAR-POWERED AIRCRAFT CARRIER",
        "category": "水面平台 / SURFACE",
        "spec": "6 PARTS · L=337.0 m · B=78.0 m",
        "cam_dir": (0.72, -1.00, 0.40),
        "fit_rect": (0.150, 0.850, 0.300, 0.715),
        "kv": [["舰长", "337.0 m"], ["甲板宽", "78.0 m"], ["部件", "6 组"],
               ["分层", "6 层 / +Z"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "航母体量大、构件沿垂直方向叠置，故采用 +Z 垂直分层爆炸：球鼻艏向 -Z 抽离，",
            "舰体为基准层，飞行甲板、升降机、电磁弹射器、舰岛依次向上抬升。",
            "总爆炸位移 {explode_total} m，全展开高度 {span} m。",
        ],
        "dim_label": "垂直爆炸位移 {explode_total} m（沿 +Z 分层展开）",
    }


BUILDERS = {"ab_flight3": build_ab_flight3, "ford_cvn": build_ford_cvn}