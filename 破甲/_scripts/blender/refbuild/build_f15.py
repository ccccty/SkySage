import bpy, os, math
from mathutils import Vector

OUT = r'D:\work\天穹谋断\破甲\模型_装备\f15'
os.makedirs(OUT, exist_ok=True)

sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
# 合并为一个对象便于处理
bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
tank = bpy.context.object
tank.name = 'f15'

# 居中
mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
for c in tank.bound_box:
    w = tank.matrix_world @ Vector(c)
    mn = Vector((min(mn.x, w.x), min(mn.y, w.y), min(mn.z, w.z)))
    mx = Vector((max(mx.x, w.x), max(mx.y, w.y), max(mx.z, w.z)))
center = (mn + mx) / 2
size = mx - mn
tank.location -= center
print('size', [round(v,2) for v in size])

# 材质：中性金属灰，保留原有分区色
mat = bpy.data.materials.new('M_f15'); mat.use_nodes = True
b = mat.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.42, 0.45, 0.50, 1)
b.inputs['Metallic'].default_value = 0.55
b.inputs['Roughness'].default_value = 0.38
tank.data.materials.clear()
tank.data.materials.append(mat)
for p in tank.data.polygons:
    p.use_smooth = False

# 场景
sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x, sc.render.resolution_y = 3200, 1800
sc.world = bpy.data.worlds.new('W'); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.020, 0.026, 0.038, 1); bg.inputs[1].default_value = 1.0

L = max(size)
def cam(name, loc, look, lens=70):
    cd = bpy.data.cameras.new(name); cd.lens = lens
    c = bpy.data.objects.new(name, cd); c.location = Vector(loc)
    c.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(c); return c

c_iso = cam('c_iso', (-L*1.1, -L*1.5, L*0.7), (0, 0, 0), 70)
c_side = cam('c_side', (0, -L*2.2, 0), (0, 0, 0), 85)
c_top = cam('c_top', (0, 0, L*2.0), (0, 0, 0), 85)

for nm, e, sz, loc in (('key', 6000, L*1.4, (L*1.2, -L*1.4, L*1.6)),
                       ('fill', 1800, L*2, (-L*1.4, -L, L*0.4)),
                       ('rim', 3200, L*1, (-L*0.6, L*1.3, L*0.8))):
    lt = bpy.data.lights.new(nm, 'AREA'); lt.energy = e; lt.size = sz
    lo = bpy.data.objects.new(nm, lt); lo.location = loc
    lo.rotation_euler = (Vector((0,0,0)) - Vector(loc)).to_track_quat('-Z','Y').to_euler()
    sc.collection.objects.link(lo)

def render(path, c):
    sc.camera = c; sc.render.filepath = path
    bpy.ops.render.render(write_still=True)

render(os.path.join(OUT, 'iso.png'), c_iso)
render(os.path.join(OUT, 'side.png'), c_side)
render(os.path.join(OUT, 'top.png'), c_top)
# 爆炸图沿用 iso（低模无部件分离）
render(os.path.join(OUT, 'exploded.png'), c_iso)
render(os.path.join(OUT, 'assembled.png'), c_iso)

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, 'model.glb'), export_format='GLB',
                          use_selection=True, export_apply=True)
print('DONE f15')
