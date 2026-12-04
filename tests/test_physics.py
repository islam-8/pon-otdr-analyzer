import math
import unittest

from ponotdr import physics


class PhysicsTests(unittest.TestCase):
    def test_pulse_length_of_one_microsecond(self):
        self.assertAlmostEqual(physics.pulse_length_m(1000.0), 102.1, delta=0.2)

    def test_pulse_length_scales_linearly(self):
        self.assertAlmostEqual(physics.pulse_length_m(2000.0) / physics.pulse_length_m(500.0), 4.0, places=9)

    def test_fresnel_reflectance_of_a_clean_break(self):
        n = physics.DEFAULT_GROUP_INDEX
        expected = 10.0 * math.log10(((n - 1.0) / (n + 1.0)) ** 2)
        self.assertAlmostEqual(physics.fresnel_reflectance_db(n), expected, places=9)
        self.assertAlmostEqual(physics.fresnel_reflectance_db(n), -14.4, delta=0.1)

    def test_peak_height_and_reflectance_are_inverse(self):
        bsc = physics.backscatter_db(1550.0, 1000.0)
        for reflectance in (-75.0, -60.0, -45.0, -30.0, -14.0):
            height = physics.peak_height_db(reflectance, bsc)
            self.assertAlmostEqual(physics.reflectance_from_height_db(height, bsc), reflectance, places=6)

    def test_peak_height_limits(self):
        bsc = -81.0
        self.assertLess(physics.peak_height_db(-110.0, bsc), 0.01)       # far below the backscatter
        # far above the backscatter the 5-log height tends to (R - BSC) / 2
        self.assertAlmostEqual(physics.peak_height_db(-20.0, bsc), 0.5 * (-20.0 - bsc), delta=0.01)

    def test_backscatter_is_proportional_to_pulse_width(self):
        d = physics.backscatter_db(1550.0, 2000.0) - physics.backscatter_db(1550.0, 1000.0)
        self.assertAlmostEqual(d, 10.0 * math.log10(2.0), places=9)

    def test_attenuation_table_and_interpolation(self):
        self.assertAlmostEqual(physics.attenuation_db_km(1550.0), 0.20)
        self.assertAlmostEqual(physics.attenuation_db_km(1310.0), 0.34)
        mid = physics.attenuation_db_km(1430.0)
        self.assertTrue(0.22 < mid < 0.34)

    def test_dynamic_range_scaling_laws(self):
        base = physics.dynamic_range_db(1550.0, 1000.0, 60.0)
        self.assertAlmostEqual(base, 26.0, places=9)
        self.assertAlmostEqual(physics.dynamic_range_db(1550.0, 10000.0, 60.0) - base, 7.5, places=9)
        self.assertAlmostEqual(physics.dynamic_range_db(1550.0, 1000.0, 600.0) - base, 2.5, places=9)

    def test_splitter_apparent_drop_depends_on_branches_in_view(self):
        ratio = 8
        ex = physics.splitter_excess_db(ratio)
        il = 10.0 * math.log10(ratio) + ex
        self.assertAlmostEqual(physics.splitter_apparent_drop_db(ratio, overlap=1), il, places=9)
        self.assertAlmostEqual(physics.splitter_apparent_drop_db(ratio, overlap=ratio),
                               5.0 * math.log10(ratio) + ex, places=9)

    def test_unknown_splitter_ratio_is_rejected(self):
        with self.assertRaises(ValueError):
            physics.splitter_excess_db(7)

    def test_dilution_round_trip(self):
        for loss in (0.05, 0.3, 1.2, 4.0):
            for share in (0.2, 0.5, 0.9, 1.0):
                step = physics.dilute_loss_db(loss, share)
                self.assertAlmostEqual(physics.undilute_loss_db(step, share), loss, places=9)

    def test_dilution_limits(self):
        self.assertAlmostEqual(physics.dilute_loss_db(0.7, 1.0), 0.7, places=12)
        self.assertLess(physics.dilute_loss_db(0.7, 0.25), 0.25 * 0.7 * 1.05)
        self.assertGreater(physics.dilute_loss_db(0.7, 0.25), 0.0)

    def test_undilute_unreachable_step_returns_none(self):
        # a 3 dB step cannot come from a branch that carries only 10 percent of the light
        self.assertIsNone(physics.undilute_loss_db(3.0, 0.1))

    def test_distance_uncertainty_grows_with_distance(self):
        near = physics.distance_uncertainty_m(1000.0, 2.0)
        far = physics.distance_uncertainty_m(20000.0, 2.0)
        self.assertGreater(far, near)
        self.assertAlmostEqual(near, 1.0 + 2.0 + 1000.0 * 5e-4 / physics.DEFAULT_GROUP_INDEX, places=9)

    def test_gpon_class_limits(self):
        self.assertEqual(physics.GPON_CLASSES["B+"], (13.0, 28.0))
        self.assertEqual(physics.GPON_CLASSES["C+"], (17.0, 32.0))


if __name__ == "__main__":
    unittest.main()
