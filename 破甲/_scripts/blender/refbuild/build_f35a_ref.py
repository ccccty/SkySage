# -*- coding: utf-8 -*-
"""F-35A 参考图驱动重建：按 measure.json 的俯视/侧视截面放样机身与翼面。"""
import bpy, bmesh, json, math, os
from mathutils import Vector

REF = r'D:\work\天穹谋断\破甲\_ref\f35a\measure.json'
OUT = r'D:\work\天穹谋断\破甲\模型_装备\f35a_ref'
os.makedirs(OUT, exist_ok=True)
M = json.load(open(REF, encoding='utf-8'))
TOP = M['top']['sections']
SIDE = M['side']['sections']
L = M['actual']['length_m']          # 15.7
SPAN = M['actual']['wingspan_m']     # 10.7
HGT = M['actual']['height_m']        # 4.38

def s_at(sections, t):
    for s in sections:
        if abs(s['t'] - t) < 1e-6:
            return s
    return min(sections, key=lambda s: abs(s['t'] - t))

# ---------- 清场 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)

def mat(name, color, metallic=0.85, rough=0.32):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = rough
    return m

M_BODY = mat('M_body', (0.42, 0.45, 0.49), 0.9, 0.30)
M_WING = mat('M_wing', (0.38, 0.41, 0.45), 0.9, 0.34)
M_GLASS = mat('M_glass', (0.12, 0.16, 0.22), 0.2, 0.08)
M_DARK = mat('M_dark', (0.10, 0.11, 0.13), 0.65, 0.40)

# ---------- 机身放样 ----------
NS = 41
def body_section(t):
    s = s_at(SIDE, t)
    o = s_at(TOP, t)
    # 侧视高度：y0..y1 是归一化（按侧视 bbox 高），换算到实际高度比例
    h_frac = max(0.02, (s['y1'] - s['y0']))
    # 俯视宽度：chord 是整机包络（含翼），机身取其一截
    w_frac = max(0.02, o['chord'])
    body_w = SPAN * (0.10 + 0.22 * min(1.0, w_frac / 0.9))   # 机身宽度经验收窄
    body_h = HGT * (0.18 + 0.42 * min(1.0, h_frac))
    return max(0.05, body_w), max(0.05, body_h)

bm = bmesh.new()
rings = []
for i in range(NS):
    t = i / (NS - 1)
    x = -L * 0.5 + L * t
    w, h = body_section(t)
    ring = []
    N = 16
    for k in range(N):
        a = 2 * math.pi * k / N
        # 超椭圆（n=2.6）让截面更接近隐身机的棱线截面
        cx = math.copysign(abs(math.cos(a)) ** (2 / 2.6), math.cos(a)) * (w / 2)
        cz = math.copysign(abs(math.sin(a)) ** (2 / 2.6), math.sin(a)) * (h / 2)
        ring.append(bm.verts.new((x, cx, cz)))
    rings.append(ring)
bm.verts.ensure_lookup_table()
for i in range(NS - 1):
    for k in range(16):
        k2 = (k + 1) % 16
        bm.faces.new((rings[i][k], rings[i][k2], rings[i+1][k2], rings[i+1][k]))
# 机头收尖
bm.faces.new(list(reversed(rings[0])))
bm.faces.new(rings[-1])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new('f35_body')
bm.to_mesh(me); bm.free()
body = bpy.data.objects.new('body', me)
body.data.materials.append(M_BODY)
bpy.context.collection.objects.link(body)

# ---------- 主翼（梯形，按俯视包络） ----------
def wing(name, t0, t1, y_out_root, y_out_tip, sweep_back_m, thick, mat_, z=0.0):
    bm = bmesh.new()
    x0 = -L * 0.5 + L * t0
    x1 = -L * 0.5 + L * t1
    pts_root = [(x0, y_out_root, z), (x1, y_out_root, z)]
    pts_tip = [(x0 - sweep_back_m, y_out_tip, z + 0.05), (x1 - sweep_back_m, y_out_tip, z + 0.05)]
    vs = []
    for (x, y, zz) in pts_root + pts_tip:
        vs.append(bm.verts.new((x, y, zz)))
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    verts = [v for v in r['geom'] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts, vec=(0, 0, -thick))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me2 = bpy.data.meshes.new(name)
    bm.to_mesh(me2); bm.free()
    o = bpy.data.objects.new(name, me2)
    o.data.materials.append(mat_)
    bpy.context.collection.objects.link(o)
    return o

