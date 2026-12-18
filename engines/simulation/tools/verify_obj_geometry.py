"""Audit the OBJ library and the geometry actually selected by scene recipes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asset_scan import min_area_rect
from simkit import mesh, optical, scene, scenegen, studio

MIN_IOU = 0.90
MAX_DIM_ERROR = 0.05
PIXELS = 176
VIEWS = {"XY": (0, 1), "XZ": (0, 2), "YZ": (1, 2)}
TEXTURE_KEYS = {"map_Kd", "map_Pr", "map_Pm", "map_Bump", "bump", "norm"}
ISSUE_TEXT = {
    "near_planar_geometry": "网格近乎平面",
    "declared_bounds_include_discarded_geometry": "源包围盒含未保留几何",
    "undefined_obj_materials": "存在未定义材质",
    "missing_mtl_textures": "源 MTL 引用缺失贴图",
    "footprint_oblique_to_xy_axes": "水平轮廓主轴偏离坐标轴，需复核朝向",
    "catalog_dimensions_disagree": "网格尺寸与目录记录不一致",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def name_of(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


def inventory():
    models = {p.resolve(): {} for p in (ROOT / "assets").rglob("*")
              if p.is_file() and p.suffix.lower() == ".obj"}
    errors = []

    def add(path, cfg):
        base = Path(cfg.get("_base_dir") or path.parent)
        for obj in cfg.get("objects", []):
            if "model" not in obj:
                continue
            src = (base / obj["model"]).resolve()
            if src.suffix.lower() != ".obj" and obj.get("shape") != "obj":
                continue
            spec = {k: v for k, v in obj.items() if k in (
                "shape", "height", "scale", "decimate", "mat", "subsurf",
                "import_materials", "optical_material_source", "material_map")}
            spec["model"] = str(src)
            key = json.dumps(spec, sort_keys=True, ensure_ascii=False)
            bucket = models.setdefault(src, {})
            case = bucket.setdefault(key, dict(spec=spec, refs=[]))
            case["refs"].append({"config": name_of(path), "object": obj.get("name", "")})

    paths = sorted((ROOT / "scenes").glob("*.json"))
    recipes = sorted((ROOT / "configs" / "recipes").glob("*.json"))
    for files, load in ((paths, scene.load_config),
                        (recipes, lambda p: studio._abs_models(scenegen.build_scene(read_json(p))))):
        for path in files:
            try:
                add(path, load(path))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(dict(config=name_of(path), error=str(exc)))
    return models, len(paths), len(recipes), errors


def used_bbox(model):
    v = model.v[np.unique(model.f)]
    return v.min(axis=0), v.max(axis=0)


def source_reference(raw, scale, height):
    """Apply the authored dimensions directly to the original OBJ vertices."""
    v = raw.v * scale
    lo, hi = v.min(axis=0), v.max(axis=0)
    if height is not None:
        if hi[2] <= lo[2]:
            raise ValueError("cannot normalise the height of a flat OBJ")
        v *= height / (hi[2] - lo[2])
        lo, hi = v.min(axis=0), v.max(axis=0)
    origin = (lo + hi) / 2.0
    origin[2] = lo[2]
    return mesh.clean_faces(raw.with_geometry(verts=v - origin))


def silhouette(model, axes, center, scale):
    xy = (model.v[:, axes] - center) * scale
    xy[:, 1] *= -1
    xy = np.rint(xy + (PIXELS - 1) * 0.5).astype(np.int32)
    pairs = xy[model.f].reshape(-1, 6).tolist()
    im = Image.new("1", (PIXELS, PIXELS))
    draw = ImageDraw.Draw(im)
    for triangle in pairs:
        draw.polygon(triangle, fill=1)
    return np.asarray(im, dtype=bool)


def compare(reference, prepared):
    lo, hi = used_bbox(reference)
    plo, phi = used_bbox(prepared)
    dims = hi - lo
    longest = float(max(dims))
    dim_error = np.abs((phi - plo) - dims) / np.maximum(dims, 0.01 * longest)
    scale = 0.80 * PIXELS / longest
    identical = np.array_equal(reference.f, prepared.f) and np.array_equal(reference.v, prepared.v)
    overlap, strips = {}, []
    for label, axes in VIEWS.items():
        center = ((lo + hi) / 2.0)[list(axes)]
        ref = silhouette(reference, axes, center, scale)
        sim = ref if identical else silhouette(prepared, axes, center, scale)
        overlap[label] = float((ref & sim).sum() / max((ref | sim).sum(), 1))
        overlay = np.full((*ref.shape, 3), 244, np.uint8)
        overlay[ref] = [39, 121, 194]
        overlay[sim] = [222, 112, 44]
        overlay[ref & sim] = [42, 52, 63]
        strips.append(overlay)
    return overlap, dim_error.tolist(), Image.fromarray(np.hstack(strips))


def catalog_dimensions():
    table = {}
    for entry in read_json(ROOT / "assets" / "models" / "catalog.json"):
        table[entry["file"]] = dict(kind="model_catalog", dims_m=entry["dims_m"])
    for entry in read_json(ROOT / "assets" / "aviation" / "geometry.json"):
        key = "assets/aviation/" + entry["role"] + ".obj"
        table[key] = dict(kind="aviation_geometry", dims_m=entry["dimensions_m"],
                          forward_axis=entry.get("forward_axis"))
    return table


def audit_model(path, cases, catalog):
    key = name_of(path)
    raw = mesh.load_obj(path)
    if not np.isfinite(raw.v).all():
        raise ValueError("OBJ contains non-finite vertices")
    clean = source_reference(raw, np.ones(3), None)
    used = clean.v[np.unique(clean.f)]
    dims = np.ptp(used, axis=0)
    if max(dims) <= 0.0:
        raise ValueError("OBJ has zero extent")
    orphan_change = np.max(np.abs(np.ptp(raw.v, axis=0) - dims)) / max(dims)
    missing_mat = sorted(set(raw.face_source_material) - set(raw.source_materials) - {""})
    missing_textures = sorted({Path(v).name for mat in raw.source_materials.values()
                               for k, v in mat.items() if k in TEXTURE_KEYS and not Path(v).is_file()})
    rect = min_area_rect([tuple(p) for p in used[:, :2]])
    oblique = abs((rect[2] + 45.0) % 90.0 - 45.0) if rect is not None else None
    issues = []
    if min(dims) <= 0.001 * max(dims):
        issues.append("near_planar_geometry")
    if orphan_change > 0.01:
        issues.append("declared_bounds_include_discarded_geometry")
    if missing_mat:
        issues.append("undefined_obj_materials")
    if missing_textures:
        issues.append("missing_mtl_textures")
    if oblique is not None and oblique > 5.0:
        issues.append("footprint_oblique_to_xy_axes")
    reference = catalog.get(key)
    if reference:
        reference = dict(reference)
        # The aviation records use length/span ordering, while OBJ import is XYZ.
        expected = np.sort(reference["dims_m"])
        delta = np.abs(np.sort(dims) - expected)
        reference["max_relative_extent_error"] = float(max(delta / np.maximum(expected, 0.001)))
        if (delta > np.maximum(0.01, MAX_DIM_ERROR * expected)).any():
            issues.append("catalog_dimensions_disagree")
    row = dict(model=key, source_faces=len(raw.f), source_vertices=len(raw.v),
               cleaned_faces=len(clean.f), cleanup=clean.cleanup_report,
               source_bounds_xyz=np.ptp(raw.v, axis=0).tolist(), used_bounds_xyz=dims.tolist(),
               footprint_axis_offset_deg=oblique, missing_materials=missing_mat,
               missing_textures=missing_textures, documented_dimensions=reference,
               issues=issues, cases=[])
    thumbs, worst = None, float("inf")
    baselines = {((1.0, 1.0, 1.0), None): clean}
    for case in cases:
        spec = case["spec"]
        result = dict(case)
        row["cases"].append(result)
        try:
            scale = np.broadcast_to(np.asarray(spec.get("scale", 1.0), float), (3,))
            height = float(spec["height"]) if "height" in spec else None
            if (not np.isfinite(scale).all() or (scale <= 0).any()
                    or (height is not None and (not np.isfinite(height) or height <= 0))):
                raise ValueError("scale and height must be finite and positive")
            transform = (tuple(scale), height)
            if transform not in baselines:
                baselines[transform] = source_reference(raw, scale, height)
            baseline = baselines[transform]
            prepared, lo, hi = scene.prepare_mesh(spec, str(ROOT))
            ious, dim_error, thumb = compare(baseline, prepared)
            small = min(ious.values())
            nonuniform = float(scale.max() / scale.min())
            deformed = small < MIN_IOU or max(dim_error) > MAX_DIM_ERROR
            result.update(rendered_faces=len(prepared.f), size_xyz_m=(hi - lo).tolist(),
                          cleanup=prepared.cleanup_report, silhouette_iou=ious,
                          relative_extent_error_xyz=dim_error, scale_ratio=nonuniform,
                          distortion=deformed, prescribed_nonuniform_scale=nonuniform > 1.001)
            if small < worst:
                thumbs, worst = thumb, small
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result["error"] = str(exc)
    return row, thumbs


def write_sheet(output, views):
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    font = ImageFont.truetype(str(font_path), 15) if font_path.is_file() else ImageFont.load_default()
    gap, row_h, cols = 8, 116, 3
    strip_w = 270
    img = Image.new("RGB", (cols * (strip_w + gap) + gap,
                            ((len(views) + cols - 1) // cols) * row_h + 36), "white")
    draw = ImageDraw.Draw(img)
    draw.text((gap, gap), "XY / XZ / YZ   ·   灰：重合   蓝：原件   橙：仿真", font=font, fill="#202c39")
    for i, (caption, thumb) in enumerate(views):
        x, y = gap + (i % cols) * (strip_w + gap), 36 + (i // cols) * row_h
        draw.text((x + 4, y), caption, font=font, fill="#202c39")
        img.paste(thumb.resize((strip_w, strip_w // 3), Image.Resampling.BOX), (x, y + 21))
    img.save(output)


def write_summary(output, report):
    summary = report["summary"]
    lines = ["OBJ 仿真几何核验", "",
             f"模型 {summary['models']} 个，场景 {summary['scenes']} 份，配方 {summary['recipes']} 份。",
             f"几何比较 {summary['variants']} 组，Blender/物理网格一致 {summary['blender_passed']} 组。",
             "失真筛查使用三视图轮廓 IoU ≥ 0.90 和各轴有效尺寸变化 ≤ 5%。",
             "轮廓比较以带相同场景比例的未减面网格为基准。非等比缩放单列。",
             "目录尺寸只证明与本地资产记录一致。实物尺寸、轴向定义及实测材质需要对应证据。",
             "", "模型明细（数值为 OBJ 原始 X × Y × Z 尺寸）", ""]
    for row in report["models"]:
        if "error" in row:
            lines.append(f"{row['model']}   错误 {row['error']}")
            continue
        dims = " × ".join(f"{v:.4g}" for v in row["used_bounds_xyz"])
        issues = [ISSUE_TEXT[i] for i in row["issues"]]
        if any(c.get("distortion") for c in row["cases"]):
            worst = min(min(c["silhouette_iou"].values()) for c in row["cases"] if c.get("distortion"))
            issues.append(f"场景减面后轮廓或尺寸超阈值，最低 IoU {worst:.3f}")
        if any(c.get("prescribed_nonuniform_scale") for c in row["cases"]):
            issues.append("场景显式非等比缩放")
        if any(c.get("error") or c.get("blender", {}).get("error") for c in row["cases"]):
            issues.append("导入或构建错误")
        lines.append(f"{row['model']}   {dims}   " + ("，".join(issues) or "当前检查通过"))
    if report["config_errors"]:
        lines += ["", "配置读取错误"] + [str(v) for v in report["config_errors"]]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-blender", action="store_true")
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    models, n_scenes, n_recipes, errors = inventory()
    catalog = catalog_dimensions()
    report = dict(models=[], config_errors=errors)
    probe_jobs, views = [], []
    for path, bucket in sorted(models.items()):
        raw_case = dict(spec=dict(shape="obj", model=str(path)), refs=[])
        cases = [raw_case, *bucket.values()]
        print(name_of(path), len(cases), flush=True)
        try:
            row, thumb = audit_model(path, cases, catalog)
            for i, case in enumerate(row["cases"]):
                if "error" not in case:
                    probe_jobs.append(dict(id=[len(report["models"]), i], spec=case["spec"]))
            if thumb:
                views.append((path.stem, thumb))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            row = dict(model=name_of(path), error=str(exc))
        finally:
            scene._PREPARED_MESHES.clear()
        report["models"].append(row)

    blender = None if args.skip_blender else optical.find_blender()
    blender_rows = []
    if blender:
        task = output / "blender_jobs.json"
        result = output / "blender_result.json"
        task.write_text(json.dumps(probe_jobs, ensure_ascii=False), encoding="utf-8")
        try:
            subprocess.run([blender, "-b", "--factory-startup", "-noaudio", "-t", "2",
                            "--python-exit-code", "1", "-P",
                            str(ROOT / "tests" / "blender_obj_probe.py"), "--", str(task), str(result)],
                           cwd=ROOT, check=True)
            blender_rows = read_json(result)
            if {tuple(p["id"]) for p in blender_rows} != {tuple(p["id"]) for p in probe_jobs}:
                raise ValueError("Blender geometry probe report is incomplete")
        except (subprocess.CalledProcessError, OSError, ValueError) as exc:
            report["blender_error"] = str(exc)
            blender_rows = []
        for item in blender_rows:
            model_idx, case_idx = item.pop("id")
            report["models"][model_idx]["cases"][case_idx]["blender"] = item
    all_cases = [c for m in report["models"] for c in m.get("cases", [])]
    report["summary"] = dict(models=len(models), scenes=n_scenes, recipes=n_recipes,
                             variants=len(all_cases), blender_executed=bool(blender),
                             blender_passed=sum("error" not in p for p in blender_rows),
                             distortion_cases=sum(c.get("distortion", False) for c in all_cases),
                             nonuniform_cases=sum(c.get("prescribed_nonuniform_scale", False)
                                                  for c in all_cases),
                             errors=len(errors) + ("blender_error" in report)
                             + sum("error" in m for m in report["models"])
                             + sum("error" in c for c in all_cases)
                             + sum("error" in p for p in blender_rows))
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
                                       encoding="utf-8")
    write_summary(output / "summary.txt", report)
    if views:
        write_sheet(output / "silhouettes.png", views)
    print(json.dumps(report["summary"], ensure_ascii=False), flush=True)
    return int(bool(report["summary"]["errors"] or report["summary"]["distortion_cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
