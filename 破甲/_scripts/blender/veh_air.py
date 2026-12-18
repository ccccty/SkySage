# -*- coding: utf-8 -*-
"""veh_air.py — 空中平台：f35a（F-35A 闪电II）、b21（B-21 突袭者）
纯程序化几何：机身超椭圆放样、翼面变厚度板、垂尾外倾、DSI 进气道、喷管。
"""
import bpy, bmesh, math
from mathutils import Vector
from math import radians, cos, sin, tan

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, loft_y, ring, rrect,
                        cyl, airfoil, VKit, log, _obj, join)
from missilelib import _finish, nozzle, mat_of


# ================================================================ F-35A
def build_f35a():
    k = VKit()
    L, SPAN, H = 15.75, 10.7, 4.38

    # ---------- 机身（超椭圆截面放样，头锥 -> 尾段）
    sec = [
        (0.00, 0.30, 0.26, 0.02, 2.2),
        (0.45, 0.52, 0.46, 0.02, 2.4),
        (1.30, 0.86, 0.78, 0.05, 2.6),
        (2.60, 1.18, 1.06, 0.08, 2.8),
        (3.80, 1.62, 1.44, 0.10, 3.0),
        (4.90, 2.02, 1.66, 0.08, 3.2),
        (6.30, 2.26, 1.78, 0.04, 3.4),
        (7.80, 2.40, 1.80, 0.00, 3.4),
        (9.40, 2.34, 1.74, -0.04, 3.4),
        (10.90, 2.18, 1.62, -0.08, 3.4),
        (12.40, 1.90, 1.44, -0.12, 3.4),
        (13.90, 1.56, 1.22, -0.14, 3.2),
        (15.10, 1.26, 1.02, -0.14, 3.0),
        (15.75, 1.16, 0.94, -0.14, 3.0),
    ]
    fus = loft_x("fuselage", [(x, ring(w, h, e=e, n=26, z0=zc)) for (x, w, h, zc, e) in sec],
                 mat="skin", bevel=0.006, smooth=42)

    # ---------- 座舱盖（一整块气泡，前风挡与舱盖一体）
    csec = [
        (3.45, 0.26, 0.14, 0.84, 2.0),
        (3.95, 0.84, 0.50, 1.00, 2.1),
        (4.25, 1.02, 0.60, 1.02, 2.1),
        (5.10, 1.10, 0.64, 0.97, 2.1),
        (5.85, 0.98, 0.54, 0.91, 2.1),
        (6.30, 0.58, 0.28, 0.85, 2.0),
    ]
    canopy = loft_x("canopy", [(x, ring(w, h, e=e, n=20, z0=zc)) for (x, w, h, zc, e) in csec],
                    mat="glass", bevel=0.004, smooth=44)

    # ---------- 主翼（后掠 35°，根弦 5.6 m，半翼展 5.35 m）
    wing_pts = [
        (5.30, 1.05), (8.45, 5.35), (9.60, 5.35), (10.90, 1.05),
        (10.90, -1.05), (9.60, -5.35), (8.45, -5.35), (5.30, -1.05),
    ]
    wing = slab("main_wing", [(x, y, 0.02) for (x, y) in wing_pts],
                (0.0, 0.0, -0.24), mat="skin2", bevel=0.012, smooth=36)

    # ---------- 垂尾（双垂尾外倾 25°，单片用三维修剪的四边形板）
    def fin(side):
        y0 = 0.80 * side
        dy, dz = 0.78 * side, 1.68
        pts = [(11.00, y0, 0.60), (14.25, y0, 0.60),
               (13.60, y0 + dy, 0.60 + dz), (12.90, y0 + dy, 0.60 + dz)]
        if side < 0:
            pts = list(reversed(pts))
        return slab("vt_%d" % side, pts, (0.0, 0.10 * side, 0.03),
                    mat="skin_d", bevel=0.006, smooth=38, finish=False)
    vtail = _finish(join([fin(1), fin(-1)], "vertical_tail"), 0.006, 2, 38)

    # ---------- 平尾（全动，左右各一，合并为一件）
    def hstab(side):
        pts = [(12.65, 0.95 * side, -0.16), (15.20, 0.95 * side, -0.16),
               (15.42, 2.72 * side, -0.16), (14.02, 2.72 * side, -0.16)]
        if side < 0:
            pts = list(reversed(pts))
        return slab("hs_%d" % side, pts, (0.0, 0.0, -0.13),
                    mat="skin_d", bevel=0.006, smooth=38, finish=False)
    htail = _finish(join([hstab(1), hstab(-1)], "horizontal_tail"), 0.006, 2, 38)

    # ---------- 进气道（两侧 DSI 无隔道鼓包进气道）
    def duct(side):
        yc = 1.30 * side
        secs = [(3.55, 0.50, 0.80, -0.22), (4.05, 0.66, 1.00, -0.20),
                (5.00, 0.76, 1.12, -0.16), (6.40, 0.82, 1.18, -0.12)]
        body = loft_x("dk_%d" % side,
                      [(x, ring(w, h, e=3.6, n=20, y0=yc, z0=zc)) for (x, w, h, zc) in secs],
                      mat="dark", bevel=0.006, smooth=38, finish=False)
        mouth = slab("mo_%d" % side,
                     [(3.545, yc - 0.22, -0.56), (3.545, yc + 0.22, -0.56),
                      (3.545, yc + 0.30, 0.02), (3.545, yc - 0.30, 0.02)],
                     (0.02, 0.0, 0.0), mat="darker", bevel=0.0, smooth=38, finish=False)
        return [body, mouth]
    intake = _finish(join(duct(1) + duct(-1), "intake"), 0.006, 2, 38)

    # ---------- F135 尾喷管（收敛-扩张，含内锥）
    noz = nozzle("noz_o", 15.55, 16.55, 0.50, 0.565, wall=0.024, mat="dark", n=20,
                 finish=False)
    inner = cyl("noz_i", "x", 15.62, 16.34, 0.36, 0.42, center=(0.0, -0.14),
                mat="copper", n=18, bevel=0.0, finish=False)
    f135 = _finish(join([noz, inner], "nozzle_f135"), 0.004, 2, 42)

    # ---------- 内置弹舱（腹部舱门 + 舱内挂架）
    d1 = box("bay_l", 6.50, 10.50, -0.56, -0.03, -0.96, -0.86, mat="darker",
             bevel=0.004, finish=False)
    d2 = box("bay_r", 6.50, 10.50, 0.03, 0.56, -0.96, -0.86, mat="darker",
             bevel=0.004, finish=False)
    cav = box("bay_c", 6.60, 10.40, -0.52, 0.52, -1.14, -0.94, mat="rubber",
              bevel=0.004, finish=False)
    bay = _finish(join([d1, d2, cav], "weapon_bay"), 0.004, 2, 38)

    k.add("fuselage", "机身", "单块复合材料承力机身，内置油箱与任务设备舱", fus, "silver",
          off=(0.0, 0.0, 0.0))
    k.add("canopy", "座舱盖", "整体式无框座舱盖，镀膜降低雷达与红外特征", canopy, "glass",
          off=(1.2, 0.0, 3.4))
    k.add("main_wing", "主翼", "后掠 35° 梯形翼，翼身融合承担主要升力", wing, "silver2",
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
        "kit": k, "length": L, "span": SPAN, "width": 3.6, "height": H,
        "axis": "+X",
        "aux_note": "主轴 +X 纵向分级位移；叠层部件（座舱盖 / 主翼 / 尾翼）另加 ±Z 法向抽离以便分离",
        "title": "F-35A · 闪电II 隐身多用途战斗机",
        "title_en": "F-35A LIGHTNING II STEALTH MULTIROLE FIGHTER",
        "category": "空中平台 / AIR",
        "spec": "8 PARTS · L=15.75 m · SPAN=10.70 m",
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




# ================================================================ B-21 突袭者
def build_b21():
    k = VKit()
    SPAN, L, H = 40.0, 17.5, 4.2
    HALF = SPAN / 2.0

    def le(u):        # 前缘 x 随展向
        return 16.0 * (u ** 0.85)

    def te(u):        # 后缘 x 随展向（带内折角）
        return 11.6 + 5.9 * (u ** 1.25)

    # ---------- 飞翼机体（展向翼型放样：厚度中心最厚，翼尖收薄）
    secs = []
    n_st = 17
    for i in range(n_st + 1):
        y = -HALF + SPAN * i / n_st
        u = abs(y) / HALF
        ch = te(u) - le(u)
        th = 2.35 * (1.0 - u ** 1.6) + 0.28
        secs.append((y, airfoil(le(u), ch, 0.10 * (1 - u), th, n=9)))
    wing = loft_y("flying_wing", secs, mat="stealth", bevel=0.008, smooth=44)

    # ---------- 座舱（背部低矮隆起，与机体融合）
    csec = [(1.6, 0.70, 0.22, 0.32), (2.6, 1.55, 0.46, 0.44),
            (3.6, 1.90, 0.54, 0.46), (4.8, 1.80, 0.50, 0.42),
            (5.8, 1.30, 0.34, 0.34)]
    canopy = loft_x("cockpit", [(x, ring(w, h, e=2.6, n=18, z0=zc))
                                for (x, w, h, zc) in csec],
                    mat="glass", bevel=0.005, smooth=44)

    # ---------- 背部进气道（DSI 式埋入式进气口，两侧各一）
    ins = []
    for sy in (1.0, -1.0):
        secs2 = [(5.2, 0.90, 0.42, 0.0), (6.4, 1.15, 0.55, 0.02),
                 (8.2, 1.20, 0.60, 0.02), (9.6, 1.05, 0.50, 0.0)]
        ins.append(loft_x("i_%d" % int(sy),
                          [(x, ring(w, h, e=3.0, n=16, y0=2.55 * sy, z0=0.95 + zc))
                           for (x, w, h, zc) in secs2],
                          mat="stealth2", bevel=0.006, smooth=40, finish=False))
        ins.append(slab("im_%d" % int(sy),
                        [(5.18, 2.0 * sy, 0.80), (5.18, 3.05 * sy, 0.80),
                         (5.18, 3.05 * sy, 1.28), (5.18, 2.0 * sy, 1.28)],
                        (0.03, 0.0, 0.0), mat="darker", bevel=0.0, finish=False))
    intake = _finish(join(ins, "intake"), 0.005, 2, 40)

    # ---------- 内置弹舱（机腹旋转挂架舱）
    bay = box("bay", 6.0, 12.6, -1.45, 1.45, -1.30, -0.72, mat="darker",
              bevel=0.006, finish=False)
    bd = box("bay_d", 6.1, 12.5, -1.40, 1.40, -1.44, -1.28, mat="rubber",
             bevel=0.004, finish=False)
    weapon_bay = _finish(join([bay, bd], "weapon_bay"), 0.004, 2, 36)

    # ---------- 起落架舱（前起落架 + 两侧主起落架）
    gs = []
    for (x0, x1, y0, y1) in ((3.4, 5.4, -0.75, 0.75),
                             (8.6, 11.2, -4.0, -2.5), (8.6, 11.2, 2.5, 4.0)):
        gs.append(box("g", x0, x1, y0, y1, -1.24, -0.66, mat="darker",
                      bevel=0.004, finish=False))
        gs.append(box("gd", x0 + 0.1, x1 - 0.1, y0 + 0.1, y1 - 0.1, -1.34, -1.2,
                      mat="rubber", bevel=0.004, finish=False))
    gear = _finish(join(gs, "landing_gear"), 0.004, 2, 36)

    # ---------- 尾喷口（背部埋入式矩形喷口 ×2）
    nz = []
    for sy in (1.0, -1.0):
        nz.append(box("n_%d" % int(sy), 12.6, 14.3, 2.30 * sy, 3.45 * sy, 0.28, 0.92,
                      mat="darker", bevel=0.006, finish=False))
        nz.append(box("nc_%d" % int(sy), 12.6, 13.9, 2.42 * sy, 3.33 * sy, 0.40, 0.84,
                      mat="copper", bevel=0.004, finish=False))
    nozzle = _finish(join(nz, "nozzle"), 0.004, 2, 36)

    # ---------- 操纵面（翼尖升降副翼 + 内侧阻力方向舵）
    cs = []
    for sy in (1.0, -1.0):
        cs.append(slab("el_%d" % int(sy),
                       [(13.2, 6.6 * sy, 0.16), (14.9, 6.6 * sy, 0.16),
                        (17.2, 14.0 * sy, 0.10), (16.2, 14.0 * sy, 0.10)],
                       (0.0, 0.0, -0.10), mat="stealth2", bevel=0.004, finish=False))
        cs.append(slab("dr_%d" % int(sy),
                       [(13.6, 3.2 * sy, 0.20), (14.6, 3.2 * sy, 0.20),
                        (16.4, 5.8 * sy, 0.16), (15.6, 5.8 * sy, 0.16)],
                       (0.0, 0.0, -0.08), mat="stealth2", bevel=0.004, finish=False))
    ctrl = _finish(join(cs, "control_surface"), 0.004, 2, 38)

    k.add("flying_wing", "飞翼机体", "大展弦比飞翼布局，翼身融合、无垂尾，全向隐身外形", wing, "stealth",
          off=(0.0, 0.0, 0.0))
    k.add("cockpit", "座舱", "低矮纵列双座座舱，前风挡与机体共形", canopy, "glass",
          off=(1.0, 0.0, 3.0))
    k.add("intake", "背部进气道", "背负式埋入进气道，遮挡压气机叶片雷达回波", intake, "stealth2",
          off=(4.6, 0.0, 2.6))
    k.add("weapon_bay", "弹舱", "机腹主弹舱，可挂载常规/核打击弹药", weapon_bay, "darker",
          off=(6.2, 0.0, -2.6))
    k.add("landing_gear", "起落架舱", "前起落架 + 两侧主起落架舱门", gear, "darker",
          off=(9.8, 0.0, -4.4))
    k.add("nozzle", "尾喷口", "背部埋入式矩形喷口，抑制红外与雷达特征", nozzle, "copper",
          off=(12.6, 0.0, 1.8))
    k.add("control_surface", "操纵面", "翼尖升降副翼与内侧阻力方向舵（无垂尾偏航控制）", ctrl,
          "stealth2", off=(14.6, 0.0, -1.2))

    return {
        "kit": k, "length": L, "span": SPAN, "width": SPAN, "height": H,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 纵向分级位移；座舱/进气道/喷口向 +Z 抽离，弹舱/起落架舱向 -Z 抽离",
        "title": "B-21 · 突袭者隐身战略轰炸机",
        "title_en": "B-21 RAIDER STEALTH STRATEGIC BOMBER",
        "category": "空中平台 / AIR",
        "spec": "7 PARTS · SPAN=40.0 m · L=17.5 m",
        "cam_dir": (0.72, -1.00, 0.52),
        "fit_rect": (0.150, 0.850, 0.300, 0.715),
        "kv": [["翼展", "40.0 m"], ["机长", "17.5 m"], ["部件", "7 组"],
               ["爆炸比", "0.83 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "飞翼无垂尾，部件多为翼面埋入件，故沿翼展纵向 +X 分级位移，",
            "叠层件（座舱、进气道、喷口）向 +Z 抽离，弹舱与起落架舱向 -Z 抽离。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.83 × 机长 17.50 m",
    }


BUILDERS = {"f35a": build_f35a, "b21": build_b21}