# -*- coding: utf-8 -*-
"""vehiclelib.py — 天穹谋断 / 破甲：非导弹装备公共管线（舰船 / 战机 / 坦克 / 轰炸机 / 航母）

复用 missilelib.py：PBR 材质表、三点光 + 面光、相机拟合、EEVEE Next 渲染（3200×1800 /
128 采样 / DOF / 16-bit）、GLB 导出、parts.json / model.json / anno.json 写出。
本文件只新增两类东西：
  1) 多边形放样 / 变厚度板 / 任意轴圆柱 等硬表面原语（导弹是回转体，装备是盒子与放样体）；
  2) 多轴爆炸位移（+X / +Y / +Z 主轴 + 部件级显式偏移），产物 schema 与导弹完全一致。
"""
import bpy, bmesh, math, json, os, sys, time, subprocess
from mathutils import Vector, Matrix
from math import radians, cos, sin, pi, tan, copysign

import missilelib as ML
from missilelib import (mat_of, mat_color, clear_scene, setup_world, setup_lights,
                        look_at, bbox_of, fit_camera, setup_render, use_eevee,
                        use_cycles, render_to, check_image, project_px, _finish,
                        join, Kit, RES_X, RES_Y, BG_HEX, log)

# ---------------------------------------------------------------- 装备配色变体
# 沿用 missilelib 的 (hex, metallic, roughness) 三元组口径；军绿 / 舰灰 / 甲板 / 橡胶 / 座舱玻璃
ML.MAT.update({
    "olive":   ("#4e5644", 0.32, 0.62),
    "olive2":  ("#414a37", 0.30, 0.66),
    "olive_d": ("#333a2c", 0.26, 0.70),
    "navy":    ("#505a66", 0.38, 0.60),
    "navy2":   ("#4b555f", 0.44, 0.58),
    "navy_d":  ("#3d4652", 0.40, 0.62),
    "deck":    ("#2f3841", 0.24, 0.70),
    "deck2":   ("#262e36", 0.22, 0.72),
    "rubber":  ("#23262b", 0.05, 0.88),
    "glass":   ("#16202c", 0.28, 0.10),
    "pale":    ("#c3cad3", 0.60, 0.40),
    "skin":    ("#98a1ad", 0.34, 0.60),
    "skin2":   ("#888f9b", 0.32, 0.62),
    "skin_d":  ("#5d6672", 0.30, 0.68),
    "stealth": ("#3a414b", 0.10, 0.78),
    "stealth2": ("#2c323a", 0.08, 0.80),
    "warn":    ("#a8552f", 0.35, 0.52),
})

EXPLODE_RATIO = 1.2
AXIS_IDX = {"+X": 0, "+Y": 1, "+Z": 2}
OUT_ROOT = os.path.join(ML.BASE, "模型_装备")   # .../破甲/模型_装备


# ---------------------------------------------------------------- 网格原语
def _obj(name, bm, mat, bevel=0.004, seg=2, smooth=40, finish=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat_of(mat))
    if finish:
        return _finish(ob, bevel, seg, smooth)
    return ob


def box(name, x0, x1, y0, y1, z0, z1, mat="olive", bevel=0.008, seg=2,
        smooth=40, finish=True):
    bm = bmesh.new()
    P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    v = [bm.verts.new(p) for p in P]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
              (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])
    return _obj(name, bm, mat, bevel, seg, smooth, finish)


