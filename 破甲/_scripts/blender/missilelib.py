
# -*- coding: utf-8 -*-
"""missilelib.py — 天穹谋断 / 破甲：导弹三维分解建模与渲染公共库
纯程序化几何（bmesh 车削 + 图元 + 布尔/合并），无外部模型依赖。
运行： blender.exe -b -P build_<code>.py
"""
import bpy, bmesh, math, json, os, sys, time, subprocess
from mathutils import Vector, Matrix
from math import radians, tan, pi
from bpy_extras.object_utils import world_to_camera_view

# ---------------------------------------------------------------- 路径
HERE = os.path.dirname(os.path.abspath(__file__))          # .../_scripts/blender
BASE = os.path.dirname(os.path.dirname(HERE))              # .../破甲
OUT_ROOT = os.path.join(BASE, "模型")
RES_X, RES_Y = 3200, 1800
BG_HEX = "#05080f"

# ---------------------------------------------------------------- 颜色 / 材质
def _s2l(v):
    v = v / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

def hex_lin(h):
    h = h.lstrip("#")
    return (_s2l(int(h[0:2], 16)), _s2l(int(h[2:4], 16)), _s2l(int(h[4:6], 16)), 1.0)

# 粗糙度基准按 0.35 -> 0.28 的口径统一乘 0.8，金属面稍锐利、长条高光更挺
ROUGH_GAIN = 0.8

MAT = {
    "silver":  ("#c8ccd4", 0.90, 0.35),
    "silver2": ("#b9c0ca", 0.90, 0.38),
    "steel":   ("#a8b0bb", 0.92, 0.32),
    "accent":  ("#96a2b4", 0.88, 0.36),
    "dark":    ("#4b535c", 0.85, 0.42),
    "darker":  ("#3a444e", 0.82, 0.45),
    "copper":  ("#b87333", 0.95, 0.30),
}

def _micro_bump(nt, bsdf, strength=0.02, scale=340.0):
    """极细噪声 bump：让金属面不再像一块平板，强度 0.02 不破坏形体。"""
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.location = (-520, -260)
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 2.0
    tex.inputs["Roughness"].default_value = 0.55
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-260, -260)
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return bump

def mat_of(key):
    name = "M_" + key
    m = bpy.data.materials.get(name)
    if m:
        return m
    hexc, met, rough = MAT[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = hex_lin(hexc)
    b.inputs["Metallic"].default_value = met
    b.inputs["Roughness"].default_value = round(rough * ROUGH_GAIN, 3)
    _micro_bump(nt, b)
    m.diffuse_color = hex_lin(hexc)
    return m

def mat_color(key):
    return MAT[key][0]

# ---------------------------------------------------------------- 场景清理
def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.images, bpy.data.node_groups,
                 bpy.data.worlds, bpy.data.collections):
        for b in list(coll):
            try:
                coll.remove(b)
            except Exception:
                pass

# ---------------------------------------------------------------- 网格基元
def _finish(ob, bevel=0.0035, seg=2, smooth=38.0):
    if bevel and bevel > 0:
        md = ob.modifiers.new("bev", "BEVEL")
        md.width = bevel
        md.segments = seg
        md.limit_method = "ANGLE"
        md.angle_limit = radians(45)
        md.harden_normals = False
    for p in ob.data.polygons:
        p.use_smooth = True
    for o in bpy.context.scene.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=radians(smooth))
    except Exception:
        pass
    return ob

