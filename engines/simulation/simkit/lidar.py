"""LiDAR: pulsed time-of-flight range imaging and point cloud (numpy only).

One pulse per beam on an az/el raster. The centre ray and optional finite-beam
samples use the shared scene geometry. Radiometry uses the lidar link equation

    N = E_t * (rho/pi) * (A_r / R^2) * cos(inc) * exp(-2 beta R) * eta / E_ph

counted in detected photons.  The one absolute number an instrument datasheet
actually gives you -- its range for a 10 % reflector -- is what calibrates the
background noise floor, so atmosphere, reflectivity and range all keep following
the physics while sensitivity stays a single checkable constant.
"""
import numpy as np

from .scene import sensor_basis
from . import weather

C = 2.99792458e8
H_PLANCK = 6.62607015e-34
PLY_VERTEX_DTYPE = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
                            ("range", "<f4"), ("intensity", "<f4"),
                            ("snr_db", "<f4"), ("object_id", "<i4")])

DEFAULTS = dict(
    pos=[0.0, -80.0, 5.0],
    look_at=[0.0, 0.0, 0.0],
    up=[0.0, 0.0, 1.0],
    roll_deg=0.0,
    fov_deg=30.0,
    vfov_deg=None,
    n_az=360,
    n_el=64,
    min_range_m=0.01,
    max_range_m=400.0,
    beam_divergence_mrad=0.0,    # full angle; 0 uses the pencil-beam model
    wavelength_nm=905.0,
    pulse_energy_nj=1000.0,      # 1 uJ per pulse
    aperture_mm=25.0,
    optics_eff=0.60,
    range_spec_m=200.0,          # datasheet range for a 10 % target, clear noon
    det_snr_db=11.0,             # SNR the datasheet range is quoted at
    range_noise_m=0.02,
    pulse_width_ns=4.0,          # sets the range resolution, c*tau/2
    speckle_looks=4.0,
    min_snr_db=3.0,
    photon_floor=50.0,
)


def configure(user=None):
    """Resolve and validate the LiDAR raster, pose and link-budget settings."""
    if user is not None and not isinstance(user, dict):
        raise ValueError("sensors.lidar must be an object")
    rc = dict(DEFAULTS)
    rc.update({k: v for k, v in (user or {}).items() if k in DEFAULTS})
    for key in ("pos", "look_at", "up"):
        try:
            value = np.asarray(rc[key], float)
            if value.shape != (3,) or not np.isfinite(value).all():
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"sensors.lidar.{key} must contain three finite coordinates") from None
    if np.linalg.norm(np.subtract(rc["pos"], rc["look_at"])) <= 1e-9:
        raise ValueError("sensors.lidar.pos and look_at must be distinct")
    if np.linalg.norm(rc["up"]) <= 1e-9:
        raise ValueError("sensors.lidar.up must be nonzero")
    for key in DEFAULTS.keys() - {"pos", "look_at", "up"}:
        if key == "vfov_deg" and rc[key] is None:
            continue
        try:
            rc[key] = float(rc[key])
            if not np.isfinite(rc[key]):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"sensors.lidar.{key} must be a finite number") from None
    for key in ("n_az", "n_el"):
        if not rc[key].is_integer() or not 1 <= rc[key] <= 4096:
            raise ValueError(f"sensors.lidar.{key} must be an integer in [1, 4096]")
        rc[key] = int(rc[key])
    for key in ("max_range_m", "range_spec_m", "wavelength_nm", "pulse_energy_nj",
                "aperture_mm", "pulse_width_ns", "speckle_looks", "optics_eff"):
        if rc[key] <= 0.0:
            raise ValueError(f"sensors.lidar.{key} must be positive")
    for key in ("min_range_m", "range_noise_m", "photon_floor", "beam_divergence_mrad"):
        if rc[key] < 0.0:
            raise ValueError(f"sensors.lidar.{key} must be nonnegative")
    if rc["min_range_m"] >= rc["max_range_m"]:
        raise ValueError("sensors.lidar.min_range_m must be less than max_range_m")
    if rc["optics_eff"] > 1.0 or rc["beam_divergence_mrad"] >= 1000.0 * np.pi:
        raise ValueError("sensors.lidar requires optics_eff <= 1 and beam divergence < 180 degrees")
    if any(not 0.0 < fov < 180.0 for fov in field_of_view(rc)):
        raise ValueError("sensors.lidar horizontal and effective vertical FOV must be in (0, 180) degrees")
    return rc


def field_of_view(rc):
    horizontal = float(rc["fov_deg"])
    vertical = rc["vfov_deg"]
    if vertical is None:
        vertical = horizontal * rc["n_el"] / rc["n_az"]
    return horizontal, float(vertical)


