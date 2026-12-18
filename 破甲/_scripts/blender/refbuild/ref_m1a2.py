# -*- coding: utf-8 -*-
"""ref_m1a2.py — M1A2 SEPv3 重建（参考：澳军演习侧视照 + 公开尺寸）

参考图限制：Commons 无 M1 侧视三视图，可用参考为
  File:Side view of Australian M1A1 Abrams turret during Exercise Hamel 2015.jpg
  —— 真侧视，但下缘被草丛遮挡、炮口出画、有轻微透视。
因此：**横向特征位置**（炮盾 / 炮塔前后缘 / 尾篮 / 车体前后缘）来自 refbuild/grid.py
逐格读数并锚定到公开全长；**竖向尺寸**取公开值（车体顶甲板、炮塔顶、炮轴高）。
"""
import bpy, bmesh, math
from mathutils import Vector
from math import radians, cos, sin, pi

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, ring, rrect, cyl,
                        VKit, log, _obj, join)
from missilelib import _finish, mat_of
import refdata as RD

M = RD.M1A2
L_GUN = M["L_total"]          # 9.83 炮口 -> 车体尾板
HULL_F = L_GUN - M["L_hull"]  # 车体前缘 x
HULL_R = L_GUN


def _scale_plan(pts, s, cx, cy):
    return [(cx + (x - cx) * s, cy + (y - cy) * s) for (x, y) in pts]


def track_outline(x0, x1, z0, z1, n=10):
    zc = (z0 + z1) / 2.0
    r = (z1 - z0) / 2.0
    pts = []
    for i in range(n + 1):
        a = pi / 2.0 - pi * i / n
        pts.append((x1 - r + r * cos(a), zc + r * sin(a)))
    for i in range(n + 1):
        a = -pi / 2.0 - pi * i / n
        pts.append((x0 + r + r * cos(a), zc + r * sin(a)))
    return pts


def track_band(name, x0, x1, z0, z1, y_c, width, mat="rubber", thick=0.07):
    """履带：外轮廓沿 Y 挤出的闭合环带（用 slab 保证侧立面封闭，负重轮藏在其后）"""
    outer = track_outline(x0, x1, z0, z1, 10)
    pts = [(x, y_c - width / 2.0, z) for (x, z) in outer]
    return slab(name, pts, (0.0, width, 0.0), mat=mat, bevel=0.006, smooth=26,
                finish=True, tri=True)


