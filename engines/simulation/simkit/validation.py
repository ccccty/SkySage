"""Cheap, deterministic motion preflight before invoking any renderer."""
import numpy as np

from . import interference, lidar, plan, radar, sar


def inspect(cfg, n_frames=10, sensors=()):
    errors, warnings, tracks = [], [], []
    disturbances = interference.validate(cfg.get("interference"))
    dt = float((cfg.get("frames") or {}).get("dt", 0.2))
    if not np.isfinite(dt) or dt <= 0 or n_frames < 1:
        raise ValueError("motion validation needs positive dt and frame count")
    configured = cfg.get("sensors") or {}
    for sensor in sensors:
        key = "ir_camera" if sensor == "ir" else sensor
        if key not in configured:
            errors.append("requested sensor is not configured: " + sensor)
            continue
        try:
            if sensor == "lidar":
                lidar.configure(configured[key])
            elif sensor == "radar":
                radar.range_gate(configured[key])
            elif sensor == "sar":
                if not configured[key]:
                    raise ValueError("requested sensor is not configured: sar")
                sar.configure(cfg)
        except ValueError as exc:
            errors.append(str(exc))
    fpc = plan.frames_per_clip(cfg, n_frames)
    for clip in range((n_frames+fpc-1)//fpc):
        cp = plan.ClipPlan(cfg, clip, fpc, dt, cfg.get("seed", 0))
        # Inspect the full nominal clip even when rendering only a short prefix.
        times = np.linspace(0, (fpc-1)*dt, max(161, min(fpc*4, 2001)))
        for obj in cfg["objects"] + [dict(name="observer", kinematics=cp.spec.get("observer_kinematics", {}))]:
            name = obj["name"]
            observer = name == "observer" and obj not in cfg["objects"]
            state = (lambda t: (np.asarray(cp.camera(t)[0]), cp.camera_velocity(t))) if observer else (
                lambda t: cp.object_state(obj, t)[:2])
            h = 1e-3
            p = np.array([state(t)[0] for t in times])
            v = np.array([state(t)[1] for t in times])
            derivative = np.array([(state(t+h)[0]-state(t-h)[0])/(2*h) for t in times])
            a = np.array([(state(t+h)[1]-state(t-h)[1])/(2*h) for t in times])
            speed = np.linalg.norm(v, axis=1)
            acceleration = np.linalg.norm(a, axis=1)
            mismatch = float(np.max(np.linalg.norm(v-derivative, axis=1)))
            prefix = "clip %d %s: " % (clip, name)
            if not all(np.isfinite(x).all() for x in (p, v, a)):
                errors.append(prefix+"non-finite motion state")
            if mismatch > 0.05:
                errors.append(prefix+"velocity disagrees with position derivative by %.3f m/s" % mismatch)
            bounds = obj.get("kinematics") or {}
            metrics = dict(max_speed_mps=float(speed.max()), min_speed_mps=float(speed.min()),
                           max_accel_mps2=float(acceleration.max()),
                           max_climb_mps=float(np.abs(v[:, 2]).max()), min_altitude_m=float(p[:, 2].min()))
            if not observer:
                metrics["max_bank_deg"] = max(abs(cp.object_attitude(obj, t)[1]) for t in times)
                if obj.get("motion_type") == "ground" and cp.ground_z is not None:
                    if np.max(np.abs(p[:, 2]-cp.ground_z)) > 1e-6:
                        errors.append(prefix+"ground target leaves the surface")
            for key, limit in bounds.items():
                if key not in metrics:
                    errors.append(prefix+"unknown kinematic limit " + key)
                elif (metrics[key] < float(limit)-1e-6 if key.startswith("min_") else metrics[key] > float(limit)+1e-6):
                    errors.append(prefix+"%s = %.3f violates %.3f" % (key, metrics[key], limit))
            tracks.append(dict(clip=clip, name=name, **metrics, derivative_error_mps=mismatch))
        if cp.mode == "platform":
            wanted, actual = cp.path.speed_cfg, cp.path.speed_track
            if abs(actual-wanted) > max(1, 0.2*wanted):
                warnings.append("clip %d: standoff solve changes platform speed %.2f -> %.2f m/s" % (clip, wanted, actual))
            if cp.path.standoff_cfg is not None and abs(cp.path.standoff_actual-cp.path.standoff_cfg) > 1:
                warnings.append("clip %d: end standoff constraint is not met" % clip)
    if n_frames > fpc:
        warnings.append("clip boundaries start independent sequences; do not track across them")
    # A motion preflight is not an acceptance verdict. Reporting passed=True here
    # let a run that died during generation leave a validation.json that still
    # read passed=True (actually observed in out/validation: stage="preflight",
    # passed=True, and images/ and labels/ both empty). Preflight reports
    # motion_ok; only artifacts() decides "passed".
    return dict(motion_ok=not errors, passed=False, errors=errors, warnings=warnings,
                interference=dict(enabled=disturbances["enabled"], events=len(disturbances["events"]), domain="image_codes"),
                frames_to_render=n_frames, nominal_frames_per_clip=fpc,
                checks_cover="full nominal clip, including analytic derivative consistency",
                tracks=tracks)


def _check_radar_gate(root, label):
    waveform = label.get("waveform") or {}
    axes = label.get("axes") or {}
    if not waveform or not axes:
        return False  # legacy dataset without native range metadata
    gate = radar.range_gate(waveform)
    exported = label.get("range_gate")
    limit = label.get("range_window_m")
    if (limit is not None and not np.isclose(limit, gate["max_m"])) or (
            exported is not None and (exported.get("max_inclusive") is not False or
                                      any(not np.isclose(exported[key], gate[key])
                                          for key in ("min_m", "max_m", "bin_step_m")))):
        raise ValueError("radar recorded gate disagrees with the waveform")
    measured = np.asarray(axes["range_m"], float)
    expected = np.arange(gate["bin_count"]) * gate["bin_step_m"]
    if measured.shape != expected.shape or not np.allclose(measured, expected):
        raise ValueError("radar range axis disagrees with sampled beat frequencies")
    tensor = label.get("tensor")
    if tensor:
        path = (root / tensor["path"]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("radar tensor path escapes the dataset")
        rd = np.load(path, mmap_mode="r", allow_pickle=False)
        if rd.shape != (len(expected), len(axes["closing_speed_mps"])) or not np.isfinite(rd).all():
            raise ValueError("radar tensor disagrees with its native axes")
    for point in label.get("points") or ():
        value = float(point.get("range_true", point["range"]))
        shown = float(point["range"])
        tolerance = 0.0005 if "range_true" not in point else 0.0
        if not (gate["min_m"] - tolerance <= value < gate["max_m"] + tolerance
                and 0.0 <= shown < gate["max_m"] + 0.0005):
            raise ValueError("radar labelled return is outside the effective range gate")
    return True


def _check_lidar_gate(root, frame, label):
    path = root / "lidar" / "points" / ("%06d.ply" % frame)
    header, end, data = path.read_bytes().partition(b"end_header\n")
    n = int(label["n_points"])
    if (not end or b"format binary_little_endian 1.0\n" not in header
            or ("element vertex %d" % n).encode() not in header.splitlines()
            or len(data) != n * lidar.PLY_VERTEX_DTYPE.itemsize):
        raise ValueError("LiDAR PLY header, byte length and label point count disagree")
    points = np.frombuffer(data, dtype=lidar.PLY_VERTEX_DTYPE)
    for key in ("range", "x", "y", "z", "intensity", "snr_db"):
        if not np.isfinite(points[key]).all():
            raise ValueError("LiDAR PLY contains nonfinite " + key)
    near, far = float(label.get("min_range_m", 0.0)), float(label["max_range_m"])
    if not (0.0 <= near < far < np.inf):
        raise ValueError("invalid LiDAR range gate")
    tolerance = 4.0 * np.finfo(np.float32).eps
    if np.any(points["range"] < near - tolerance * max(near, 1.0)) or np.any(
            points["range"] > far + tolerance * max(far, 1.0)):
        raise ValueError("LiDAR PLY contains ranges outside the effective gate")
    if n and "sensor_origin_xyz_m" in label:
        origin = np.asarray(label["sensor_origin_xyz_m"], float)
        xyz = np.column_stack([points[k] for k in ("x", "y", "z")])
        radial = np.linalg.norm(xyz - origin, axis=1)
        allowed = tolerance * np.maximum(1.0, np.linalg.norm(xyz, axis=1) + np.linalg.norm(origin))
        if not np.all(np.abs(radial - points["range"]) <= allowed):
            raise ValueError("LiDAR point coordinates disagree with measured slant range")
    return True


def _check_sar_gate(label, width):
    swath = label.get("swath") or {}
    timing = label.get("acquisition") or {}
    if not swath or not timing:
        return False
    near, far = float(swath["near_slant_m"]), float(swath["far_slant_m"])
    blind, maximum = float(timing["blind_range_m"]), float(timing["unambiguous_range_m"])
    eps = 16.0 * np.finfo(float).eps * max(far, 1.0)
    if not (0.0 <= blind <= near + eps and near < far <= maximum + eps
            and np.isfinite(maximum)):
        raise ValueError("SAR swath exceeds its receive window")
    if width < 2 or not np.isclose(float(swath["range_sampling_m"]) * (width - 1), far - near):
        raise ValueError("SAR pixel spacing disagrees with the slant-range swath")
    return True


def artifacts(out_dir, n_frames, sensors, allow_empty_targets=False):
    """Check produced images, labels and actual sensor returns, not directory presence."""
    import json
    from pathlib import Path
    from PIL import Image
    root = Path(out_dir)
    errors, counts, signal_frames = [], {}, {}
    gate_frames = {name: 0 for name in ("radar", "lidar", "sar") if name in sensors}
    cfg = json.loads((root/"meta.json").read_text(encoding="utf-8"))
    raw_available = cfg.get("raw_measurements_available", True)
    dirs = dict(optical="images/optical", radar="images/radar", lidar="lidar/range", sar="images/sar")
    if "ir" in sensors:
        for band in cfg.get("ir_bands", ["lwir"]):
            # Legacy untagged IR runs use images/ir.
            tagged = "images/ir_"+band
            dirs["ir_"+band] = tagged if (root/tagged).exists() else "images/ir"
    wanted = {k: v for k, v in dirs.items() if k in sensors or (k.startswith("ir_") and "ir" in sensors)}
    for modality, directory in wanted.items():
        found = sorted((root/directory).glob("*.png"))
        counts[modality] = len(found)
        if len(found) != n_frames:
            errors.append("%s: expected %d images, found %d" % (modality, n_frames, len(found)))
        label_dir = "labels/"+("lidar" if modality == "lidar" else Path(directory).name)
        positive = 0
        for i in range(n_frames):
            image = root/directory/("%06d.png" % i)
            path = root/label_dir/("%06d.json" % i)
            try:
                with Image.open(image) as decoded:
                    if decoded.format != "PNG":
                        raise ValueError("image is not PNG")
                    size = decoded.size
                    decoded.verify()
                label = json.loads(path.read_text(encoding="utf-8"))
                if size != (label["width"], label["height"]):
                    raise ValueError("PNG dimensions disagree with its label")
                if modality == "radar" and raw_available:
                    gate_frames[modality] += _check_radar_gate(root, label)
                elif modality == "lidar":
                    with Image.open(root / "lidar" / "intensity" / image.name) as extra:
                        if extra.format != "PNG" or extra.size != size:
                            raise ValueError("LiDAR intensity and range rasters disagree")
                        extra.verify()
                    if raw_available:
                        gate_frames[modality] += _check_lidar_gate(root, i, label)
                elif modality == "sar" and raw_available:
                    gate_frames[modality] += _check_sar_gate(label, size[0])
            except (OSError, KeyError, TypeError, ValueError, EOFError, SyntaxError) as exc:
                errors.append("%s frame %d: %s" % (modality, i, exc))
                continue
            boxes = label.get("boxes") or {}
            values = boxes.values() if isinstance(boxes, dict) else boxes
            objects = label.get("objects") or []
            if modality == "radar":
                labelled_ids = {int(b["id"]) for b in label.get("boxes_3d") or ()}
                positive += any(int(p.get("obj", -1)) in labelled_ids for p in label.get("points") or ())
            elif modality == "lidar":
                positive += any(int(obj.get("points", 0)) > 0 for obj in objects)
            elif modality == "sar" and any("echo_pixels" in obj for obj in objects):
                positive += any(int(obj.get("echo_pixels", 0)) > 0 for obj in objects)
            else:
                positive += any(b.get("visible", True) for b in values)
        signal_frames[modality] = positive
        if not positive and not allow_empty_targets:
            errors.append(modality+": no labelled sensor return in the validation sample")
    return dict(passed=not errors, errors=errors, image_counts=counts, labelled_frames=signal_frames,
                range_gate_checked_frames=gate_frames)
