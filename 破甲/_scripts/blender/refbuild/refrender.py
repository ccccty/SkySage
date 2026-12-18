# -*- coding: utf-8 -*-
"""refrender.py — 与参考图同视角的正交渲染（侧视 / 俯视），用于轮廓对比

side: 相机在 +Y 侧看向 -Y，画面上 +X 在左（与三视图"机头朝左"一致），上为 +Z
top : 相机在 +Z 上方看向 -Z，画面上 +X 朝上（与俯视图"机头朝上"一致）
"""
import os
import bpy
from mathutils import Vector
from math import radians

import missilelib as ML
from missilelib import bbox_of, log


def _silhouette_mats():
    return None


def ortho_render(scene, out_path, axis, aspect, res_w=1600, pad=1.06):
    """axis='side'|'top'；aspect=宽/高（取参考图裁切框的宽高比）"""
    objs = [o for o in scene.objects if o.type == "MESH"]
    mn, mx = bbox_of(objs)
    ctr = (mn + mx) / 2.0
    size = mx - mn
    cam = scene.camera
    cd = cam.data
    cd.type = "ORTHO"
    cd.dof.use_dof = False
    cd.clip_start = 0.01
    cd.clip_end = 200000.0

    if axis == "side":                     # 水平 = X（全长），垂直 = Z
        hext, vext = max(size.x, 1e-3), max(size.z, 1e-3)
        cam.location = Vector((ctr.x, ctr.y - max(size.length, 1.0) * 6.0, ctr.z))
        cam.rotation_euler = (radians(90), 0.0, 0.0)      # 看向 +Y，画面右 = +X（机头在左）
        h_axis, v_axis = "X", "Z"
    elif axis == "top_h":                  # 舰船平面图：水平 = X（舰长，舰首朝右），垂直 = Y
        hext, vext = max(size.x, 1e-3), max(size.y, 1e-3)
        cam.location = Vector((ctr.x, ctr.y, ctr.z + max(size.length, 1.0) * 6.0))
        cam.rotation_euler = (0.0, 0.0, 0.0)
        h_axis, v_axis = "X", "Y"
    else:                                  # 水平 = Y（展宽），垂直 = X（全长）
        hext, vext = max(size.y, 1e-3), max(size.x, 1e-3)
        cam.location = Vector((ctr.x, ctr.y, ctr.z + max(size.length, 1.0) * 6.0))
        cam.rotation_euler = (0.0, 0.0, radians(90))      # 画面向上 = -X（机头朝上）
        h_axis, v_axis = "Y", "X"

    res_h = max(int(round(res_w / max(aspect, 1e-3))), 120)
    scene.render.resolution_x = res_w
    scene.render.resolution_y = res_h
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    scale_h = hext * pad
    scale_v = vext * pad
    # ortho_scale 作用于较长的一边
    if res_w >= res_h:
        cd.sensor_fit = "HORIZONTAL"
        cd.ortho_scale = max(scale_h, scale_v * res_w / res_h)
    else:
        cd.sensor_fit = "VERTICAL"
        cd.ortho_scale = max(scale_v, scale_h * res_h / res_w)
    bpy.context.view_layer.update()

    # 正交渲染不需要景深/大光圈
    scene.render.filepath = out_path
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    t = ML.render_to(scene, out_path)
    log("ortho %s" % axis, round(t, 1), os.path.basename(out_path),
        "ext", round(hext, 2), round(vext, 2), "ortho", round(cd.ortho_scale, 2))
    return out_path