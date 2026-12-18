# -*- coding: utf-8 -*-
"""veh_ground.py — 地面平台：m1a2（M1A2 SEPv3 艾布拉姆斯）、t90m（T-90M 突破）
纯程序化几何：车体放样、炮塔分层放样、履带环形带（圆弧多段）、负重轮阵列、反应装甲阵列。
"""
import bpy, bmesh, math
from mathutils import Vector
from math import radians, cos, sin, pi

from vehiclelib import (box, slab, var_slab, loft_x, loft_z, ring, rrect, cyl,
                        VKit, log, _obj, join)
from missilelib import _finish, mat_of


def _scale_plan(pts, s, cx, cy):
    return [(cx + (x - cx) * s, cy + (y - cy) * s) for (x, y) in pts]


def track_outline(x0, x1, z0, z1, n=9):
    """履带外轮廓（XZ 平面，前后半圆端）：返回 [(x,z), ...] 逆时针闭合。"""
    zc = (z0 + z1) / 2.0
    r = (z1 - z0) / 2.0
    pts = []
    for i in range(n + 1):                       # 上段 + 前端半圆
        a = pi / 2.0 - pi * i / n
        pts.append((x1 - r + r * cos(a), zc + r * sin(a)))
    for i in range(n + 1):                       # 下段 + 后端半圆
        a = -pi / 2.0 - pi * i / n
        pts.append((x0 + r + r * cos(a), zc + r * sin(a)))
    return pts


def track_band(name, x0, x1, z0, z1, y_c, width, mat="rubber", thick=0.06):
    """两侧履带：外轮廓挤压成环带（外径 - 内缩 0.10 的实心带）。"""
    outer = track_outline(x0, x1, z0, z1, 9)
    inner = track_outline(x0 + thick, x1 - thick, z0 + thick, z1 - thick, 9)
    bm = bmesh.new()
    A = [bm.verts.new((x, y_c - width / 2, z)) for (x, z) in outer]
    B = [bm.verts.new((x, y_c + width / 2, z)) for (x, z) in outer]
    C = [bm.verts.new((x, y_c - width / 2, z)) for (x, z) in inner]
    D = [bm.verts.new((x, y_c + width / 2, z)) for (x, z) in inner]
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((A[i], B[i], B[j], A[j]))          # 外侧面
        bm.faces.new((C[i], D[i], D[j], C[j]))          # 内侧面
        bm.faces.new((A[i], C[i], D[i], B[i]))          # 站位的环形封边（闭合环，每站一次）
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(name, bm, mat, 0.006, 2, 34, True)


