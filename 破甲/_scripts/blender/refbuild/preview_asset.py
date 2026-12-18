import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
src, out = argv[0], argv[1]

if src.lower().endswith('.blend'):
    pass
elif src.lower().endswith('.fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
elif src.lower().endswith('.obj'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=src)

sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
tris = sum(len(o.data.polygons) for o in objs)
mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector((min(mn.x, w.x), min(mn.y, w.y), min(mn.z, w.z)))
        mx = Vector((max(mx.x, w.x), max(mx.y, w.y), max(mx.z, w.z)))
size = mx - mn
center = (mn + mx) / 2
print('PREVIEW', os.path.basename(src), 'meshes', len(objs), 'polys', tris, 'size', [round(v,2) for v in size])

sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x, sc.render.resolution_y = 900, 560
sc.world = bpy.data.worlds.new('W'); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.05, 0.06, 0.08, 1); bg.inputs[1].default_value = 1.2
cd = bpy.data.cameras.new('c'); cd.lens = 60; cd.clip_start = 0.01; cd.clip_end = 1e6
cam = bpy.data.objects.new('c', cd)
L = max(size)
cam.location = center + Vector((-L*0.9, -L*1.3, L*0.6))
cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(cam); sc.camera = cam
lt = bpy.data.lights.new('k', 'AREA'); lt.energy = 4000; lt.size = L*1.5
lo = bpy.data.objects.new('k', lt); lo.location = center + Vector((L, -L, L*1.2))
lo.rotation_euler = (center - lo.location).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(lo)
lt2 = bpy.data.lights.new('f', 'AREA'); lt2.energy = 1500; lt2.size = L*2
lo2 = bpy.data.objects.new('f', lt2); lo2.location = center + Vector((-L, -L*0.4, L*0.3))
lo2.rotation_euler = (center - lo2.location).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(lo2)
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('OK', out)