def build_m1a2():
    k = VKit()
    W, H = M["W"], M["H"]
    ZD, ZR, ZG = M["z_deck"], M["z_turret_roof"], M["z_gun"]
    xf, xr = HULL_F, HULL_R
    hw = W / 2.0

    # ---------- 车体：首上大倾角 + 平甲板 + 尾板（沿 X 放样，超椭圆接近矩形）
    hsec = [
        (xf + 0.00, W * 0.90, 0.42, 1.10, 4.0),   # 车首下缘 / 首上装甲起点
        (xf + 0.35, W * 0.98, 0.52, 1.34, 5.0),
        (xf + 0.85, W * 1.00, 0.58, 1.56, 7.0),
        (xf + 1.45, W * 1.00, 0.56, ZD, 8.0),
        (xf + 2.60, W * 1.00, 0.54, ZD, 8.0),
        (xf + 4.20, W * 1.00, 0.56, ZD, 8.0),
        (xf + 5.60, W * 1.00, 0.58, ZD - 0.02, 7.0),
        (xr - 0.55, W * 0.99, 0.52, ZD - 0.06, 4.6),
        (xr - 0.02, W * 0.94, 0.46, ZD - 0.16, 4.0),
    ]
    secs = []
    for (x, w, zb, zt, e) in hsec:
        h = zt - zb
        secs.append((x, ring(w, h, e=e, n=28, z0=zb + h / 2.0)))
    hull = loft_x("hull", secs, mat="olive", bevel=0.008, smooth=38)

    # ---------- 履带（左右两条）
    t1 = track_band("trk_r", xf + 0.10, xr - 0.06, 0.02, 1.06, hw - 0.34, M["track_w"])
    t2 = track_band("trk_l", xf + 0.10, xr - 0.06, 0.02, 1.06, -(hw - 0.34), M["track_w"])
    track = _finish(join([t1, t2], "track"), 0.004, 2, 34)

    # ---------- 负重轮（7 对 + 诱导/主动轮）
    ws = []
    for i in range(M["n_wheel"]):
        x = xf + M["wheel_x0"] + i * M["wheel_dx"]
        for sy in (1.0, -1.0):
            ws.append(cyl("rw_%d_%d" % (i, int(sy)), "y",
                          (hw - 0.62) * sy, (hw - 0.40) * sy, M["wheel_d"] / 2.0,
                          center=(x, 0.40), mat="olive_d", n=22, bevel=0.006, finish=False))
    for (x, r) in ((xf + 0.55, 0.34), (xr - 0.55, 0.34)):
        for sy in (1.0, -1.0):
            ws.append(cyl("sp_%d_%d" % (int(x * 10), int(sy)), "y",
                          (hw - 0.52) * sy, (hw - 0.10) * sy, r,
                          center=(x, 0.42), mat="olive_d", n=20, bevel=0.006, finish=False))
    wheels = _finish(join(ws, "road_wheel"), 0.005, 2, 38)

    # ---------- 炮塔：平面轮廓（前窄后宽 + 尾舱）分三层放样
    tf, tr = M["x_turret_face"], M["x_turret_rear"]
    tw = 1.28                                   # 炮塔半宽
    plan = [(tf + 0.00, 0.52), (tf + 0.28, 0.96), (tf + 0.95, tw),
            (tr - 1.15, tw), (tr - 0.25, 1.18), (tr, 1.10),
            (tr, -1.10), (tr - 0.25, -1.18), (tr - 1.15, -tw),
            (tf + 0.95, -tw), (tf + 0.28, -0.96), (tf + 0.00, -0.52)]
    cx = (tf + tr) / 2.0
    tsec = [(ZD - 0.02, 1.00), (ZD + 0.34, 0.98), (ZR - 0.10, 0.95), (ZR, 0.90)]
    tur = loft_z("turret", [(z, _scale_plan(plan, s, cx, 0.0)) for (z, s) in tsec],
                 mat="olive2", bevel=0.006, smooth=22)
    # 炮塔尾篮（栅栏框）+ 两侧储物箱
    cage = []
    for sy in (1.0, -1.0):
        cage.append(box("cg_%d" % int(sy), tr - 0.02, M["x_basket_rear"],
                        (1.10 - 0.05) * sy, (1.10 + 0.05) * sy, ZD + 0.18, ZD + 0.26,
                        mat="olive_d", bevel=0.004, finish=False))
    cage.append(box("cg_r", tr - 0.02, M["x_basket_rear"], -1.15, 1.15, ZD + 0.18,
                    ZD + 0.26, mat="olive_d", bevel=0.004, finish=False))
    cage.append(box("cg_b", tr + 0.02, M["x_basket_rear"], -1.10, 1.10, ZD - 0.02,
                    ZD + 0.04, mat="olive_d", bevel=0.004, finish=False))
    turret = _finish(join([tur] + cage, "turret"), 0.008, 2, 34)

    # ---------- 120 mm M256（炮盾 + 身管 + 抽气装置 + 炮口）
    mant = slab("mant", [(tf - 0.30, -0.56, ZG - 0.30), (tf + 0.06, -0.50, ZG - 0.30),
                         (tf + 0.06, 0.50, ZG - 0.30), (tf - 0.30, 0.56, ZG - 0.30)],
                (0.0, 0.0, 0.60), mat="olive2", bevel=0.010, finish=False)
    bar = cyl("bar", "x", 0.0, xf + 2.20, 0.086, 0.075, center=(0.0, ZG),
              mat="olive_d", n=22, bevel=0.0, finish=False)
    evac = cyl("evac", "x", 1.55, 2.05, 0.118, 0.118, center=(0.0, ZG),
               mat="olive_d", n=22, bevel=0.0, finish=False)
    muzzle = cyl("muz", "x", 0.00, 0.16, 0.094, 0.090, center=(0.0, ZG),
                 mat="darker", n=22, bevel=0.0, finish=False)
    gun = _finish(join([mant, bar, evac, muzzle], "gun_120"), 0.004, 2, 40)

    # ---------- 车长塔：CITV + 12.7 mm M2（炮塔左后）
    cxx = tr - 1.05
    cup = cyl("cup_b", "z", ZR - 0.02, ZR + 0.26, 0.44, 0.42, center=(cxx, -0.62),
              mat="olive2", n=22, bevel=0.0, finish=False)
    hatch = cyl("cup_h", "z", ZR + 0.26, ZR + 0.32, 0.42, 0.38, center=(cxx, -0.62),
                mat="olive_d", n=22, bevel=0.0, finish=False)
    citv = box("citv", cxx - 0.24, cxx + 0.20, -1.02, -0.72, ZR + 0.06, ZR + 0.44,
               mat="olive_d", bevel=0.006, finish=False)
    mg = cyl("m2", "x", cxx - 0.10, cxx + 1.00, 0.028, 0.024, center=(-0.86, ZR + 0.34),
             mat="dark", n=14, bevel=0.0, finish=False)
    cupola = _finish(join([cup, hatch, citv, mg], "cupola"), 0.004, 2, 38)

    # ---------- 反应装甲块（炮塔侧面瓦片 + 首上）
    tiles = []
    for sy in (1.0, -1.0):
        for i in range(4):
            x = tf + 1.15 + i * 0.62
            for (z0, z1) in ((ZD + 0.16, ZD + 0.46), (ZD + 0.50, ZD + 0.72)):
                tiles.append(box("t_%d_%d_%d" % (i, int(z0 * 100), int(sy)),
                                 x, x + 0.54, (tw + 0.01) * sy, (tw + 0.13) * sy,
                                 z0, z1, mat="olive_d", bevel=0.008, finish=False))
    for i in range(3):
        y = -1.10 + i * 1.10
        tiles.append(box("tf_%d" % i, xf + 0.30, xf + 1.05, y - 0.42, y + 0.42,
                         1.12, 1.50, mat="olive_d", bevel=0.008, finish=False))
    era = _finish(join(tiles, "era_blocks"), 0.006, 2, 34)

    k.add("hull", "车体", "贫铀复合装甲车体，首上装甲大倾角布置", hull, "olive",
          off=(0.0, 0.0, 0.0))
    k.add("road_wheel", "负重轮组", "7 对负重轮 + 前后诱导/主动轮，扭杆悬挂", wheels, "olive_d",
          off=(1.8, 0.0, -3.0))
    k.add("track", "履带", "双销挂胶履带，宽 0.63 m，附可拆卸橡胶垫", track, "rubber",
          off=(3.2, 0.0, -1.7))
    k.add("turret", "炮塔", "低矮炮塔 + 尾舱弹架，炮塔正面为复合装甲模块", turret, "olive2",
          off=(4.6, 0.0, 1.4))
    k.add("era_blocks", "反应装甲块", "炮塔侧与首上附加爆炸反应装甲瓦片（TUSK/ARAT）", era, "olive_d",
          off=(6.0, 0.0, 2.6))
    k.add("cupola", "车长塔", "车长独立热像仪 CITV 与 12.7 mm M2 高射机枪", cupola, "olive2",
          off=(7.2, 0.0, 2.2))
    k.add("gun_120", "120 mm 滑膛炮", "M256 120 mm 滑膛炮，配炮盾与抽气装置", gun, "olive_d",
          off=(8.6, 0.0, 1.4))

    return {
        "kit": k, "length": L_GUN, "width": W, "height": H, "span": W,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 前后分级位移；车体之外的底盘件另加 -Z、炮塔件另加 +Z 抽离",
        "title": "M1A2 SEPv3 · 艾布拉姆斯主战坦克",
        "title_en": "M1A2 SEPV3 ABRAMS MAIN BATTLE TANK",
        "category": "地面平台 / GROUND",
        "spec": "7 PARTS · L=%.2f m · W=%.2f m" % (L_GUN, W),
        "explode_ratio": 0.88,
        "cam_dir": (0.78, -1.00, 0.46),
        "fit_rect": (0.150, 0.850, 0.300, 0.715),
        "kv": [["全长", "%.2f m" % L_GUN], ["车宽", "%.2f m" % W], ["部件", "7 组"],
               ["爆炸比", "0.88 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿车体纵轴 +X 前后分级分离：车体为基准，底盘件（负重轮、履带）向 -Z 抽离，",
            "炮塔、反应装甲、车长塔、火炮依次向 +X 与 +Z 位移，形成上中下三层。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.88 × 全长 %.2f m" % L_GUN,
    }