# ================================================================ M1A2 SEPv3
def build_m1a2():
    k = VKit()
    L, W, H = 9.80, 3.70, 2.44
    HULL_L = 7.93

    # ---------- 车体（首上装甲斜面，尾部动力舱）
    hsec = [
        (0.00, 3.52, 1.02, 1.00, 6.0),
        (0.70, 3.60, 1.04, 1.00, 6.0),
        (2.20, 3.70, 1.06, 1.01, 6.0),
        (4.60, 3.70, 1.08, 1.01, 6.0),
        (5.90, 3.68, 1.10, 0.99, 5.0),
        (6.90, 3.58, 0.98, 0.92, 5.0),
        (7.93, 3.34, 0.74, 0.80, 4.4),
    ]
    hull = loft_x("hull", [(x, ring(w, h, e=e, n=26, z0=zc)) for (x, w, h, zc, e) in hsec],
                  mat="olive", bevel=0.008, smooth=38)

    # ---------- 履带（左 / 右两条，含诱导齿宽度）
    t1 = track_band("trk_r", 0.22, 7.62, 0.02, 1.02, 1.62, 0.62)
    t2 = track_band("trk_l", 0.22, 7.62, 0.02, 1.02, -1.62, 0.62, mat="rubber")
    track = _finish(join([t1, t2], "track"), 0.004, 2, 34)

    # ---------- 负重轮（7 对 + 前后诱导/主动轮）
    ws = []
    for i in range(7):
        x = 1.05 + i * 0.94
        for sy in (1.0, -1.0):
            ws.append(cyl("rw_%d_%d" % (i, sy), "y", 1.40 * sy, 1.86 * sy, 0.315,
                          center=(x, 0.40), mat="olive_d", n=20, bevel=0.006,
                          finish=False))
    for x, r in ((0.62, 0.36), (7.22, 0.34)):
        for sy in (1.0, -1.0):
            ws.append(cyl("sp_%d_%d" % (int(x * 10), sy), "y", 1.40 * sy, 1.86 * sy, r,
                          center=(x, 0.46), mat="olive_d", n=20, bevel=0.006,
                          finish=False))
    wheels = _finish(join(ws, "road_wheel"), 0.005, 2, 38)

    # ---------- 炮塔（分层放样，尾舱弹架）
    plan = [(1.50, 0.62), (1.72, 1.08), (2.70, 1.60), (4.55, 1.62), (5.62, 1.38),
            (6.12, 0.86), (6.12, -0.86), (5.62, -1.38), (4.55, -1.62), (2.70, -1.60),
            (1.72, -1.08), (1.50, -0.62)]
    cz = 1.50
    tsec = [(1.50, 1.00, 3.85, 0.0), (1.92, 1.00, 3.85, 0.0),
            (2.20, 0.93, 3.85, 0.0), (2.36, 0.80, 3.85, 0.0)]
    tur = loft_z("turret", [(z, _scale_plan(plan, s, 3.85, 0.0)) for (z, s, cx, cy) in tsec],
                 mat="olive2", bevel=0.010, smooth=34)
    # 炮塔尾舱栅栏 + 顶盖细节
    bust = box("bust", 1.20, 1.62, -0.95, 0.95, 1.62, 2.18, mat="olive_d",
               bevel=0.006, finish=False)
    turret = _finish(join([tur, bust], "turret"), 0.008, 2, 34)

    # ---------- 120 mm M256 滑膛炮（炮盾 + 身管 + 抽气装置）
    mant = slab("mant", [(6.00, -0.62, 1.72), (6.60, -0.55, 1.72),
                         (6.60, 0.55, 1.72), (6.00, 0.62, 1.72)],
                (0.0, 0.0, 0.50), mat="olive2", bevel=0.010, finish=False)
    bar = cyl("bar", "x", 6.45, 9.78, 0.115, 0.098, center=(0.0, 1.98),
              mat="olive_d", n=22, bevel=0.0, finish=False)
    evac = cyl("evac", "x", 8.10, 8.62, 0.148, 0.148, center=(0.0, 1.98),
               mat="olive_d", n=22, bevel=0.0, finish=False)
    muzzle = cyl("muz", "x", 9.62, 9.80, 0.122, 0.118, center=(0.0, 1.98),
                 mat="darker", n=22, bevel=0.0, finish=False)
    gun = _finish(join([mant, bar, evac, muzzle], "gun_120"), 0.004, 2, 40)

    # ---------- 车长塔（CITV + 12.7 mm M2）
    cup = cyl("cup_b", "z", 2.42, 2.74, 0.46, 0.44, center=(3.30, 0.74),
              mat="olive2", n=22, bevel=0.0, finish=False)
    hatch = cyl("cup_h", "z", 2.74, 2.80, 0.44, 0.40, center=(3.30, 0.74),
                mat="olive_d", n=22, bevel=0.0, finish=False)
    citv = box("citv", 2.96, 3.34, 0.98, 1.26, 2.36, 2.78, mat="olive_d",
               bevel=0.006, finish=False)
    mg = cyl("m2", "x", 3.42, 4.62, 0.030, 0.026, center=(0.0, 0.74),
             mat="dark", n=14, bevel=0.0, finish=False)
    mgb = box("m2b", 3.20, 3.42, 0.62, 0.86, 2.56, 2.78, mat="dark",
              bevel=0.004, finish=False)
    cupola = _finish(join([cup, hatch, citv, mg, mgb], "cupola"), 0.004, 2, 38)

    # ---------- 反应装甲块（TUSK/ARAT 瓦片：炮塔侧 + 首上）
    tiles = []
    rows = ((1.62, 1.96, 1.66), (1.96, 2.26, 1.50))   # (z0, z1, 侧向半宽) 贴合炮塔斜面
    for sy in (1.0, -1.0):
        for i in range(4):
            x = 2.80 + i * 0.72
            for (z0, z1, yb) in rows:
                tiles.append(box("t_%d_%d_%d" % (i, int(z0 * 100), int(sy)), x, x + 0.60,
                                 yb * sy, (yb + 0.14) * sy, z0, z1,
                                 mat="olive_d", bevel=0.008, finish=False))
    for i in range(3):
        y = -1.20 + i * 1.20
        tiles.append(box("tf_%d" % i, 6.55, 7.35, y - 0.42, y + 0.42, 0.92, 1.34,
                         mat="olive_d", bevel=0.008, finish=False))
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
        "kit": k, "length": L, "width": W, "height": H, "span": W,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 前后分级位移；车体之外的底盘件另加 -Z、炮塔件另加 +Z 抽离",
        "title": "M1A2 SEPv3 · 艾布拉姆斯主战坦克",
        "title_en": "M1A2 SEPV3 ABRAMS MAIN BATTLE TANK",
        "category": "地面平台 / GROUND",
        "spec": "7 PARTS · L=9.80 m · W=3.70 m",
        "cam_dir": (0.78, -1.00, 0.46),
        "fit_rect": (0.150, 0.850, 0.300, 0.715),
        "kv": [["全长", "9.80 m"], ["车宽", "3.70 m"], ["部件", "7 组"],
               ["爆炸比", "0.88 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿车体纵轴 +X 前后分级分离：车体为基准，底盘件（负重轮、履带）向 -Z 抽离，",
            "炮塔、反应装甲、车长塔、火炮依次向 +X 与 +Z 位移，形成上中下三层。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.88 × 全长 9.80 m",
    }




# ================================================================ T-90M 突破
def build_t90m():
    k = VKit()
    L, W, H = 9.50, 3.78, 2.22
    HULL_L = 6.95

    hsec = [
        (0.00, 3.58, 0.96, 0.94, 6.0),
        (0.55, 3.70, 1.00, 0.96, 6.0),
        (2.10, 3.78, 1.04, 0.98, 6.0),
        (4.30, 3.76, 1.04, 0.98, 5.0),
        (5.55, 3.70, 1.02, 0.96, 4.6),
        (6.40, 3.52, 0.92, 0.90, 4.4),
        (6.95, 3.30, 0.72, 0.82, 4.2),
    ]
    hull = loft_x("hull", [(x, ring(w, h, e=e, n=26, z0=zc)) for (x, w, h, zc, e) in hsec],
                  mat="olive", bevel=0.008, smooth=38)

    t1 = track_band("trk_r", 0.20, 6.72, 0.02, 0.94, 1.66, 0.58)
    t2 = track_band("trk_l", 0.20, 6.72, 0.02, 0.94, -1.66, 0.58)
    track = _finish(join([t1, t2], "track"), 0.004, 2, 34)

    ws = []
    for i in range(6):
        x = 0.92 + i * 1.02
        for sy in (1.0, -1.0):
            ws.append(cyl("rw_%d_%d" % (i, sy), "y", 1.44 * sy, 1.88 * sy, 0.345,
                          center=(x, 0.40), mat="olive_d", n=20, bevel=0.006,
                          finish=False))
    for x, r in ((0.58, 0.32), (6.42, 0.32)):
        for sy in (1.0, -1.0):
            ws.append(cyl("sp_%d_%d" % (int(x * 10), sy), "y", 1.44 * sy, 1.88 * sy, r,
                          center=(x, 0.44), mat="olive_d", n=20, bevel=0.006,
                          finish=False))
    wheels = _finish(join(ws, "road_wheel"), 0.005, 2, 38)

    plan = [(1.30, 0.72), (1.55, 1.18), (2.35, 1.52), (3.85, 1.52), (4.95, 1.24),
            (5.35, 0.70), (5.35, -0.70), (4.95, -1.24), (3.85, -1.52),
            (2.35, -1.52), (1.55, -1.18), (1.30, -0.72)]
    tsec = [(1.46, 1.00, 3.30, 0.0), (1.86, 0.99, 3.30, 0.0),
            (2.08, 0.90, 3.30, 0.0), (2.18, 0.74, 3.30, 0.0)]
    tur = loft_z("turret", [(z, _scale_plan(plan, s, 3.30, 0.0)) for (z, s, cx, cy) in tsec],
                 mat="olive2", bevel=0.010, smooth=32)
    ring_b = cyl("ring_b", "z", 1.28, 1.46, 1.10, 1.10, center=(3.30, 0.0),
                 mat="olive_d", n=26, bevel=0.0, finish=False)
    turret = _finish(join([tur, ring_b], "turret"), 0.008, 2, 32)

    mant = slab("mant", [(5.20, -0.58, 1.66), (5.80, -0.50, 1.66),
                         (5.80, 0.50, 1.66), (5.20, 0.58, 1.66)],
                (0.0, 0.0, 0.46), mat="olive2", bevel=0.010, finish=False)
    bar = cyl("bar", "x", 5.70, 9.42, 0.105, 0.090, center=(0.0, 1.90),
              mat="olive_d", n=22, bevel=0.0, finish=False)
    evac = cyl("evac", "x", 7.55, 8.05, 0.138, 0.138, center=(0.0, 1.90),
               mat="olive_d", n=22, bevel=0.0, finish=False)
    muzzle = cyl("muz", "x", 9.28, 9.46, 0.112, 0.108, center=(0.0, 1.90),
                 mat="darker", n=22, bevel=0.0, finish=False)
    gun = _finish(join([mant, bar, evac, muzzle], "gun_125"), 0.004, 2, 40)

    # 楔形 Relikt 反应装甲（炮塔正面两侧大楔块 + 炮塔侧 + 首上）
    wedges = []
    for sy in (1.0, -1.0):
        wedges.append(slab("w_%d" % int(sy),
                           [(4.05, 1.06 * sy, 1.52), (5.30, 0.56 * sy, 1.52),
                            (5.30, 0.56 * sy, 2.06), (4.05, 0.88 * sy, 2.20)],
                           (0.0, 0.16 * sy, 0.0), mat="olive_d", bevel=0.008,
                           finish=False))
        for i in range(3):
            x = 2.35 + i * 0.70
            wedges.append(box("s_%d_%d" % (i, int(sy)), x, x + 0.62,
                              1.46 * sy, 1.60 * sy, 1.62, 2.02,
                              mat="olive_d", bevel=0.008, finish=False))
    for i in range(3):
        y = -1.15 + i * 1.15
        wedges.append(box("f_%d" % i, 5.85, 6.62, y - 0.44, y + 0.44, 0.86, 1.28,
                          mat="olive_d", bevel=0.008, finish=False))
    era = _finish(join(wedges, "era_relikt"), 0.006, 2, 34)

    # 遥控武器站：基座 + 12.7 mm 科尔德 + 观瞄
    ped = cyl("rws_p", "z", 2.16, 2.42, 0.26, 0.24, center=(3.05, 0.62),
              mat="olive_d", n=18, bevel=0.0, finish=False)
    body = box("rws_b", 2.72, 3.30, 0.42, 0.86, 2.42, 2.68, mat="olive2",
               bevel=0.006, finish=False)
    kord = cyl("rws_k", "x", 3.30, 4.30, 0.028, 0.024, center=(0.0, 0.64),
               mat="dark", n=14, bevel=0.0, finish=False)
    sight = box("rws_s", 2.80, 3.06, 0.34, 0.56, 2.68, 2.92, mat="glass",
                bevel=0.004, finish=False)
    rws = _finish(join([ped, body, kord, sight], "rws"), 0.004, 2, 38)

    k.add("hull", "车体", "焊接车体，首上布置复合装甲与反应装甲", hull, "olive",
          off=(0.0, 0.0, 0.0))
    k.add("road_wheel", "负重轮组", "6 对负重轮 + 前后诱导/主动轮，扭杆悬挂", wheels, "olive_d",
          off=(1.7, 0.0, -3.0))
    k.add("track", "履带", "双销履带，宽 0.58 m，附橡胶衬垫", track, "rubber",
          off=(3.0, 0.0, -1.7))
    k.add("turret", "炮塔", "铸造/焊接炮塔，座圈直径 2.2 m", turret, "olive2",
          off=(4.3, 0.0, 1.4))
    k.add("era_relikt", "Relikt 反应装甲", "炮塔正面楔形与侧向、首上 Relikt 爆炸反应装甲", era, "olive_d",
          off=(5.7, 0.0, 2.6))
    k.add("rws", "遥控武器站", "12.7 mm 科尔德重机枪遥控武器站", rws, "olive2",
          off=(6.9, 0.0, 2.3))
    k.add("gun_125", "125 mm 滑膛炮", "2A46M-5 125 mm 滑膛炮，配自动装弹机", gun, "olive_d",
          off=(8.2, 0.0, 1.4))

    return {
        "kit": k, "length": L, "width": W, "height": H, "span": W,
        "axis": "+X", "up": "+Z",
        "aux_note": "主轴 +X 前后分级位移；底盘件另加 -Z、炮塔件另加 +Z 抽离",
        "title": "T-90M · 突破主战坦克",
        "title_en": "T-90M PROZVY MAIN BATTLE TANK",
        "category": "地面平台 / GROUND",
        "spec": "7 PARTS · L=9.50 m · W=3.78 m",
        "cam_dir": (0.78, -1.00, 0.46),
        "fit_rect": (0.150, 0.850, 0.300, 0.715),
        "kv": [["全长", "9.50 m"], ["车宽", "3.78 m"], ["部件", "7 组"],
               ["爆炸比", "0.86 × L"], ["总位移", "{explode_total} m"]],
        "paragraph": [
            "沿车体纵轴 +X 前后分级分离：车体为基准，负重轮与履带向 -Z 抽离，",
            "炮塔、Relikt 反应装甲、遥控武器站与 125 mm 火炮依次向 +X 与 +Z 位移。",
            "总爆炸位移 {explode_total} m，全展开跨距 {span} m。",
        ],
        "dim_label": "轴向爆炸位移 {explode_total} m  =  0.86 × 全长 9.50 m",
    }


BUILDERS = {"m1a2": build_m1a2, "t90m": build_t90m}