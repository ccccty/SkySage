"""Run via verify_obj_geometry.py in Blender to compare production mesh ingestion."""
import json
import math
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TASK, RESULT = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:])
sys.path.insert(0, str(ROOT))
from simkit import scene

with TemporaryDirectory(dir=RESULT.parent) as tmp:
    manifest = Path(tmp) / "manifest.json"
    manifest.write_text('{"frames": []}', encoding="utf-8")
    sys.argv = [__file__, "--", str(ROOT / "scenes" / "demo_all.json"), tmp,
                str(manifest), str(ROOT)]
    renderer = runpy.run_path(str(ROOT / "blender" / "render_optical.py"))
add_mesh = renderer["add_mesh_object"]


def check(job):
    spec = dict(job["spec"], name="probe", pos=[11, -4, 8], rot=37.0, pitch=11.0, roll=-8.0)
    model, lo, hi = scene.prepare_mesh(spec, str(ROOT))
    world = scene.build_world(dict(objects=[spec], ground=dict(enabled=False), _base_dir=str(ROOT)))
    obj = add_mesh(spec["name"], model, spec.get("mat", "painted_metal"), spec["pos"], spec["rot"])
    data = obj.data
    try:
        if len(data.polygons) != len(world.faces) or len(data.vertices) != len(world.verts):
            raise ValueError("Blender changed the imported vertex or triangle count")
        faces = np.asarray([p.vertices[:] for p in data.polygons], dtype=np.int32)
        if not np.array_equal(faces, world.faces):
            raise ValueError("Blender triangle indices or winding differ from the physics mesh")
        obj.rotation_euler = tuple(math.radians(v) for v in (spec["roll"], -spec["pitch"], spec["rot"]))
        bpy.context.view_layer.update()
        coords = np.empty(len(data.vertices) * 3, np.float32)
        data.vertices.foreach_get("co", coords)
        matrix = np.array(obj.matrix_world, float)
        xyz = coords.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        error = float(np.max(np.linalg.norm(xyz - world.verts, axis=1)))
        if error > max(1e-5, float(np.linalg.norm(hi - lo)) * 1e-6):
            raise ValueError("Blender and physical world positions differ by %.6g m" % error)
        return dict(max_vertex_error_m=error, triangle_count=len(faces),
                    optical_subsurf=int(spec.get("subsurf") or 0))
    finally:
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(data)


rows = []
jobs = json.loads(TASK.read_text(encoding="utf-8"))
for i, job in enumerate(jobs, 1):
    try:
        rows.append(dict(id=job["id"], **check(job)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        rows.append(dict(id=job["id"], error=str(exc)))
    finally:
        scene._PREPARED_MESHES.clear()
    if i % 20 == 0 or i == len(jobs):
        print(f"Blender geometry {i}/{len(jobs)}", flush=True)
RESULT.write_text(json.dumps(rows, ensure_ascii=False, allow_nan=False), encoding="utf-8")