def slab(name, pts, tvec, mat="olive2", bevel=0.004, smooth=35, finish=True,
         tri=False):
    """任意平面多边形沿 tvec 挤压成板（板厚方向可任意）。pts 为 3D 点列（闭合）。"""
    bm = bmesh.new()
    tv = Vector(tvec)
    A = [bm.verts.new(Vector(p)) for p in pts]
    B = [bm.verts.new(Vector(p) + tv) for p in pts]
    bm.faces.new(A)
    bm.faces.new(list(reversed(B)))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((A[i], B[i], B[j], A[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if tri:
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def var_slab(name, pts, ztop, zbot, mat="olive2", bevel=0.004, smooth=35,
             finish=True):
    """上下表面高度各自随 (x,y) 变化的厚板/翼面：ztop/zbot 为 fn(x,y)->z。"""
    bm = bmesh.new()
    A = [bm.verts.new((p[0], p[1], ztop(p[0], p[1]))) for p in pts]
    B = [bm.verts.new((p[0], p[1], zbot(p[0], p[1]))) for p in pts]
    bm.faces.new(A)
    bm.faces.new(list(reversed(B)))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((A[i], B[i], B[j], A[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def _bridge(bm, rings, caps=True):
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if caps:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def loft_x(name, secs, mat="olive", caps=True, bevel=0.005, smooth=40,
           finish=True):
    """沿 +X 放样：secs=[(x, [(y,z), ...]), ...]，各截面点数必须一致。"""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for (y, z) in pts] for (x, pts) in secs]
    _bridge(bm, rings, caps)
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def loft_z(name, secs, mat="olive", caps=True, bevel=0.005, smooth=40,
           finish=True):
    """沿 +Z 放样（炮塔 / 上层建筑 / 舰岛）：secs=[(z, [(x,y), ...]), ...]。"""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for (x, y) in pts] for (z, pts) in secs]
    _bridge(bm, rings, caps)
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def ring(w, h, e=3.2, n=24, y0=0.0, z0=0.0):
    """超椭圆截面（e=2 为椭圆，e→大 趋近矩形，带圆角）。"""
    pts = []
    for i in range(n):
        t = 2.0 * pi * i / n
        c, s = cos(t), sin(t)
        y = (w / 2.0) * copysign(abs(c) ** (2.0 / e), c)
        z = (h / 2.0) * copysign(abs(s) ** (2.0 / e), s)
        pts.append((y0 + y, z0 + z))
    return pts


def rrect(w, h, cx=0.0, cy=0.0, e=6.0, n=24):
    """水平面矩形截面（loft_z 用）：cy 为 y 方向中心，cx 为 x 方向中心。"""
    pts = []
    for i in range(n):
        t = 2.0 * pi * i / n
        c, s = cos(t), sin(t)
        x = (w / 2.0) * copysign(abs(c) ** (2.0 / e), c)
        y = (h / 2.0) * copysign(abs(s) ** (2.0 / e), s)
        pts.append((cx + x, cy + y))
    return pts


def cyl(name, axis, c0, c1, r0, r1=None, center=(0.0, 0.0), mat="steel",
        n=24, bevel=0.004, finish=True, smooth=42):
    """任意轴圆柱/圆台。axis='x'|'y'|'z'，center 为另两个坐标。"""
    r1 = r0 if r1 is None else r1
    rings = []
    for c, r in ((c0, r0), (c1, r1)):
        pts = []
        for i in range(n):
            t = 2.0 * pi * i / n
            a, b = r * cos(t), r * sin(t)
            if axis == "x":
                pts.append((c, center[0] + a, center[1] + b))
            elif axis == "y":
                pts.append((center[0] + a, c, center[1] + b))
            else:
                pts.append((center[0] + a, center[1] + b, c))
        rings.append(pts)
    bm = bmesh.new()
    rr = [[bm.verts.new(p) for p in ring_pts] for ring_pts in rings]
    _bridge(bm, rr, True)
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def hull_ring(bd, bk, zk, zd, n=7, camber=0.0, flare=0.62, deck_pinch=0.55):
    """舰体横截面闭合环：右舷龙骨→舷顶 → 甲板中线 → 左舷→龙骨。"""
    pts = []
    for i in range(n + 1):
        t = i / n
        b = bk + (bd - bk) * (t ** flare)
        pts.append((b, zk + (zd - zk) * t))
    pts.append((bd * deck_pinch, zd + camber))
    pts.append((0.0, zd + camber))
    pts.append((-bd * deck_pinch, zd + camber))
    for i in range(n, -1, -1):
        t = i / n
        b = bk + (bd - bk) * (t ** flare)
        pts.append((-b, zk + (zd - zk) * t))
    return pts


def loft_y(name, secs, mat="olive", caps=True, bevel=0.005, smooth=40,
           finish=True):
    """沿 +Y 放样（飞翼 / 机翼展向分段）：secs=[(y, [(x,z), ...]), ...]。"""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for (x, z) in pts] for (y, pts) in secs]
    _bridge(bm, rings, caps)
    return _obj(name, bm, mat, bevel, 2, smooth, finish)


