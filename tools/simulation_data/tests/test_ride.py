"""Frame/sign, equilibrium, load limits and work-budget regressions."""
import importlib
import math
import unittest


class RideTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.simulation_data.ride"),
                             "ride implementation missing")
        self.r = importlib.import_module("tools.simulation_data.ride")
        self.c = importlib.import_module("tools.simulation_data.common")

    def test_tire_zero_odd_and_opposing_signs(self):
        self.assertEqual(self.r.tire_force(0., .1, .1), (0., 0., 0.))
        self.assertEqual(self.r.tire_force(4000., 0., 0.), (0., 0., 0.))
        positive = self.r.tire_force(4000., .05, .05)
        negative = self.r.tire_force(4000., -.05, -.05)
        self.assertGreater(positive[0], 0.)
        self.assertLess(positive[1], 0.)
        self.assertGreater(positive[2], 0.)
        for a, b in zip(positive, negative):
            self.assertAlmostEqual(a, -b)

    def test_combined_force_respects_friction_and_load_sensitivity(self):
        for load in (1000., 2000., 4000., 6000.):
            force = self.r.tire_force(load, .2, .15)
            self.assertLessEqual(math.hypot(*force[:2]), .9*(load/4000.)**(-.1)*load)
        self.assertLess(self.r.tire_force(6000., .2, 0.)[0]/6000.,
                        self.r.tire_force(2000., .2, 0.)[0]/2000.)

    def test_invalid_tire_inputs_fail(self):
        for args in [(-1., 0., 0.), (4000., math.nan, 0.), (7000., .1, 0.),
                     (4000., .3, 0.)]:
            with self.assertRaises(ValueError):
                self.r.tire_force(*args)
        with self.assertRaises(ValueError):
            self.r.tire_force(4000., 0., 0., camber=.01)

    def test_static_equilibrium_and_weight(self):
        state = [0.]*16
        self.assertEqual(self.r.ride_rhs(0., state, "static", 1.), [0.]*16)
        observation = self.r.observe(0., state, "static", 1.)
        self.assertAlmostEqual(sum(observation["loads_N"]), 15690.64)

    def test_contact_force_moments_are_right_handed(self):
        # r=(0,0,-h): r cross (Fx,Fy,0) => (+h*Fy,-h*Fx,0).
        pitch = self.r.ride_rhs(3., [0.]*16, "accel", 1.)
        roll = self.r.ride_rhs(3., [0.]*16, "lateral", 1.)
        self.assertAlmostEqual(pitch[9], -.66)
        self.assertAlmostEqual(roll[8], 2.436923076923077)

    def test_symmetric_heave_has_no_roll_pitch(self):
        state = [0.]*16
        state[0] = .01
        rhs = self.r.ride_rhs(0., state, "static", 1.)
        self.assertAlmostEqual(rhs[8], 0.)
        self.assertAlmostEqual(rhs[9], 0.)
        self.assertLess(rhs[7], 0.)

    def test_damped_free_motion_closes_incremental_energy_budget(self):
        state = [0.]*16
        state[0] = .01
        energy0 = self.r.observe(0., state, "static", 1.)["energy_J"]
        for n in range(1000):
            state = self.c.rk4_step(lambda t,y: self.r.ride_rhs(t,y,"static",1.), n*.001, state, .001)
        energy1 = self.r.observe(1., state, "static", 1.)["energy_J"]
        self.assertLess(energy1, energy0)
        self.assertAlmostEqual(energy1+state[15], energy0, delta=1e-5)

    def test_no_contact_and_excess_travel_are_explicit(self):
        for index, value in [(3, .03), (0, .13), (1, .16)]:
            state = [0.]*16
            state[index] = value
            with self.assertRaises(ValueError):
                self.r.ride_rhs(0., state, "static", 1.)


if __name__ == "__main__":
    unittest.main()