GRIP = 1.4   # 半宽机身 1.4 m
wing('wing_r', 0.30, 0.62, GRIP, SPAN / 2, 3.6, 0.14, M_WING)
wing('wing_l', 0.30, 0.62, -GRIP, -SPAN / 2, 3.6, 0.14, M_WING)
wing('tail_r', 0.78, 0.88, 1.0, 2.9, 0.9, 0.09, M_WING)
wing('tail_l', 0.78, 0.88, -1.0, -2.9, 0.9, 0.09, M_WING)

# 垂尾
bmv = bmesh.new()
x0 = -L * 0.5 + L * 0.72
vs = [bmv.verts.new(p) for p in [(x0, 0.55, 0.4), (x0 + 2.6, 0.55, 0.4), (x0 + 3.0, 0.55, 2.1), (x0 + 2.2, 0.55, 2.1)]]
f = bmv.faces.new(vs)
r = bmesh.ops.extrude_face_region(bmv, geom=[f])
verts = [v for v in r['geom'] if isinstance(v, bmesh.types.BMVert)]
bmesh.ops.translate(bmv, verts=verts, vec=(0, -0.14, 0))
bmesh.ops.recalc_face_normals(bmv, faces=bmv.faces)
mev = bpy.data.meshes.new('fin')
bmv.to_mesh(mev); bmv.free()
fin = bpy.data.objects.new('fin', mev)
fin.data.materials.append(M_WING)
bpy.context.collection.objects.link(fin)

# ---------- 座舱盖 ----------
bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1.0,
                                    location=(-L * 0.30, 0, 0.85))
canopy = bpy.context.object
canopy.name = 'canopy'
canopy.scale = (2.1, 0.72, 0.55)
canopy.data.materials.append(M_GLASS)

# ---------- 喷管 ----------
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.62, radius2=0.52, depth=1.1,
                                location=(L * 0.5 - 0.5, 0, 0.05), rotation=(0, math.radians(90), 0))
noz = bpy.context.object
noz.name = 'nozzle'
noz.data.materials.append(M_DARK)

# ---------- 相机 + 渲染（侧视与 3/4） ----------
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 2400
scene.render.resolution_y = 1200
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new('W')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.025, 0.035, 1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value = 1.2

for name, loc, look in [('cam_side', (0, -34, 1.2), (0, 0, 0.9)),
                        ('cam_iso', (-16, -26, 12), (0, 0, 0.6))]:
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = 85
    cam = bpy.data.objects.new(name, cam_data)
    cam.location = loc
    d = Vector(look) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(cam)
    if name == 'cam_side':
        scene.camera = cam

key = bpy.data.lights.new('key', 'AREA'); key.energy = 4000; key.size = 12
ko = bpy.data.objects.new('key', key); ko.location = (12, -16, 18)
ko.rotation_euler = (math.radians(35), 0, math.radians(35))
bpy.context.collection.objects.link(ko)
fill = bpy.data.lights.new('fill', 'AREA'); fill.energy = 1200; fill.size = 20
fo = bpy.data.objects.new('fill', fill); fo.location = (-14, -10, 6)
bpy.context.collection.objects.link(fo)

def render(path, cam_name):
    scene.camera = bpy.data.objects[cam_name]
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)

render(os.path.join(OUT, 'side.png'), 'cam_side')
render(os.path.join(OUT, 'iso.png'), 'cam_iso')

# ---------- 导出 GLB ----------
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, 'model.glb'), export_format='GLB',
                          use_selection=True, export_apply=True)
print('DONE', OUT)