def lathe(name, profile, seg=72, mat="silver", bevel=0.0035, finish=True, smooth=38.0):
    """绕 +X 轴车削：profile=[(x, r), ...]，r=0 的端点自动封口。"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new((float(x), 0.0, float(max(r, 0.0)))) for (x, r) in profile]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(bm, geom=vs + es, cent=(0, 0, 0), axis=(1, 0, 0), dvec=(0, 0, 0),
                   angle=2 * pi, steps=seg, use_duplicate=False, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat_of(mat))
    return _finish(ob, bevel, 2, smooth) if finish else ob

def tube(name, x0, x1, r, mat="silver", cham=0.006, bands=(), finish=True):
    """圆柱舱段；bands=[(x_center, half_width, raise)] 生成环形加强筋。"""
    ch = min(cham, (x1 - x0) * 0.18)
    pts = [(x0, 0.0), (x0, r * 0.84), (x0 + ch, r)]
    for (bx, bw, br) in sorted(bands):
        pts += [(bx - bw, r), (bx - bw + 0.004, r + br), (bx + bw - 0.004, r + br), (bx + bw, r)]
    pts += [(x1 - ch, r), (x1, r * 0.84), (x1, 0.0)]
    return lathe(name, pts, mat=mat, finish=finish)

def ogive_pts(x_tip, length, r_base, n=26, t0=0.0, t1=1.0):
    """切面卵形头锥轮廓（x, r）。t0..t1 为归一化轴向区间。"""
    rho = (r_base ** 2 + length ** 2) / (2.0 * r_base)
    out = []
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n
        x = t * length
        rr = math.sqrt(max(rho ** 2 - (length - x) ** 2, 0.0)) - (rho - r_base)
        out.append((x_tip + x, max(rr, 0.0)))
    return out

def cone_pts(x_tip, length, r_base, n=22, power=1.0, t0=0.0, t1=1.0):
    out = []
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n
        out.append((x_tip + t * length, r_base * ((1.0 - t) ** power)))
    return out

def nozzle(name, x0, x1, r_throat, r_exit, wall=0.014, mat="copper", n=16, finish=True):
    """钟形喷管壳（实体：外壁 + 出口唇 + 内壁 + 喉部封口）。"""
    outer = []
    for i in range(n + 1):
        t = i / n
        outer.append((x0 + (x1 - x0) * t, r_throat + (r_exit - r_throat) * (t ** 1.75)))
    inner = []
    for i in range(n + 1):
        t = i / n
        rt = max(r_throat - wall, 0.010)
        re = max(r_exit - wall, rt)
        inner.append((x0 + (x1 - x0) * t, rt + (re - rt) * (t ** 1.75)))
    prof = [(x0, 0.0)] + outer + [(x1, max(r_exit - wall, 0.010))]
    prof += list(reversed(inner))[1:]
    prof += [(x0, 0.0)]
    return lathe(name, prof, mat=mat, bevel=0.0025, finish=finish, smooth=42)

def plate(name, pts, y0, y1, mat="silver", bevel=0.003, finish=True, angle=0.0):
    """XZ 平面多边形沿 Y 挤出成板（尾翼/弹翼），再绕 X 轴旋转 angle 度。"""
    bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for (x, z) in pts]
    b = [bm.verts.new((x, y1, z)) for (x, z) in pts]
    bm.faces.new(list(reversed(a)))
    bm.faces.new(b)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat_of(mat))
    if angle:
        ob.rotation_euler = (radians(angle), 0.0, 0.0)
    return _finish(ob, bevel, 2, 40.0) if finish else ob

def hexa(name, x0, x1, f0, f1, mat="steel", bevel=0.003, finish=True):
    """四边形棱柱：f0/f1 = [(y,z) x4] 分别为 x0 / x1 端面。"""
    bm = bmesh.new()
    A = [bm.verts.new((x0, y, z)) for (y, z) in f0]
    B = [bm.verts.new((x1, y, z)) for (y, z) in f1]
    bm.faces.new(list(reversed(A)))
    bm.faces.new(B)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((A[i], A[j], B[j], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat_of(mat))
    return _finish(ob, bevel, 2, 40.0) if finish else ob

def join(objs, name):
    for o in bpy.context.scene.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name + "_mesh"
    return ob

def fin_set_geo(prefix, prof_pts, thick, angles, mat="silver"):
    """一片/一组尾翼：绕 X 轴按 angles 排布后合并为单一物体（未收尾）。"""
    parts = []
    for a in angles:
        parts.append(plate("%s_%d" % (prefix, int(a)), prof_pts, -thick / 2, thick / 2,
                           mat=mat, bevel=0.0, finish=False, angle=a))
    return parts

def fin_profile(x_le, chord_root, chord_tip, span, sweep, r_in):
    """后掠梯形翼剖面（x,z）。"""
    return [(x_le, r_in),
            (x_le + chord_root, r_in),
            (x_le + sweep + chord_tip, r_in + span),
            (x_le + sweep, r_in + span)]

# ---------------------------------------------------------------- 灯光 / 世界
def setup_world(scene, strength=1.12):
    w = bpy.data.worlds.new("WQ")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    e = ramp.color_ramp
    # 渐变世界：底部近黑 -> 顶部深蓝，金属长条高光靠这层环境梯度拉开
    e.elements[0].position = 0.0
    e.elements[0].color = (0.0015, 0.0025, 0.0055, 1)
    e.elements[1].position = 1.0
    e.elements[1].color = (0.034, 0.082, 0.168, 1)
    mid = e.elements.new(0.50)
    mid.color = (0.014, 0.028, 0.058, 1)
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs[0], out.inputs[0])

def aim(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

def add_area(name, loc, target, size, energy, color=(1, 1, 1), shape="RECTANGLE"):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = shape
    ld.size = size[0] if shape == "SQUARE" else size[0]
    if shape == "RECTANGLE":
        ld.size_y = size[1]
    ld.energy = energy
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    aim(ob, target)
    return ob

def setup_lights(ctr, L):
    """三点光 + 弱环境。KEY 改为 4 m × 1.5 m 柔性面光，让弹体出现贯通的长条高光；
    RIM 加强到能勾出弹体轮廓；FILL/BOUNCE 只补暗部，不抢高光。"""
    s = L / 6.17
    add_area("KEY",  ctr + Vector((-4.6, -7.5, 5.6)) * s, ctr, (4.0 * s, 1.2 * s), 4300 * s * s)
    add_area("FILL", ctr + Vector((8.0, -5.0, 1.2)) * s, ctr, (7.0 * s, 5.0 * s), 1050 * s * s,
             color=(0.86, 0.91, 1.0))
    add_area("RIM",  ctr + Vector((1.0, 7.0, 5.0)) * s, ctr, (9.0 * s, 2.2 * s), 5200 * s * s,
             color=(0.88, 0.94, 1.0))
    add_area("BOUNCE", ctr + Vector((-1.0, -2.0, -6.0)) * s, ctr, (8.0 * s, 5.0 * s), 650 * s * s,
             color=(0.80, 0.86, 1.0))

def look_at(cam, eye, target, roll=0.0):
    d = (Vector(eye) - Vector(target)).normalized()
    up = Vector((0, 0, 1))
    right = up.cross(d)
    if right.length < 1e-6:
        right = Vector((0, 1, 0))
    right.normalize()
    true_up = d.cross(right).normalized()
    if roll:
        c, s = math.cos(roll), math.sin(roll)
        r2 = right * c + true_up * s
        u2 = true_up * c - right * s
        right, true_up = r2, u2
    m = Matrix(((right.x, true_up.x, d.x, eye.x),
                (right.y, true_up.y, d.y, eye.y),
                (right.z, true_up.z, d.z, eye.z),
                (0, 0, 0, 1)))
    cam.matrix_world = m

def body_part(parts):
    """取弹体中段部件（景深对焦用；没有 body 就取中间那件）。"""
    for p in parts:
        if p["key"] == "body":
            return p
    return parts[len(parts) // 2]


def focus_of(parts):
    mn, mx = bbox_of([body_part(parts)["ob"]])
    return (mn + mx) / 2.0


def setup_dof(cam, target, fstop=8.0, blur_max=12.0):
    """轻微景深：焦点打在弹体中段，f/8 等效，远景微虚但部件仍清晰。"""
    d = cam.data
    d.dof.use_dof = True
    eye = Vector(cam.matrix_world.translation)
    d.dof.focus_distance = max((eye - Vector(target)).length, 0.1)
    d.dof.aperture_fstop = fstop
    for attr, val in (("aperture_blur_max", blur_max), ("aperture_blur_min", 0.0)):
        if hasattr(d.dof, attr):      # 4.x 已移除该对属性，有则用
            try:
                setattr(d.dof, attr, val)
            except Exception:
                pass
    return d.dof.focus_distance


def bbox_of(objs):
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    for ob in objs:
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i])
                mx[i] = max(mx[i], w[i])
    return mn, mx

def fit_camera(scene, cam, objs, rect, direction, lens=170.0, iters=24):
    """把 objs 的包围盒投到归一化矩形 rect=(u0,u1,v0,v1) 内（透视，自动解算距离与偏移）。"""
    u0, u1, v0, v1 = rect
    mn, mx = bbox_of(objs)
    corners = [Vector((x, y, z)) for x in (mn.x, mx.x) for y in (mn.y, mx.y) for z in (mn.z, mx.z)]
    tgt = (mn + mx) / 2.0
    d = Vector(direction).normalized()
    dist = (mx - mn).length * 2.2
    cam.data.lens = lens
    cam.data.sensor_fit = "AUTO"
    cam.data.clip_start = 0.05
    cam.data.clip_end = 4000.0
    tanx = tan(cam.data.angle_x / 2.0)
    tany = tanx * (RES_Y / RES_X)
    for _ in range(iters):
        eye = tgt + d * dist
        look_at(cam, eye, tgt)
        bpy.context.view_layer.update()
        us, vs = [], []
        for p in corners:
            co = world_to_camera_view(scene, cam, p)
            us.append(co.x)
            vs.append(co.y)
        umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
        sc = min((u1 - u0) / max(umax - umin, 1e-6), (v1 - v0) / max(vmax - vmin, 1e-6))
        dist = dist / sc
        w = 2.0 * dist * tanx
        h = 2.0 * dist * tany
        cu = (umin + umax) / 2.0
        cv = (vmin + vmax) / 2.0
        du = (u0 + u1) / 2.0 - cu
        dv = (v0 + v1) / 2.0 - cv
        eye2 = tgt + d * dist
        look_at(cam, eye2, tgt)
        mw = cam.matrix_world
        right = Vector((mw[0][0], mw[1][0], mw[2][0]))
        up = Vector((mw[0][1], mw[1][1], mw[2][1]))
        tgt = tgt + right * (-du * w) + up * (-dv * h)
    return tgt, dist

def project_px(scene, cam, p):
    co = world_to_camera_view(scene, cam, p)
    return co.x * RES_X, (1.0 - co.y) * RES_Y, co.z

# ---------------------------------------------------------------- 渲染
def setup_render(scene, preview=False):
    r = scene.render
    r.resolution_x = RES_X
    r.resolution_y = RES_Y
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "16"          # 16-bit：暗部渐变不出色带
    r.image_settings.compression = 15
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.55
    scene.view_settings.gamma = 1.0
    scene.display_settings.display_device = "sRGB"
    if preview:
        r.resolution_x, r.resolution_y = 1280, 720
        r.resolution_percentage = 100

SAMPLES = 128


def use_eevee(scene, preview=False):
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    ee = scene.eevee
    ee.taa_render_samples = 16 if preview else SAMPLES
    ee.use_raytracing = True
    ee.ray_tracing_method = "SCREEN"
    ee.use_shadows = True
    ee.shadow_ray_count = 2
    ee.shadow_step_count = 8
    ee.use_fast_gi = True
    # EEVEE Next 的降噪：4.5 无独立开关，靠 rays/samples 组合；有则开
    for attr, val in (("use_denoising", True), ("use_raytracing_options", None)):
        if attr == "use_raytracing_options":
            continue
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except Exception:
                pass
    try:  # 光线追踪分辨率拉满，金属反射不糊
        o = ee.ray_tracing_options
        for k, v in (("resolution_scale", "1"), ("trace_max_roughness", 0.6)):
            if hasattr(o, k):
                setattr(o, k, v)
    except Exception:
        pass

def use_cycles(scene, preview=False):
    try:
        bpy.ops.preferences.addon_enable(module="cycles")
    except Exception:
        pass
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16 if preview else SAMPLES
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.use_adaptive_sampling = True

def render_to(scene, path):
    scene.render.filepath = path
    if os.path.exists(path):
        os.remove(path)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - t0

def check_image(path):
    """返回 (ok, stat) —— 全黑/空图判失败。"""
    if not os.path.exists(path) or os.path.getsize(path) < 5000:
        return False, {"reason": "missing_or_tiny"}
    try:
        import numpy as np
        img = bpy.data.images.load(path)
        n = len(img.pixels)
        arr = np.empty(n, dtype=np.float32)
        img.pixels.foreach_get(arr)
        bpy.data.images.remove(img)
        a = arr[3::4]
        rgb = arr[0::4]
        stat = {"alpha_max": float(a.max()) if a.size else 0.0,
                "alpha_mean": float(a.mean()) if a.size else 0.0,
                "rgb_std": float(rgb.std()) if rgb.size else 0.0,
                "bytes": os.path.getsize(path)}
        ok = stat["alpha_max"] > 0.5 and stat["alpha_mean"] > 0.01 and stat["rgb_std"] > 0.004
        return ok, stat
    except Exception as e:
        return True, {"reason": "check_skipped:%s" % e}


# ================================================================ 型号定义
class Kit:
    def __init__(self):
        self.items = []

    def add(self, key, name, note, ob, mat):
        ob.name = key
        self.items.append({"key": key, "name": name, "note": note,
                           "ob": ob, "mat": mat, "color": mat_color(mat)})


def build_thaad():
    k = Kit(); L, R, NL = 6.17, 0.185, 1.00
    k.add("seeker", "导引头",
          "红外成像导引头，末段自主捕获并锁定高速再入弹头",
          lathe("seeker", ogive_pts(0, NL, R, 26, 0.0, 0.34) + [(0.34, 0.0)], mat="darker"), "darker")
    k.add("nose_cone", "头锥",
          "复合材质气动整流罩，承受大气层内外高速气动加热",
          lathe("nose_cone", [(0.34, 0.0)] + ogive_pts(0, NL, R, 34, 0.34, 1.0) + [(NL, 0.0)],
                mat="dark"), "dark")
    k.add("body", "弹体主段",
          "铝合金承力壳体，内部集成杀伤器与仪器舱段",
          tube("body", 1.00, 2.55, R, bands=[(1.55, 0.016, 0.005), (2.12, 0.014, 0.004)]), "silver")
    cs = tube("cs_t", 2.55, 3.80, R * 1.015, bands=[(2.62, 0.02, 0.008)], finish=False)
    strakes = fin_set_geo("strk", fin_profile(2.72, 0.62, 0.40, 0.030, 0.10, R - 0.008),
                          0.024, (45, 135, 225, 315))
    k.add("control_section", "姿控舱",
          "姿控发动机与舵机舱，负责末段姿态修正与机动",
          _finish(join([cs] + strakes, "control_section"), 0.0035, 2, 38), "accent")
    fs_t = lathe("fs_t", [(3.80, 0.0), (3.80, R * 0.84), (3.806, R), (4.52, R),
                          (5.20, R * 1.27), (5.20, 0.0)], finish=False)
    fins = fin_set_geo("fin", fin_profile(4.46, 0.62, 0.30, 0.315, 0.26, R - 0.012),
                       0.020, (45, 135, 225, 315))
    k.add("fin_set", "尾翼组",
          "四片十字尾翼提供静稳定与气动控制力矩",
          _finish(join([fs_t] + fins, "fin_set"), 0.0035, 2, 38), "silver")
    k.add("motor", "单级发动机",
          "单级固体火箭发动机，提供起飞与中段持续推力",
          tube("motor", 5.20, 5.94, R * 0.905, bands=[(5.26, 0.018, 0.006)]), "silver2")
    k.add("nozzle", "喷管",
          "铜合金喷管，将燃气加速排出产生反作用推力",
          nozzle("nozzle", 5.94, L, 0.072, 0.150), "copper")
    return k, L, R * 2, "THAAD · 萨德末段高空区域防御拦截弹", "THAAD TERMINAL HIGH ALTITUDE AREA DEFENSE"


def build_tomahawk():
    k = Kit(); L, R = 5.56, 0.26
    k.add("nose_cone", "头锥",
          "钝头气动整流罩，内部容纳末制导与战斗部前端",
          lathe("nose_cone", ogive_pts(0, 0.50, R, 30) + [(0.50, 0.0)], mat="dark"), "dark")
    k.add("guidance_section", "制导舱",
          "惯导与 GPS 复合制导舱，全程解算航路并修正偏差",
          tube("guidance_section", 0.50, 1.45, R, bands=[(1.38, 0.018, 0.005)]), "silver")
    k.add("body", "弹体主段",
          "铝合金油箱与战斗部舱段，构成弹体主要承载结构",
          tube("body", 1.45, 2.60, R, bands=[(1.62, 0.022, 0.006), (2.36, 0.018, 0.005)]), "silver")
    ws = tube("ws_t", 2.60, 3.55, R, bands=[(2.66, 0.02, 0.005)], finish=False)
    wings = fin_set_geo("wing", fin_profile(2.74, 0.52, 0.40, 1.335 - R, 0.09, R - 0.012),
                        0.048, (90, 270))
    k.add("wing_set", "折叠翼组",
          "平直折叠弹翼，巡航段展开提供升力维持平飞",
          _finish(join([ws] + wings, "wing_set"), 0.0035, 2, 38), "silver")
    it = tube("it_t", 3.55, 4.25, R, bands=[(3.62, 0.02, 0.005)], finish=False)
    scoop = hexa("scoop", 3.58, 4.22,
                 [(-0.170, -0.455), (0.170, -0.455), (0.170, -0.215), (-0.170, -0.215)],
                 [(-0.170, -0.300), (0.170, -0.300), (0.170, -0.215), (-0.170, -0.215)],
                 mat="steel", bevel=0.0, finish=False)
    mouth = hexa("mouth", 3.560, 3.585,
                 [(-0.158, -0.443), (0.158, -0.443), (0.158, -0.227), (-0.158, -0.227)],
                 [(-0.158, -0.443), (0.158, -0.443), (0.158, -0.227), (-0.158, -0.227)],
                 mat="darker", bevel=0.0, finish=False)
    k.add("intake", "进气口",
          "涡扇发动机进气道与整流罩，保证巡航段持续吸气",
          _finish(join([it, scoop, mouth], "intake"), 0.0035, 2, 38), "steel")
    k.add("booster", "助推器",
          "固体火箭助推段，为舰射与潜射型提供初始加速",
          tube("booster", 4.25, 5.20, R * 1.08, bands=[(4.31, 0.022, 0.008), (5.12, 0.02, 0.006)]),
          "silver2")
    k.add("nozzle", "尾喷管",
          "涡扇发动机尾喷管，汇聚并加速排气产生推力",
          nozzle("nozzle", 5.20, L, 0.100, 0.200, wall=0.016), "copper")
    return k, L, R * 2, "BGM-109 · 战斧巡航导弹", "BGM-109 TOMAHAWK CRUISE MISSILE"


def build_s400_48n6():
    k = Kit(); L, R, NL = 7.50, 0.2575, 1.00
    k.add("seeker", "雷达导引头",
          "半主动雷达导引头，接收地面照射回波跟踪目标",
          lathe("seeker", ogive_pts(0, NL, R, 26, 0.0, 0.38) + [(0.38, 0.0)], mat="darker"), "darker")
    k.add("nose_cone", "头锥",
          "气动整流罩，保护导引头天线并降低激波阻力",
          lathe("nose_cone", [(0.38, 0.0)] + ogive_pts(0, NL, R, 34, 0.38, 1.0) + [(NL, 0.0)],
                mat="dark"), "dark")
    cs = tube("cs_t", 1.00, 1.95, R, bands=[(1.06, 0.022, 0.007)], finish=False)
    canards = fin_set_geo("cnr", fin_profile(1.10, 0.34, 0.20, 0.090, 0.14, R - 0.008),
                          0.016, (45, 135, 225, 315))
    k.add("control_section", "舵机舱",
          "前置舵面与舵机舱，提供初始段快速姿态响应",
          _finish(join([cs] + canards, "control_section"), 0.0035, 2, 38), "accent")
    k.add("body", "弹体主段",
          "主承力弹体与燃料舱，连接前段与后级发动机",
          tube("body", 1.95, 4.10, R, bands=[(2.62, 0.026, 0.006), (3.44, 0.022, 0.005)]), "silver")
    k.add("interstage", "级间段",
          "连接前后舱段的过渡结构，内含级间分离与点火装置",
          lathe("interstage", [(4.10, 0.0), (4.10, R * 0.84), (4.108, R), (4.62, R * 0.985),
                               (5.15, R * 0.915), (5.15, 0.0)],
                mat="silver2"), "silver2")
    k.add("motor", "固体发动机",
          "单级固体火箭发动机，为全程飞行提供主推力",
          tube("motor", 5.15, 6.45, R * 0.855, bands=[(5.24, 0.024, 0.006)]), "silver2")
    fs_t = tube("fs_t", 6.45, 7.15, R * 0.915, bands=[(6.52, 0.02, 0.006)], finish=False)
    fins = fin_set_geo("fin", fin_profile(6.50, 0.44, 0.22, 0.305, 0.18, R * 0.915 - 0.010),
                       0.018, (45, 135, 225, 315))
    k.add("fin_set", "尾翼组",
          "四片大展弦比稳定翼，保证超声速段飞行稳定",
          _finish(join([fs_t] + fins, "fin_set"), 0.0035, 2, 38), "silver")
    k.add("nozzle", "喷管",
          "铜合金喷管组件，控制燃气膨胀与推力矢量",
          nozzle("nozzle", 7.15, L, 0.082, 0.175), "copper")
    return k, L, R * 2, "48N6 · S-400 配套远程防空拦截弹", "S-400 48N6 LONG RANGE SAM"


def build_iskander():
    k = Kit(); L, R, NL = 7.20, 0.460, 1.60
    k.add("seeker", "导引头",
          "光学与雷达复合导引头，末段成像匹配并修正落点",
          lathe("seeker", ogive_pts(0, NL, R, 26, 0.0, 0.34) + [(0.55, 0.0)], mat="darker"), "darker")
    k.add("nose_cone", "头锥",
          "钝锥形耐烧蚀头锥，兼顾再入防热与低可探测性",
          lathe("nose_cone", [(0.55, 0.0)] + ogive_pts(0, NL, R, 34, 0.34, 1.0) + [(NL, 0.0)],
                mat="dark"), "dark")
    k.add("body", "弹体主段",
          "短粗弹体承力结构，容纳战斗部与燃料贮箱",
          tube("body", 1.60, 3.60, R, bands=[(2.18, 0.03, 0.007), (3.02, 0.026, 0.006)]), "silver")
    cs = tube("cs_t", 3.60, 4.90, R * 1.012, bands=[(3.66, 0.03, 0.009)], finish=False)
    cfins = fin_set_geo("cf", fin_profile(3.66, 0.58, 0.36, 0.140, 0.24, R - 0.010),
                        0.028, (45, 135, 225, 315))
    k.add("control_section", "姿控舱",
          "气动舵与姿控系统，实现全程机动变轨与末段突防",
          _finish(join([cs] + cfins, "control_section"), 0.0035, 2, 38), "accent")
    fs_t = lathe("fs_t", [(4.90, 0.0), (4.90, R * 0.84), (4.906, R * 0.965), (5.30, R * 0.945),
                          (6.10, R * 0.885), (6.10, 0.0)], finish=False)
    fins = fin_set_geo("fin", fin_profile(5.02, 0.86, 0.40, 0.520, 0.34, R * 0.945 - 0.012),
                       0.034, (45, 135, 225, 315))
    k.add("fin_set", "尾翼组",
          "四片大尺寸尾翼，提供静稳定与大角度机动能力",
          _finish(join([fs_t] + fins, "fin_set"), 0.0035, 2, 38), "silver")
    k.add("motor", "固体发动机",
          "大直径固体发动机，短时间内输出高推重比推力",
          tube("motor", 6.10, 6.85, R * 0.845, bands=[(6.18, 0.03, 0.007)]), "silver2")
    k.add("nozzle", "喷管",
          "大扩张比喷管，将高压燃气膨胀加速形成主推力",
          nozzle("nozzle", 6.85, L, 0.150, 0.330, wall=0.020), "copper")
    return k, L, R * 2, "9M723 · 匕首 / 伊斯坎德尔-M 弹道导弹", "KINZHAL / ISKANDER-M AEROBALLISTIC"


MODELS = {
    "thaad": build_thaad,
    "tomahawk": build_tomahawk,
    "s400_48n6": build_s400_48n6,
    "iskander": build_iskander,
}

# 相机：斜 3/4（方位约 -51°，仰角约 17°），长焦近正交弱透视
CAM_DIR = (0.80, -1.00, 0.30)
FIT_RECT = (0.175, 0.825, 0.335, 0.685)   # u0,u1,v0,v1
EXPLODE_RATIO = 1.2


# ================================================================ 主流程
def log(*a):
    print("[WQ]", *a, flush=True)


def main(code, preview=False, skip_annotate=False, out_dir=None):
    t_start = time.time()
    fn = MODELS[code]
    scene = bpy.context.scene
    clear_scene()
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    k, L, D, title, title_en = fn()
    parts = k.items
    total_len = 0.0
    for p in parts:
        total_len = max(total_len, max((p["ob"].matrix_world @ Vector(c)).x for c in p["ob"].bound_box))
    log(code, "parts", len(parts), "span_x", round(total_len, 4))

    out = out_dir or os.path.join(OUT_ROOT, code)
    os.makedirs(out, exist_ok=True)

    root = bpy.data.objects.new("%s_root" % code, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.4
    scene.collection.objects.link(root)
    for p in parts:
        p["ob"].parent = root
        p["ob"].matrix_parent_inverse = Matrix.Identity(4)

    mn, mx = bbox_of([p["ob"] for p in parts])
    ctr = (mn + mx) / 2.0
    setup_world(scene, 1.05)
    setup_lights(ctr, L)
    cam_d = bpy.data.cameras.new("CAM")
    cam = bpy.data.objects.new("CAM", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # 归一化：使最末部件的位移 == EXPLODE_RATIO × 弹长（总爆炸距离）
    last_bx = max(min((p["ob"].matrix_world @ Vector(c)).x for c in p["ob"].bound_box) for p in parts)
    gap_ratio = EXPLODE_RATIO * total_len / max(last_bx, 1e-6)
    log("gap_ratio", round(gap_ratio, 4))
    for p in parts:
        bx = min((p["ob"].matrix_world @ Vector(c)).x for c in p["ob"].bound_box)
        p["off"] = (gap_ratio * bx, 0.0, 0.0)
        p["bx"] = bx

    setup_render(scene, preview)
    engine_used = "BLENDER_EEVEE_NEXT"
    engine_note = ""
    p_asm = os.path.join(out, "assembled_raw.png")
    p_exp = os.path.join(out, "exploded_raw.png")

    fit_camera(scene, cam, [p["ob"] for p in parts], FIT_RECT, CAM_DIR)
    bpy.context.view_layer.update()
    focus_dist = setup_dof(cam, focus_of(parts))
    bpy.context.view_layer.update()
    log("dof focus", round(focus_dist, 2), "m")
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
        log(engine_note)
        use_cycles(scene, preview)
        engine_used = "CYCLES_CPU"
        t_asm = render_to(scene, p_asm)
        ok, st = check_image(p_asm)
        log("CYCLES assembled", ok, st)
        if not ok:
            raise RuntimeError("渲染全黑或失败: %s" % (st,))

    for p in parts:
        p["ob"].location = Vector(p["off"])
    bpy.context.view_layer.update()
    fit_camera(scene, cam, [p["ob"] for p in parts], FIT_RECT, CAM_DIR)
    bpy.context.view_layer.update()
    focus_dist = setup_dof(cam, focus_of(parts))
    bpy.context.view_layer.update()
    t_exp = render_to(scene, p_exp)
    ok, st = check_image(p_exp)
    log("exploded", ok, round(t_exp, 1), st)
    if not ok:
        raise RuntimeError("爆炸图渲染失败: %s" % (st,))

    dots = []
    for i, p in enumerate(parts):
        pmn, pmx = bbox_of([p["ob"]])
        c = (pmn + pmx) / 2.0
        px, py, depth = project_px(scene, cam, c)
        _, py_top, _ = project_px(scene, cam, Vector((c.x, pmn.y, pmx.z)))
        _, py_bot, _ = project_px(scene, cam, Vector((c.x, pmx.y, pmn.z)))
        h = abs(py_bot - py_top)
        dots.append({"n": i + 1, "key": p["key"], "name": p["name"], "color": p["color"],
                     "x": round(px, 1), "y": round(py, 1),
                     "top": round(min(py_top, py_bot), 1), "r": round(max(h / 2.0, 6.0), 1)})
    a = project_px(scene, cam, Vector((ctr.x - 0.5, ctr.y, ctr.z)))
    b = project_px(scene, cam, Vector((ctr.x + 0.5, ctr.y, ctr.z)))
    px_per_m = abs(b[0] - a[0])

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

    try:
        import partparams as PP
    except Exception as e:  # 参数库缺失不阻断建模
        log("partparams missing", repr(e))
        PP = None
    pj = []
    for i, p in enumerate(parts):
        item = {"key": p["key"], "name": p["name"],
                "offset": [round(p["off"][0], 4), 0.0, 0.0],
                "color": p["color"],
                "note": p["note"]}
        if PP:
            item["params"] = PP.part_params(code, p["key"])
        pj.append(item)
    with open(os.path.join(out, "parts.json"), "w", encoding="utf-8") as f:
        json.dump(pj, f, ensure_ascii=False, indent=2)

    explode_total = max(o["offset"][0] for o in pj)
    model = {
        "code": code, "title": title, "title_en": title_en,
        "units": "m", "axis": "+X", "up": "+Z",
        "length_m": L, "diameter_m": round(D, 4), "parts_count": len(parts),
        "explode_ratio": EXPLODE_RATIO, "explode_gap_ratio": round(gap_ratio, 4),
        "explode_total_m": round(explode_total, 4),
        "explode_span_m": round(total_len + explode_total, 4),
        "engine": engine_used, "engine_note": engine_note,
        "render": {"exploded": "exploded.png", "assembled": "assembled.png",
                   "resolution": [RES_X, RES_Y],
                   "samples": 16 if preview else SAMPLES,
                   "color_depth": 16, "denoise": True,
                   "dof": {"fstop": 8.0, "focus_distance_m": round(focus_dist, 2),
                           "focus_target": body_part(parts)["key"]},
                   "metal_roughness_gain": ROUGH_GAIN,
                   "background": BG_HEX},
        "params": PP.model_params(code) if PP else [],
        "geometry": "procedural_bmesh_lathe", "blender": bpy.app.version_string,
        "render_seconds": {"assembled": round(t_asm, 1), "exploded": round(t_exp, 1)},
        "camera": {"direction": list(CAM_DIR), "lens_mm": 170.0,
                   "fit_rect": list(FIT_RECT), "mode": "perspective_near_ortho"},
    }
    with open(os.path.join(out, "model.json"), "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False, indent=2)

    anno = {
        "code": code, "title": title, "title_en": title_en,
        "spec": "%d PARTS · L=%.2f m · D=%.2f m" % (len(parts), L, D),
        "left_header": "部件清单 / PARTS INDEX",
        "right_header": "爆炸关系 / EXPLODE ORDER",
        "paragraph": [
            "沿弹体纵轴 +X 单轴逐级分离：自头锥起按装配顺序依次向 +X 平移，",
            "级间间隙按各部件轴向长度等比分配，保持原始相对位置不变。",
            "总爆炸位移 %.2f m = %.1f × 弹长；全展开跨距 %.2f m。" % (
                explode_total, EXPLODE_RATIO, total_len + explode_total),
        ],
        "dots": dots,
        "offsets": [{"n": i + 1, "key": p["key"], "v": pj[i]["offset"][0]} for i, p in enumerate(parts)],
        "kv": [["弹长", "%.2f m" % L], ["弹径", "%.2f m" % D], ["部件", "%d 组" % len(parts)],
               ["爆炸比", "%.1f × L" % EXPLODE_RATIO], ["总位移", "%.2f m" % explode_total]],
        "model_params": ([{"key": p["key"], "name": p["name"], "value": p["value"],
                           "unit": p.get("unit", ""), "text": PP.format_value(p),
                           "source_type": p.get("source_type")}
                          for p in PP.model_params(code)] if PP else []),
        "spec_card": ([{"name": p["name"], "text": p["card_text"]}
                       for p in PP.spec_rows(code, 6)] if PP else []),
        "dim": {"total_offset": round(explode_total, 3),
                "label": "轴向爆炸位移 %.2f m  =  %.1f × 弹长 %.2f m" % (explode_total, EXPLODE_RATIO, L),
                "span": round(total_len + explode_total, 3)},
        "scale": {"px_per_m": round(px_per_m, 2), "len_m": 1.0},
        "footer": "天穹谋断 · 破甲 / 程序化几何 Blender %s · %s · %dx%d" % (
            bpy.app.version_string,
            "EEVEE Next" if engine_used.startswith("BLENDER") else "Cycles CPU", RES_X, RES_Y),
    }
    with open(os.path.join(out, "anno.json"), "w", encoding="utf-8") as f:
        json.dump(anno, f, ensure_ascii=False, indent=2)

    log("done %s in %.1fs" % (code, time.time() - t_start))

    if not skip_annotate:
        proj = os.path.dirname(BASE)
        py = os.path.join(proj, ".venv", "Scripts", "python.exe")
        if not os.path.exists(py):
            py = sys.executable
        ann = os.path.join(HERE, "annotate.py")
        r = subprocess.run([py, ann, "--model-dir", out], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        log("annotate rc", r.returncode)
        if r.stdout.strip():
            log(r.stdout.strip()[-1500:])
        if r.returncode != 0:
            log("ANNOTATE FAILED", r.stderr[-1500:])
    return 0
