"""Geometry, link-budget and generation regressions for SAR and LiDAR."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from simkit import dataset, lidar, plan, radar, sar, scene, studio, validation, weather


def simple_scene(**sensors):
    return dict(
        seed=7, realism=dict(enabled=False), frames=dict(n=2, dt=1.0),
        weather=dict(states=["clear", "fog"]), ground=dict(enabled=False),
        objects=[dict(name="box", cls="car", shape="box", size=[2, 2, 2],
                      pos=[0, 0, 0], mat="painted_metal")],
        sensors=sensors, output=dict(preview=False, readme=False, jpeg=False),
    )


class ActiveSensorPhysicsTests(unittest.TestCase):
    def test_radar_gate_uses_actual_waveform_and_keeps_odd_positive_bin(self):
        cfg = simple_scene(radar=dict(pos=[0, 0, 0.15], look_at=[0, 1, 0.15],
                                      n_az=1, n_el=1, n_samples=9, n_chirps=8,
                                      bandwidth_mhz=150, r_max_m=999,
                                      det_snr_db=-20, clutter_density=0, micro_doppler=False))
        gate = radar.range_gate(cfg["sensors"]["radar"])
        self.assertAlmostEqual(gate["max_m"], 4.49688687)
        self.assertFalse(gate["max_inclusive"])
        for distance, in_gate in ((0.4, False), (0.6, True),
                                  (gate["max_m"] - 0.2, True), (gate["max_m"] + 0.2, False)):
            with self.subTest(distance=distance):
                cfg["objects"][0].update(size=[0.3, 0.02, 0.3], pos=[0, distance + 0.01, 0],
                                         rcs_db=5)
                out = radar.simulate(scene.build_world(cfg), cfg)
                self.assertEqual(bool(out["detections"]), in_gate)
                self.assertEqual(out["rd_map"].shape, (5, 8))
                np.testing.assert_allclose(out["range_axis"], np.arange(5) * gate["bin_step_m"])

    def test_sar_pulse_timing_and_prf(self):
        cfg = simple_scene(sar=dict())
        rc, _, timing = sar.configure(cfg)
        self.assertLess(timing["duty_effective"], rc["duty"])
        h, g, w = (rc[k] for k in ("altitude_m", "swath_center_m", "swath_width_m"))
        self.assertLess(timing["blind_range_m"], np.hypot(h, g - w / 2))
        self.assertGreater(timing["unambiguous_range_m"], np.hypot(h, g + w / 2))
        for params, error in ((dict(prf_hz=40), "Doppler bandwidth"),
                              (dict(prf_hz=100000), "transmit/receive window"),
                              (dict(duty=0.08), "transmit/receive window"),
                              (dict(swath_center_m=100, swath_width_m=200), "swath_center_m")):
            with self.subTest(params=params), self.assertRaisesRegex(ValueError, error):
                sar.configure(simple_scene(sar=params))

    def test_sar_squint_and_outside_swath(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                outside = dict(sar._st_plate(0, 300), name="outside")
                world, cfg = sar._st_scene(dict(anchor=[0, 0, 0], squint_deg=120, side=side),
                                           objects=[sar._st_plate(0, 0), outside])
                out = sar.simulate(world, cfg)
                row, col, _, _ = sar._expected_px(out, [0, 0, 0])
                x0, y0, x1, y1 = out["target_boxes"]["tgt"]
                self.assertTrue(x0 <= col < x1 and y0 <= row < y1)
                self.assertIn(0, out["obj_map"])
                self.assertNotIn(1, out["obj_map"])
                self.assertNotIn("outside", out["target_boxes"])

    def test_sar_keeps_its_pose_and_rejects_out_of_window_ground(self):
        cfg = simple_scene(
            optical=dict(pos=[0, -30, 1], look_at=[0, 0, 1], fov_deg=16, width=24, height=16),
            sar=dict(pos=[-300, 0, 800], look_at=[0, 0, 500], anchor=[0, 0, 500],
                     swath_center_m=300, swath_width_m=80, n_samples=64, n_cross=25,
                     az_extent_m=40, thermal_noise=False),
        )
        cfg["ground"] = dict(enabled=True, size=4000, mat="asphalt", z=0)
        cfg["objects"][0]["pos"] = [1000, 1000, 0]
        state = plan.ClipPlan(cfg, 0, 2, 1.0, 7).state(1, 1)
        self.assertEqual(state["cfg"]["sensors"]["sar"], cfg["sensors"]["sar"])
        out = sar.simulate(scene.build_world(cfg), state["cfg"])
        self.assertEqual(out["platform"]["pos"], cfg["sensors"]["sar"]["pos"])
        self.assertEqual(out["scatterers"], [])

    def test_lidar_divergence_gate_and_weather(self):
        cfg = simple_scene(lidar=dict(pos=[0, -30, 1], look_at=[0, 0, 1],
                                      n_az=1, n_el=1, max_range_m=50))
        cfg["objects"][0].update(size=[0.3, 2, 2], pos=[0.5, 0, 0])
        world = scene.build_world(cfg)
        beam = cfg["sensors"]["lidar"]
        self.assertEqual(lidar.simulate(world, cfg)["n_points"], 0)
        beam["beam_divergence_mrad"] = 35
        out = lidar.simulate(world, cfg)
        self.assertEqual(out["n_points"], 1)
        np.testing.assert_allclose(out["rays"][0], [0, 1, 0], atol=1e-9)
        np.testing.assert_allclose(out["cloud"]["xyz"][0],
                                   out["origin"] + out["rays"][0] * out["range_m"][0, 0])
        self.assertTrue(np.isfinite(out["cloud"]["snr_db"]).all())
        cfg["weather"] = "fog"
        fog = lidar.simulate(world, cfg)
        self.assertLess(fog["reflectance"][0, 0], out["reflectance"][0, 0])
        beam["min_range_m"] = 31
        self.assertEqual(lidar.simulate(world, cfg)["n_points"], 0)
        clear = weather.derive(weather.resolve("clear"))
        self.assertLess(weather.lidar_extinction_per_km(clear, 1550),
                        weather.lidar_extinction_per_km(clear, 905))
        with self.assertRaisesRegex(ValueError, "n_el"):
            lidar.configure(dict(n_el=0))

    def test_workbench_preserves_scene_sar_and_accepts_sar_only(self):
        q = studio._parse(dict(scene="demo_sea_surface", sensors=["sar"]))
        cfg = studio._load_scene(q["scene_path"])
        authored = cfg["sensors"]["sar"].copy()
        self.assertEqual(q["sensors"], ["sar"])
        self.assertEqual(studio._compose(q, cfg)["sensors"]["sar"], authored)
        q = studio._parse(dict(scene="demo_sea_surface", sensors=["sar", "lidar", "ir"],
                               sar_squint_deg=15))
        cfg = studio._compose(q, studio._load_scene(q["scene_path"]))
        self.assertEqual(q["sensors"], ["sar", "lidar", "ir"])
        self.assertEqual(cfg["sensors"]["sar"], dict(authored, squint_deg=105))

    def test_dataset_keeps_sensor_rasters_and_sar_frame_clock(self):
        cfg = simple_scene(
            ir_camera=dict(pos=[0, -30, 1], look_at=[0, 0, 1], fov_deg=16, width=24, height=16),
            lidar=dict(n_az=15, n_el=7, fov_deg=16, max_range_m=50),
            sar=dict(n_cross=25, n_samples=64, altitude_m=300, speed_mps=40,
                     swath_center_m=300, swath_width_m=40, az_extent_m=30),
        )
        with tempfile.TemporaryDirectory() as root:
            source, output = Path(root) / "scene.json", Path(root) / "dataset"
            source.write_text(json.dumps(cfg), encoding="utf-8")
            dataset.run(str(source), str(output), sensors=("ir", "lidar", "sar"), quiet=True)
            for product, size in (("images/ir", (24, 16)), ("images/sar", (64, 25)),
                                  ("lidar/range", (15, 7)), ("lidar/intensity", (15, 7))):
                for f in range(2):
                    with Image.open(output / product / f"{f:06d}.png") as img:
                        self.assertEqual(img.size, size)
            first, second = [json.loads((output / "labels/sar" / f"{f:06d}.json").read_text(
                encoding="utf-8")) for f in range(2)]
            self.assertEqual(first["platform"]["t_s"], 0.0)
            self.assertEqual(second["platform"]["t_s"], 1.0)
            self.assertAlmostEqual(np.linalg.norm(np.subtract(
                second["platform"]["pos"], first["platform"]["pos"])), 40.0)
            self.assertIn("box", first["boxes"])
            self.assertEqual(second["boxes"], {})
            self.assertIsNone(second["stats"]["snr_db"])
            for f in range(2):
                lab = json.loads((output / "labels/lidar" / f"{f:06d}.json").read_text(
                    encoding="utf-8"))
                ply = (output / "lidar/points" / f"{f:06d}.ply").read_bytes()
                self.assertIn(f"element vertex {lab['n_points']}\n".encode(), ply)
                self.assertGreater(lab["n_points"], 0)
            report = validation.artifacts(output, 2, ("ir", "lidar", "sar"))
            self.assertTrue(report["passed"], report["errors"])
            self.assertEqual(report["range_gate_checked_frames"], dict(lidar=2, sar=2))
            one = output / "lidar/points/000000.ply"
            header, marker, blob = one.read_bytes().partition(b"end_header\n")
            points = np.frombuffer(blob, dtype=lidar.PLY_VERTEX_DTYPE).copy()
            points["range"][0] = 1000.0
            one.write_bytes(header + marker + points.tobytes())
            report = validation.artifacts(output, 2, ("ir", "lidar", "sar"))
            self.assertFalse(report["passed"])
            self.assertTrue(any("outside the effective gate" in e for e in report["errors"]))


if __name__ == "__main__":
    unittest.main()
