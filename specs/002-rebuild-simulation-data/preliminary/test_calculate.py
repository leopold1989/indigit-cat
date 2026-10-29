"""Analytic checks for the isolated specification experiment, not vehicle tests."""

import importlib.util
import math
from pathlib import Path
import sys
import unittest


class PreliminaryCalculationTests(unittest.TestCase):
    def setUp(self) -> None:
        path = Path(__file__).with_name("calculate.py")
        self.assertTrue(path.is_file(), "The preliminary calculator is not implemented")
        spec = importlib.util.spec_from_file_location("spec002_calculate", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        self.calculate = module

    def test_constant_speed_work(self) -> None:
        # 30 m/s, rolling 176.5197 N, drag 0.42*v^2 N, for ten seconds.
        work = self.calculate.interval_work(30.0, 30.0, 10.0, 1500.0, 176.5197, 0.42)
        self.assertAlmostEqual(work.positive_J, 166355.91, places=7)
        self.assertEqual(work.negative_J, 0.0)
        self.assertAlmostEqual(work.distance_m, 300.0, places=12)

    def test_lossless_acceleration_and_braking(self) -> None:
        acceleration = self.calculate.interval_work(0.0, 10.0, 2.0, 2.0, 0.0, 0.0)
        braking = self.calculate.interval_work(10.0, 0.0, 2.0, 2.0, 0.0, 0.0)
        self.assertAlmostEqual(acceleration.positive_J, 100.0, places=12)
        self.assertAlmostEqual(braking.negative_J, -100.0, places=12)
        self.assertEqual(acceleration.negative_J, 0.0)
        self.assertEqual(braking.positive_J, 0.0)

    def test_power_changes_sign_inside_interval(self) -> None:
        # v=4-t, m=4, drag=v^2: force=v^2-4 crosses zero at v=2.
        # Integral of v^3-4v from 2 to 4 is +36 J; from 0 to 2 is -4 J.
        work = self.calculate.interval_work(4.0, 0.0, 4.0, 4.0, 0.0, 1.0)
        self.assertAlmostEqual(work.positive_J, 36.0, places=12)
        self.assertAlmostEqual(work.negative_J, -4.0, places=12)
        self.assertAlmostEqual(work.aero_J, 64.0, places=12)
        self.assertAlmostEqual(work.delta_ke_J, -32.0, places=12)

    def test_reject_invalid_interval(self) -> None:
        for values in [(-1.0, 0.0, 1.0), (0.0, 0.0, 0.0), (math.nan, 0.0, 1.0)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.calculate.interval_work(*values, 1.0, 0.0, 0.0)

    def test_load_transfer_accounts_for_drag_application_height(self) -> None:
        # Drag is applied at CG; contact rolling resistance has no net pitch
        # lever relative to ground. Delta rear load=(m*a+drag)*h/L.
        front, rear = self.calculate.axle_loads(1500.0, 9.80665, 0.54, 2.0, 378.0, 0.5, 2.7)
        self.assertAlmostEqual(front + rear, 14709.975, places=9)
        self.assertAlmostEqual(rear, 7392.144055555556, places=8)


if __name__ == "__main__":
    unittest.main()
