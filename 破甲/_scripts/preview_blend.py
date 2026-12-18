import bpy, os, math
from mathutils import Vector
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
print('meshes', len(objs), [o.name for o in objs][:8])
tot = sum(len(o.data.polygons) for o in objs)
print('total polys', tot)
# 包围盒
mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
for o in objs:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector((min(mn.x, w.x), min(mn.y, w.y), min(mn.z, w.z)))
        mx = Vector((max(mx.x, w.x), max(mx.y, w.y), max(mx.z, w.z)))
size = mx - mn
print('bbox', [round(v, 2) for v in size])
center = (mn + mx) / 2
sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x, sc.render.resolution_y = 1600, 900
sc.world = bpy.data.worlds.new('W'); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.03, 0.035, 0.045, 1); bg.inputs[1].default_value = 1.2
cam_data = bpy.data.cameras.new('c'); cam_data.lens = 70
cam = bpy.data.objects.new('c', cam_data)
d = max(size) * 1.6
cam.location = center + Vector((-d * 0.55, -d * 0.75, d * 0.35))
cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(cam); sc.camera = cam
lt = bpy.data.lights.new('k', 'AREA'); lt.energy = 3000; lt.size = max(size)
lo = bpy.data.objects.new('k', lt); lo.location = center + Vector((d, -d, d))
lo.rotation_euler = (center - lo.location).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(lo)
out = r'D:\work\天穹谋断\破甲\_models_src\oga\f15_preview.png'
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('OK', out)