def airfoil(x_le, chord, zc, thick, n=10, lower=0.72, pw=0.75):
    """翼型闭合剖面 (x,z)：上下表面各半，最大厚度在 ~35% 弦长处。"""
    up, lo = [], []
    for i in range(n + 1):
        t = i / n
        x = x_le + chord * t
        k = math.sin(math.pi * t) ** pw
        up.append((x, zc + thick * 0.5 * k))
        lo.append((x, zc - thick * 0.5 * lower * k))
    return up + list(reversed(lo[1:-1]))


def panel(name, c, nfrac, up, w, h, t, mat="navy_d", bevel=0.006, smooth=38,
          finish=True):
    """任意朝向的方板（相控阵天线面）：c=中心，nfrac=法向，up=板上方向。"""
    c = Vector(c)
    nv = Vector(nfrac).normalized()
    uv = Vector(up)
    uv = (uv - nv * uv.dot(nv)).normalized()
    rv = nv.cross(uv).normalized()
    pts = [c + rv * (w / 2) + uv * (h / 2), c - rv * (w / 2) + uv * (h / 2),
           c - rv * (w / 2) - uv * (h / 2), c + rv * (w / 2) - uv * (h / 2)]
    return slab(name, [tuple(p) for p in pts], tuple(-nv * t), mat=mat,
                bevel=bevel, smooth=smooth, finish=finish)


def mirror_y(pts):
    return [(-y, z) for (y, z) in reversed(pts)]


# ---------------------------------------------------------------- 部件收集
class VKit(Kit):
    """在 missilelib.Kit 基础上加"部件级显式爆炸向量"。"""

    def add(self, key, name, note, ob, mat, off=None):
        Kit.add(self, key, name, note, ob, mat)
        self.items[-1]["off"] = off
        return ob


# ---------------------------------------------------------------- 型号注册
VEHICLES = {}


def body_part_of(parts):
    """景深对焦：取包围盒体积最大的部件（舰体 / 机身 / 车体）。"""
    best, bv = parts[0], -1.0
    for p in parts:
        mn, mx = bbox_of([p["ob"]])
        v = (mx.x - mn.x) * (mx.y - mn.y) * (mx.z - mn.z)
        if v > bv:
            best, bv = p, v
    return best