def beam_grid(rc):
    up = np.asarray(rc.get("up", (0, 0, 1)), float)
    p, r, u, f = sensor_basis(rc["pos"], rc["look_at"], up / np.linalg.norm(up),
                              rc.get("roll_deg", 0.0))
    n_az, n_el = int(rc["n_az"]), int(rc["n_el"])
    haz, hve = np.radians(field_of_view(rc))
    az = np.linspace(-haz / 2.0, haz / 2.0, n_az) if n_az > 1 else np.zeros(1)
    el = np.linspace(hve / 2.0, -hve / 2.0, n_el) if n_el > 1 else np.zeros(1)
    A, E = np.meshgrid(az, el)
    ca, sa, ce, se = np.cos(A), np.sin(A), np.cos(E), np.sin(E)
    d = (ce[..., None] * ca[..., None] * f
         + ce[..., None] * sa[..., None] * r
         + se[..., None] * u)
    return p, d.reshape(-1, 3) / np.linalg.norm(d.reshape(-1, 3), axis=1, keepdims=True)


def _face_normals(w):
    t = w.verts[w.faces]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    ln[ln == 0] = 1.0
    return n / ln


def simulate(world, cfg):
    from . import materials as matlib

    rc = configure((cfg.get("sensors") or {}).get("lidar"))
    p, dirs = beam_grid(rc)
    n_el, n_az = int(rc["n_el"]), int(rc["n_az"])
    min_range = max(float(rc["min_range_m"]), 1e-3)
    max_range = float(rc["max_range_m"])
    range_res = C * float(rc["pulse_width_ns"]) * 1e-9 / 2.0

    lam = float(rc["wavelength_nm"]) * 1e-9
    e_ph = H_PLANCK * C / lam
    e_t = float(rc["pulse_energy_nj"]) * 1e-9
    a_r = np.pi * (float(rc["aperture_mm"]) * 1e-3 / 2.0) ** 2
    eta = float(rc["optics_eff"])

    # material lookup
    names = sorted(matlib.MATERIALS)
    alb = np.array([sum(matlib.MATERIALS[n]["albedo"]) / 3.0 for n in names])
    normals = (world.face_normals() if hasattr(world, "face_normals")
               else _face_normals(world))

    # atmosphere: one-way extinction is beta per metre, two-way doubles it
    w = cfg.get("_weather") or weather.derive(weather.states_of(cfg)[0])
    beta = weather.lidar_extinction_per_km(w, rc["wavelength_nm"]) / 1000.0
    solar = float(w.get("solar_w_m2", 700.0))

    # noise floor calibrated from the datasheet range at rho = 0.10
    r_ref = float(rc["range_spec_m"])
    photon_scale = e_t * a_r * eta / (np.pi * e_ph)
    clear = weather.derive(weather.resolve("clear"))
    beta_ref = weather.lidar_extinction_per_km(clear, rc["wavelength_nm"]) / 1000.0
    n_ref = photon_scale * 0.10 * np.exp(-2.0 * beta_ref * r_ref) / r_ref ** 2
    s = 10.0 ** (float(rc["det_snr_db"]) / 20.0)
    n_bg = max(n_ref ** 2 / s ** 2 - n_ref, 0.0)
    # solar background photons: night is much quieter than high noon
    n_bg *= 0.15 + 0.85 * min(1.0, max(solar, 0.0) / 700.0)
    n_bg = max(n_bg, float(rc["photon_floor"]))

    # Sample a finite beam with an energy-normalised centre and four offsets.
    # Different depth surfaces remain separate if the pulse can resolve them.
    divergence = rc["beam_divergence_mrad"] * 1e-3
    samples = [(dirs, 1.0)]
    if divergence:
        up = np.asarray(rc["up"], float)
        _, right, _, _ = sensor_basis(rc["pos"], rc["look_at"], up / np.linalg.norm(up),
                                      rc["roll_deg"])
        tangent = right - (dirs @ right)[:, None] * dirs
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        vertical = np.cross(tangent, dirs)
        offset = np.tan(0.5 * divergence)
        samples = [(dirs, 0.4)]
        for axis in (tangent, vertical):
            for sign in (-1, 1):
                sample = dirs + sign * offset * axis
                samples.append((sample / np.linalg.norm(sample, axis=1, keepdims=True), 0.15))

    shape = (len(samples), len(dirs))
    ranges = np.zeros(shape)
    photons = np.zeros(shape)
    reflectance = np.zeros(shape)
    objects = np.full(shape, -1, np.int64)
    for i, (sample, weight) in enumerate(samples):
        hit = world.bvh.ray_cast(p, sample)
        t = hit["t"]
        mask = hit["hit"] & (t >= min_range) & (t <= max_range)
        tri = hit["tri"][mask]
        r_hit = t[mask]
        cos_i = np.clip(np.abs(np.sum(normals[tri] * sample[mask], axis=1)), 0.0, 1.0)
        rho = alb[world.face_mat[tri]]
        attenuated = weight * rho * cos_i * np.exp(-2.0 * beta * r_hit)
        ranges[i, mask] = r_hit
        reflectance[i, mask] = attenuated
        photons[i, mask] = photon_scale * attenuated / r_hit ** 2
        objects[i, mask] = world.face_obj[tri]

    beam = np.arange(len(dirs))
    strongest = np.argmax(photons, axis=0)
    same_pulse = (ranges > 0.0) & (np.abs(ranges - ranges[strongest, beam]) <= range_res)
    pulse = photons * same_pulse
    expected = pulse.sum(axis=0)
    r = (ranges * pulse).sum(axis=0) / np.maximum(expected, 1e-30)
    seed = int(cfg.get("_frame_seed", cfg.get("seed", 0)))
    rng = np.random.default_rng(seed)
    rng_l = np.random.default_rng(seed + 977)
    looks = rc["speckle_looks"]
    detected = expected * rng_l.gamma(looks, 1.0 / looks, len(dirs))
    snr = detected / np.sqrt(detected + n_bg + 1e-12)
    ret = snr >= 10.0 ** (rc["min_snr_db"] / 20.0)
    snr_db = 20.0 * np.log10(np.maximum(snr, 1e-3))
    refl = np.where(ret, (reflectance * same_pulse).sum(axis=0), 0.0)
    obj = np.where(ret, objects[strongest, beam], -1)

    # A Gaussian pulse's timing precision degrades with SNR, in addition to
    # the configured electronics jitter. Keep valid measurements in the gate.
    timing_sigma = range_res / (2.355 * np.maximum(snr[ret], 1.0))
    sigma = np.hypot(rc["range_noise_m"], timing_sigma)
    r_noisy = np.zeros_like(r)
    r_noisy[ret] = np.clip(r[ret] + rng.normal(0.0, sigma), min_range, max_range)

    range_img = np.where(ret, r_noisy, 0.0).reshape(n_el, n_az)
    inten_img = np.clip(refl, 0.0, 1.0).reshape(n_el, n_az)
    obj_img = obj.reshape(n_el, n_az)
    snr_img = snr_db.reshape(n_el, n_az)

    # calibrated intensity for display: reflectance dominates, plus a mild
    # range falloff so a distant low-reflector does not look like a near one
    disp = np.zeros_like(inten_img)
    if ret.any():
        rr = np.where(ret, r, 1.0)
        near = np.exp(-(rr - r_ref * 0.25) / max(r_ref, 1.0))
        d = np.clip(inten_img * (0.35 + 0.65 * near.reshape(n_el, n_az)), 0.0, 1.0)
        disp = d ** 0.8

    pts = np.where(ret)[0]
    cloud = dict(
        xyz=(p + dirs[pts] * r_noisy[pts, None]) if len(pts) else np.zeros((0, 3)),
        range=r_noisy[pts],
        intensity=np.clip(refl[pts], 0, 1),
        snr_db=snr_db[pts],
        obj=obj[pts],
    )

    return dict(range_m=range_img, intensity=disp, reflectance=inten_img,
                obj_id=obj_img, snr_db=snr_img, cloud=cloud,
                hit_ratio=float(ret.mean()), min_range_m=min_range, max_range_m=max_range,
                n_beams=len(dirs), n_points=int(ret.sum()),
                n_bg=n_bg, rays=dirs, origin=p,
                range_res_m=range_res, extinction_per_km=beta * 1000.0,
                wavelength_nm=rc["wavelength_nm"], beam_divergence_mrad=rc["beam_divergence_mrad"],
                pixel_deg=float(rc["fov_deg"]) / (n_az - 1) if n_az > 1 else 0.0)


def write_ply(path, cloud, origin):
    """Binary little-endian PLY so MeshLab / CloudCompare / Open3D can read it."""
    import os
    xyz = cloud["xyz"]
    n = len(xyz)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hdr = (
        "ply\nformat binary_little_endian 1.0\n"
        "comment simkit lidar point cloud (metres, world frame)\n"
        "element vertex %d\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property float range\nproperty float intensity\n"
        "property float snr_db\nproperty int object_id\n"
        "end_header\n" % n
    )
    arr = np.zeros(n, PLY_VERTEX_DTYPE)
    if n:
        arr["x"], arr["y"], arr["z"] = xyz[:, 0], xyz[:, 1], xyz[:, 2]
        arr["range"] = cloud["range"]
        arr["intensity"] = cloud["intensity"]
        arr["snr_db"] = cloud["snr_db"]
        arr["object_id"] = cloud["obj"]
    with open(path, "wb") as fh:
        fh.write(hdr.encode("ascii"))
        fh.write(arr.tobytes())
    return n
