"""Behavioral tests: power boundaries, input rejection and artifact integrity."""
import importlib
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile


class PowertrainTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.simulation_data.powertrain"),
                             "powertrain implementation missing")
        self.p = importlib.import_module("tools.simulation_data.powertrain")
        self.c = importlib.import_module("tools.simulation_data.common")
        # Independent literal map: Pdc = omega*T + 100, at the four corners.
        self.m = {"speed": [0., 10.], "torque": [-10., 0., 10.],
                  "power": [[100., 100., 100.], [0., 100., 200.]],
                  "limit_speed": [0., 10.], "positive": [10., 10.],
                  "negative": [-10., -10.], "ratio": 9.5}

    def test_bilinear_energy_and_not_double_gear_efficiency(self):
        point = self.p.power_point(self.m, 5., 5.)
        self.assertAlmostEqual(point["mechanical_W"], 25.)
        self.assertAlmostEqual(point["dc_W"], 125.)
        self.assertAlmostEqual(point["loss_W"], 100.)
        self.assertAlmostEqual(point["efficiency"], .2)
        improved = self.p.power_point(self.m, 5., 5., .85)
        self.assertAlmostEqual(improved["dc_W"], 110.)

    def test_zero_and_regen_have_correct_power_boundary(self):
        self.assertIsNone(self.p.power_point(self.m, 0., 0.)["efficiency"])
        regen = dict(self.m, power=[[10., 10., 10.], [-90., 10., 110.]])
        point = self.p.power_point(regen, 10., -10.)
        self.assertEqual(point["mechanical_W"], -100.)
        self.assertEqual(point["dc_W"], -90.)
        self.assertAlmostEqual(point["efficiency"], .9)

    def test_outside_envelope_and_nonfinite_rejected(self):
        for w, t in [(-1, 0), (11, 0), (5, 11), (5, -11), (math.nan, 0)]:
            with self.subTest(w=w, t=t), self.assertRaises(ValueError):
                self.p.power_point(self.m, w, t)
        bad = dict(self.m, speed=[10., 0.])
        with self.assertRaises(ValueError):
            self.p.power_point(bad, 5, 0)

    def test_untrusted_zip_hash_size_and_member_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("7- emachine_generic_IPM_150kW_EDU.m", "error('execute me');")
            with self.assertRaises(ValueError):
                self.p.load_epa(path)
            with self.assertRaises(ValueError):
                self.p.parse_epa_text("mg.gear.ratio=system('bad');")

    def test_rk4_integrates_work_with_state(self):
        # dv/dt=2, dE/dt=2v, v(0)=0: v(1)=2, E(1)=2.
        y = self.c.rk4_step(lambda t, y: [2., 2.*y[0]], 0, [0., 0.], 1.)
        self.assertEqual(y, [2., 2.])

    def test_oversize_source_rejected_before_reading(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "oversize.zip"
            path.write_bytes(b"x"*(4*1024*1024+1))
            with self.assertRaises(ValueError):
                self.p.load_epa(path)

    def test_whitelisted_fixture_still_rejects_duplicate_or_large_member(self):
        for duplicate in (True, False):
            with self.subTest(duplicate=duplicate), tempfile.TemporaryDirectory() as td:
                path = Path(td) / "fixture.zip"
                with zipfile.ZipFile(path, "w") as z, warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    if duplicate:
                        z.writestr(self.p.EPA_MEMBER, "1")
                        z.writestr(self.p.EPA_MEMBER, "2")
                    else:
                        z.writestr(self.p.EPA_MEMBER, "x"*(128*1024+1))
                # Only the trusted-byte identity is replaced; real ZIP reader is exercised.
                with patch.object(self.p, "EPA_SHA256", self.c.digest(path)):
                    with self.assertRaises(ValueError):
                        self.p.load_epa(path)

    def test_package_refuses_parent_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                with self.c.Package(Path(td)/"pkg", "fixture", {}) as pkg:
                    pkg.text("../escape.txt", "no")
            self.assertFalse((Path(td)/"escape.txt").exists())

    def test_manifest_detects_tamper_and_output_collision(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pkg"
            with self.c.Package(root, "fixture", {}) as pkg:
                pkg.json("data.json", {"value": 1.})
                pkg.finish({"execution": "complete"})
            self.assertEqual(self.c.verify_package(root)["package"], "fixture")
            with self.assertRaises(FileExistsError):
                self.c.Package(root, "fixture", {})
            (root / "data.json").write_text('{"value":2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                self.c.verify_package(root)

    def test_failure_never_creates_complete_marker(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pkg"
            with self.assertRaises(ValueError):
                with self.c.Package(root, "fixture", {}) as pkg:
                    pkg.json("data.json", {"value": math.nan})
            self.assertFalse((root / "COMPLETE").exists())
            self.assertTrue((root / "FAILED.json").is_file())


if __name__ == "__main__":
    unittest.main()
