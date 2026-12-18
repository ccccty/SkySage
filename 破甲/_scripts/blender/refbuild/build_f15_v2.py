import bpy, os, math
from mathutils import Vector

OUT = r'D:\work\天穹谋断\破甲\模型_装备\f15'
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
obj = bpy.context.object
obj.name = 'f15'

mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
for c in obj.bound_box:
    w = obj.matrix_world @ Vector(c)
    mn = Vector((min(mn.x, w.x), min(mn.y, w.y), min(mn.z, w.z)))
    mx = Vector((max(mx.x, w.x), max(mx.y, w.y), max(mx.z, w.z)))
center = (mn + mx) / 2
size = mx - mn
obj.location -= center

# 单金属灰材质（不透明、无贴图）
mat = bpy.data.materials.new('M_metal')
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial')
bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
bsdf.inputs['Base Color'].default_value = (0.56, 0.59, 0.64, 1)
bsdf.inputs['Metallic'].default_value = 0.28
bsdf.inputs['Roughness'].default_value = 0.46
nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
obj.data.materials.clear()
obj.data.materials.append(mat)
for p in obj.data.polygons:
    p.use_smooth = True

sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.film_transparent = False
sc.render.resolution_x, sc.render.resolution_y = 3200, 1800
sc.render.resolution_percentage = 100
sc.world = bpy.data.worlds.new('W2'); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.10, 0.12, 0.16, 1); bg.inputs[1].default_value = 1.8

L = max(size)
def cam(name, loc, lens=70):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start = 0.01; cd.clip_end = 1e6
    c = bpy.data.objects.new(name, cd); c.location = Vector(loc)
    c.rotation_euler = (Vector((0,0,0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(c); return c

c_iso = cam('c_iso', (-L*0.75, -L*1.15, L*0.42), 72)
c_side = cam('c_side', (0, -L*2.0, 0), 85)
c_top = cam('c_top', (0, 0, L*1.9), 85)

for nm, e, sz, loc in (('key', 9000, L*1.2, (L*1.1, -L*1.2, L*1.4)),
                       ('fill', 2600, L*1.8, (-L*1.3, -L*0.9, L*0.35)),
                       ('rim', 4200, L*0.9, (-L*0.5, L*1.2, L*0.7))):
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
render(os.path.join(OUT, 'exploded.png'), c_iso)
render(os.path.join(OUT, 'assembled.png'), c_iso)

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, 'model.glb'), export_format='GLB',
                          use_selection=True, export_apply=True)
print('DONE f15 v2')