# ---------------------------------------------------------------- 主流程
def main(code, preview=False, skip_annotate=False, out_dir=None):
    t_start = time.time()
    scene = bpy.context.scene
    clear_scene()
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    meta = VEHICLES[code]()
    kit = meta["kit"]
    parts = kit.items
    axis = meta.get("axis", "+X")
    ai = AXIS_IDX[axis]
    out = out_dir or os.path.join(meta.get("out_root") or OUT_ROOT, code)
    os.makedirs(out, exist_ok=True)

    root = bpy.data.objects.new("%s_root" % code, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = max(meta["length"] * 0.02, 0.4)
    scene.collection.objects.link(root)
    for p in parts:
        p["ob"].parent = root
        p["ob"].matrix_parent_inverse = Matrix.Identity(4)

    mn, mx = bbox_of([p["ob"] for p in parts])
    ctr = (mn + mx) / 2.0
    size = mx - mn
    log(code, "parts", len(parts), "size", [round(v, 2) for v in size])

    # ---------- 爆炸位移：显式优先，其余按主轴站序等比分配
    ext = max(size[ai], 1e-6)
    n = len(parts)
    gap = meta.get("gap_m")
    ratio = meta.get("explode_ratio", EXPLODE_RATIO)
    if gap is None:
        gap = ratio * ext / max(n - 1, 1)
    order = meta.get("order")            # 可选：key 顺序即站序
    ranked = sorted(range(n),
                    key=lambda i: (min((parts[i]["ob"].matrix_world @ Vector(c))[ai]
                                       for c in parts[i]["ob"].bound_box)))
    if order:
        pos = {k: i for i, k in enumerate(order)}
        ranked = sorted(range(n), key=lambda i: pos.get(parts[i]["key"], 99))
    rank = {i: r for r, i in enumerate(ranked)}
    for i, p in enumerate(parts):
        if p.get("off"):
            p["off"] = tuple(float(v) for v in p["off"])
        else:
            off = [0.0, 0.0, 0.0]
            off[ai] = rank[i] * gap
            p["off"] = tuple(off)
    explode_total = max(abs(p["off"][ai]) for p in parts)
    log("gap", round(gap, 3), "explode_total", round(explode_total, 3))

    setup_world(scene, 1.05)
    setup_lights(ctr, max(meta["length"], 1.0))
    cam_d = bpy.data.cameras.new("CAM")
    cam = bpy.data.objects.new("CAM", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam_dir = meta.get("cam_dir", (0.80, -1.00, 0.30))
    fit_rect = meta.get("fit_rect", (0.175, 0.825, 0.335, 0.685))
    lens = meta.get("lens", 170.0)

    setup_render(scene, preview)
    engine_used = "BLENDER_EEVEE_NEXT"
    engine_note = ""
    p_asm = os.path.join(out, "assembled_raw.png")
    p_exp = os.path.join(out, "exploded_raw.png")

    # ---------- 合体图
    fit_camera(scene, cam, [p["ob"] for p in parts], fit_rect, cam_dir, lens=lens)
    cam_d.clip_end = 60000.0          # 大型平台（航母 / 驱逐舰）长焦拟合后距可达数千米
    bpy.context.view_layer.update()
    focus_ob = body_part_of(parts)
    fmn, fmx = bbox_of([focus_ob["ob"]])
    fdist = (Vector(cam.matrix_world.translation) - (fmn + fmx) / 2.0).length
    d = cam_d
    d.dof.use_dof = True
    d.dof.focus_distance = max(fdist, 0.1)
    d.dof.aperture_fstop = 8.0
    bpy.context.view_layer.update()
    use_eevee(scene, preview)
    t_asm = None
    try:
        t_asm = render_to(scene, p_asm)
        ok, st = check_image(p_asm)
    except Exception as e:
        ok, st = False, {"err": repr(e)}
    log("EEVEE assembled", ok, st)
    if not ok:
        engine_note = "EEVEE 失败(%s) 退回 Cycles CPU" % (str(st)[:120],)
        use_cycles(scene, preview)
        engine_used = "CYCLES_CPU"
        t_asm = render_to(scene, p_asm)
        ok, st = check_image(p_asm)
        log("CYCLES assembled", ok, st)
        if not ok:
            raise RuntimeError("渲染全黑或失败: %s" % (st,))

    # ---------- 爆炸图
    for p in parts:
        p["ob"].location = Vector(p["off"])
    bpy.context.view_layer.update()
    fit_camera(scene, cam, [p["ob"] for p in parts], fit_rect, cam_dir, lens=lens)
    cam_d.clip_end = 60000.0
    bpy.context.view_layer.update()
    fmn, fmx = bbox_of([focus_ob["ob"]])
    d.dof.focus_distance = max((Vector(cam.matrix_world.translation)
                                - (fmn + fmx) / 2.0).length, 0.1)
    bpy.context.view_layer.update()
    t_exp = render_to(scene, p_exp)
    ok, st = check_image(p_exp)
    log("exploded", ok, round(t_exp, 1), st)
    if not ok:
        raise RuntimeError("爆炸图渲染失败: %s" % (st,))

    # ---------- 标注投影
    dots = []
    for i, p in enumerate(parts):
        pmn, pmx = bbox_of([p["ob"]])
        c = (pmn + pmx) / 2.0
        px, py, depth = project_px(scene, cam, c)
        _, py_top, _ = project_px(scene, cam, Vector((c.x, pmn.y, pmx.z)))
        _, py_bot, _ = project_px(scene, cam, Vector((c.x, pmx.y, pmn.z)))
        h = abs(py_bot - py_top)
        dots.append({"n": i + 1, "key": p["key"], "name": p["name"],
                     "color": p["color"], "x": round(px, 1), "y": round(py, 1),
                     "top": round(min(py_top, py_bot), 1),
                     "r": round(min(max(h / 2.0, 6.0), 52.0), 1)})
    # 比例尺：1 m 在画面上的像素（按爆炸态）
    ax0 = [0.0, 0.0, 0.0]
    a = project_px(scene, cam, Vector((ctr.x - 0.5, ctr.y, ctr.z)))
    b = project_px(scene, cam, Vector((ctr.x + 0.5, ctr.y, ctr.z)))
    px_per_m = abs(b[0] - a[0])

    # ---------- GLB
    for p in parts:
        p["ob"].location = Vector((0, 0, 0))
    bpy.context.view_layer.update()
    for o in scene.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    root.select_set(True)
    for p in parts:
        p["ob"].select_set(True)
    bpy.context.view_layer.objects.active = root
    glb = os.path.join(out, "model.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True,
                              export_apply=True, export_yup=True, export_normals=True,
                              export_materials="EXPORT", export_cameras=False,
                              export_lights=False, export_extras=True)
    log("glb", os.path.getsize(glb))

    # ---------- 参数 / JSON
    try:
        import vehicleparams as VP
    except Exception as e:
        log("vehicleparams missing", repr(e))
        VP = None

    pj = []
    for p in parts:
        item = {"key": p["key"], "name": p["name"],
                "offset": [round(p["off"][0], 4), round(p["off"][1], 4),
                           round(p["off"][2], 4)],
                "color": p["color"], "note": p["note"]}
        if VP:
            item["params"] = VP.part_params(code, p["key"])
        pj.append(item)
    with open(os.path.join(out, "parts.json"), "w", encoding="utf-8") as f:
        json.dump(pj, f, ensure_ascii=False, indent=2)

    emn, emx = bbox_of([p["ob"] for p in parts])   # 爆炸态（location 已复位，加回 off）
    espan = [size[k] + max(p["off"][k] for p in parts) -
             min(p["off"][k] for p in parts) for k in range(3)]

    model = {
        "code": code, "title": meta["title"], "title_en": meta["title_en"],
        "units": "m", "axis": axis, "up": meta.get("up", "+Z"),
        "explode_axis": axis,
        "explode_aux": meta.get("aux_note", ""),
        "length_m": round(meta["length"], 3),
        "width_m": round(meta.get("width", 0.0), 3),
        "height_m": round(meta.get("height", 0.0), 3),
        "span_m": round(meta.get("span", 0.0), 3),
        "parts_count": len(parts),
        "explode_ratio": ratio, "explode_gap_m": round(gap, 4),
        "explode_total_m": round(explode_total, 4),
        "explode_span_m": round(espan[ai], 4),
        "explode_span_xyz_m": [round(v, 3) for v in espan],
        "engine": engine_used, "engine_note": engine_note,
        "render": {"exploded": "exploded.png", "assembled": "assembled.png",
                   "resolution": [RES_X, RES_Y],
                   "samples": 16 if preview else ML.SAMPLES,
                   "color_depth": 16, "denoise": True,
                   "dof": {"fstop": 8.0, "focus_distance_m": round(d.dof.focus_distance, 2),
                           "focus_target": focus_ob["key"]},
                   "metal_roughness_gain": ML.ROUGH_GAIN,
                   "background": BG_HEX},
        "params": VP.model_params(code) if VP else [],
        "geometry": "procedural_bmesh_loft", "blender": bpy.app.version_string,
        "render_seconds": {"assembled": round(t_asm or 0.0, 1),
                           "exploded": round(t_exp, 1)},
        "camera": {"direction": list(cam_dir), "lens_mm": lens,
                   "fit_rect": list(fit_rect), "mode": "perspective_near_ortho"},
        "category": meta.get("category", ""),
    }
    with open(os.path.join(out, "model.json"), "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False, indent=2)

    def _tok(txt):
        return (str(txt).replace("{explode_total}", "%.2f" % explode_total)
                .replace("{span}", "%.2f" % espan[ai])
                .replace("{gap}", "%.2f" % gap))
    kv = meta.get("kv") or [["全长", "%.2f m" % meta["length"]],
                            ["部件", "%d 组" % len(parts)],
                            ["爆炸比", "%.1f × L" % ratio],
                            ["总位移", "%.2f m" % explode_total],
                            ["轴向", axis]]
    anno = {
        "code": code, "title": meta["title"], "title_en": meta["title_en"],
        "spec": meta.get("spec") or "%d PARTS · L=%.2f m" % (len(parts), meta["length"]),
        "left_header": "部件清单 / PARTS INDEX",
        "right_header": "爆炸关系 / EXPLODE ORDER",
        "paragraph": [_tok(x) for x in (meta.get("paragraph") or ["沿 %s 主轴逐级分离。" % axis])],
        "dots": dots,
        "offsets": [{"n": i + 1, "key": p["key"], "v": round(p["off"][ai], 3)}
                    for i, p in enumerate(parts)],
        "kv": [[k, _tok(v)] for (k, v) in kv],
        "model_params": ([{"key": p["key"], "name": p["name"], "value": p["value"],
                           "unit": p.get("unit", ""),
                           "text": VP.format_value(p),
                           "source_type": p.get("source_type")}
                          for p in VP.model_params(code)] if VP else []),
        "spec_card": ([{"name": p["name"], "text": p["card_text"]}
                       for p in VP.spec_rows(code, 6)] if VP else []),
        "dim": {"total_offset": round(explode_total, 3),
                "axis": "z" if axis == "+Z" else ("y" if axis == "+Y" else "x"),
                "label": _tok(meta.get("dim_label") or
                              ("轴向爆炸位移 %.2f m  =  %.1f × 全长 %.2f m"
                               % (explode_total, ratio, meta["length"]))),
                "span": round(espan[ai], 3)},
        "scale": {"px_per_m": round(px_per_m, 2), "len_m": 1.0},
        "footer": "天穹谋断 · 破甲 / 非导弹装备 · 程序化几何 Blender %s · %s · %dx%d" % (
            bpy.app.version_string,
            "EEVEE Next" if engine_used.startswith("BLENDER") else "Cycles CPU",
            RES_X, RES_Y),
    }
    with open(os.path.join(out, "anno.json"), "w", encoding="utf-8") as f:
        json.dump(anno, f, ensure_ascii=False, indent=2)

    log("done %s in %.1fs" % (code, time.time() - t_start))

    if not skip_annotate:
        proj = os.path.dirname(ML.BASE)
        py = os.path.join(proj, ".venv", "Scripts", "python.exe")
        if not os.path.exists(py):
            py = sys.executable
        ann = os.path.join(ML.HERE, "annotate.py")
        r = subprocess.run([py, ann, "--model-dir", out], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        log("annotate rc", r.returncode)
        if r.stdout.strip():
            log(r.stdout.strip()[-1200:])
        if r.returncode != 0:
            log("ANNOTATE FAILED", r.stderr[-1500:])
    log("total %.1fs" % (time.time() - t_start))
    return 0