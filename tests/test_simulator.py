import math
import unittest

import numpy as np

from ponotdr import physics
from ponotdr.link import Link, PointEvent, Span, Splitter, Termination, load_link
from ponotdr.simulator import InstrumentModel, simulate_trace

from tests import DESIGN

W = 1000.0


def single_span(**kw):
    events = kw.pop("events", [])
    return Link("t", Span("S", kw.pop("length", 10000.0), events=events,
                          termination=kw.pop("termination", Termination("absorbing", -80.0))),
                launch_cable_m=kw.pop("launch", 500.0))


class SimulatorPhysicsTests(unittest.TestCase):
    def line_fit(self, tr, lo, hi):
        m = (tr.distance_m > lo) & (tr.distance_m < hi)
        return np.polyfit(tr.distance_m[m], tr.level_db[m], 1)

    def test_backscatter_slope_equals_the_fibre_attenuation(self):
        for wl in (1310.0, 1550.0, 1625.0):
            tr = simulate_trace(single_span(), wl, W, noise=False)
            slope = self.line_fit(tr, 1500.0, 9000.0)[0] * 1000.0
            self.assertAlmostEqual(-slope, physics.attenuation_db_km(wl), delta=0.001)

    def test_launch_level_is_the_dynamic_range(self):
        tr = simulate_trace(single_span(), 1550.0, W, averaging_s=180.0, noise=False)
        a, b = self.line_fit(tr, 800.0, 3000.0)
        self.assertAlmostEqual(b, physics.dynamic_range_db(1550.0, W, 180.0), delta=0.05)
        self.assertAlmostEqual(float(tr.extra["dynamic_range_db"]), b, delta=0.05)

    def test_splice_step_equals_the_loss(self):
        link = single_span(events=[PointEvent("SP", "splice", 4000.0, loss_db=0.5)])
        tr = simulate_trace(link, 1550.0, W, noise=False)
        z_e = 500.0 + 4000.0
        lp = physics.pulse_length_m(W)
        pre = self.line_fit(tr, 2000.0, z_e - 20.0)
        post = self.line_fit(tr, z_e + lp + 60.0, 7500.0)
        step = np.polyval(pre, z_e) - np.polyval(post, z_e)
        self.assertAlmostEqual(step, 0.5, delta=0.005)

    def test_pulse_ramp_starts_at_the_event_and_lasts_one_pulse_length(self):
        link = single_span(events=[PointEvent("SP", "splice", 4000.0, loss_db=3.0)])
        tr = simulate_trace(link, 1550.0, W, noise=False, sample_spacing_m=1.0)
        z_e, lp = 4500.0, physics.pulse_length_m(W)
        pre = self.line_fit(tr, 3000.0, z_e - 30.0)
        post = self.line_fit(tr, z_e + lp + 60.0, 8000.0)
        mid = z_e + 0.5 * lp
        level = float(np.interp(mid, tr.distance_m, tr.level_db))
        p_pre = 10 ** (np.polyval(pre, mid) / 5.0)
        p_post = 10 ** (np.polyval(post, mid) / 5.0)
        self.assertAlmostEqual(level, 5.0 * math.log10(0.5 * (p_pre + p_post)), delta=0.02)

    def test_reflection_height_follows_the_peak_height_formula(self):
        # weak enough not to reach the receiver saturation level at this distance
        for reflectance in (-70.0, -65.0, -60.0, -55.0):
            link = single_span(events=[PointEvent("CN", "connector", 6000.0, 0.0, reflectance)])
            tr = simulate_trace(link, 1550.0, W, noise=False)
            z_e = 6500.0
            lp = physics.pulse_length_m(W)
            base = np.polyval(self.line_fit(tr, 4500.0, z_e - 40.0), z_e + 0.5 * lp)
            top = float(np.interp(z_e + 0.5 * lp, tr.distance_m, tr.level_db))
            expected = physics.peak_height_db(reflectance, physics.backscatter_db(1550.0, W))
            self.assertAlmostEqual(top - base, expected, delta=0.06, msg=f"R={reflectance}")

    def test_strong_reflection_clips_at_the_saturation_level_and_leaves_a_tail(self):
        link = single_span(events=[PointEvent("OPEN", "connector", 6000.0, 0.0, -14.0)])
        tr = simulate_trace(link, 1550.0, W, noise=False)
        self.assertAlmostEqual(float(tr.level_db[200:].max()), tr.saturation_db, delta=0.05)
        z_e, lp = 6500.0, physics.pulse_length_m(W)
        clean = np.polyval(self.line_fit(tr, 4500.0, z_e - 100.0), z_e + 1.5 * lp)
        after = float(np.interp(z_e + 1.5 * lp, tr.distance_m, tr.level_db))
        self.assertGreater(after - clean, 0.5)                    # still recovering

    def test_peaks_that_exceed_the_receiver_range_are_clipped_at_the_saturation_level(self):
        for reflectance in (-45.0, -40.0, -30.0):
            link = single_span(events=[PointEvent("CN", "connector", 6000.0, 0.0, reflectance)])
            tr = simulate_trace(link, 1550.0, W, noise=False)
            z_e, lp = 6500.0, physics.pulse_length_m(W)
            plateau = float(np.interp(z_e + 0.5 * lp, tr.distance_m, tr.level_db))
            self.assertAlmostEqual(plateau, tr.saturation_db, delta=0.01, msg=f"R={reflectance}")

    def test_open_fibre_end_reflects_with_the_fresnel_value(self):
        link = single_span(termination=Termination("open"))
        tr = simulate_trace(link, 1550.0, 100.0, noise=False)     # 100 ns pulse
        end = 10500.0
        base = float(np.polyval(self.line_fit(tr, 8000.0, end - 30.0), end))
        unclipped = base + physics.peak_height_db(physics.fresnel_reflectance_db(),
                                                  physics.backscatter_db(1550.0, 100.0))
        self.assertGreater(unclipped, tr.saturation_db)           # the Fresnel peak overloads the receiver
        top = float(np.interp(end + 2.0, tr.distance_m, tr.level_db))
        self.assertAlmostEqual(top, tr.saturation_db, delta=0.01)

    def test_fresnel_peak_of_an_open_end_is_not_clipped_when_the_receiver_has_room(self):
        link = single_span(termination=Termination("open"))
        wide = InstrumentModel(saturation_margin_db=60.0)
        tr = simulate_trace(link, 1550.0, 100.0, noise=False, instrument=wide)
        end = 10500.0
        base = float(np.polyval(self.line_fit(tr, 8000.0, end - 30.0), end))
        expected = physics.peak_height_db(physics.fresnel_reflectance_db(), physics.backscatter_db(1550.0, 100.0))
        top = float(np.interp(end + 2.0, tr.distance_m, tr.level_db))
        self.assertAlmostEqual(top - base, expected, delta=0.1)

    def test_backscatter_coefficient_step_changes_the_apparent_loss(self):
        link = single_span(events=[PointEvent("SP", "splice", 4000.0, loss_db=0.1, bsc_step_db=0.4)])
        tr = simulate_trace(link, 1550.0, W, noise=False)
        z_e, lp = 4500.0, physics.pulse_length_m(W)
        step = np.polyval(self.line_fit(tr, 2000.0, z_e - 20.0), z_e) - \
            np.polyval(self.line_fit(tr, z_e + lp + 60.0, 7500.0), z_e)
        self.assertAlmostEqual(step, 0.1 - 0.2, delta=0.005)       # a "gainer"

    def test_bend_loss_increases_with_wavelength_on_the_trace(self):
        link = single_span(events=[PointEvent("B", "bend", 4000.0, loss_db=0.5, bend_decade_nm=250.0)])
        lp = physics.pulse_length_m(W)
        steps = []
        for wl in (1310.0, 1550.0, 1625.0):
            tr = simulate_trace(link, wl, W, noise=False)
            z_e = 4500.0
            steps.append(np.polyval(self.line_fit(tr, 2000.0, z_e - 20.0), z_e)
                         - np.polyval(self.line_fit(tr, z_e + lp + 60.0, 7500.0), z_e))
        self.assertLess(steps[0], steps[1])
        self.assertLess(steps[1], steps[2])
        self.assertAlmostEqual(steps[2], 0.5 * 10 ** (75.0 / 250.0), delta=0.01)

    def test_parallel_branches_add_in_power(self):
        def drop(n_children):
            kids = [Span(f"B{k}", 3000.0 + 600.0 * k, termination=Termination("absorbing", -80.0))
                    for k in range(n_children)]
            link = Link("t", Span("T", 4000.0, splitter=Splitter("S", 8), children=kids), launch_cable_m=500.0)
            tr = simulate_trace(link, 1550.0, W, noise=False)
            z_s = 4500.0
            lp = physics.pulse_length_m(W)
            pre = np.polyfit(tr.distance_m[(tr.distance_m > 2500) & (tr.distance_m < z_s - 30)],
                             tr.level_db[(tr.distance_m > 2500) & (tr.distance_m < z_s - 30)], 1)
            sel = (tr.distance_m > z_s + lp + 60) & (tr.distance_m < z_s + 1500)
            post = np.polyfit(tr.distance_m[sel], tr.level_db[sel], 1)
            return np.polyval(pre, z_s) - np.polyval(post, z_s)
        d1, d4 = drop(1), drop(4)
        self.assertAlmostEqual(d1, physics.splitter_apparent_drop_db(8, overlap=1), delta=0.01)
        self.assertAlmostEqual(d4, physics.splitter_apparent_drop_db(8, overlap=4), delta=0.01)
        self.assertAlmostEqual(d1 - d4, 5.0 * math.log10(4.0), delta=0.01)

    def test_design_expectation_matches_the_noise_free_odn_trace(self):
        link = load_link(DESIGN)
        tr = simulate_trace(link, 1310.0, W, noise=False)
        expected = {e.name: e for e in link.expected_events(1310.0)}
        z_s = expected["SPL-1"].position_m
        lp = physics.pulse_length_m(W)

        def fit(lo, hi):
            m = (tr.distance_m > lo) & (tr.distance_m < hi)
            return np.polyfit(tr.distance_m[m], tr.level_db[m], 1)

        drop = np.polyval(fit(z_s - 1800.0, z_s - 150.0), z_s) - np.polyval(fit(z_s + lp + 80.0, z_s + 780.0), z_s)
        self.assertAlmostEqual(drop, expected["FDH-IN"].loss_db + expected["SPL-1"].loss_db, delta=0.02)

    def test_noise_is_reproducible_and_the_floor_has_the_expected_level(self):
        link = single_span()
        a = simulate_trace(link, 1550.0, W, seed=5)
        b = simulate_trace(link, 1550.0, W, seed=5)
        c = simulate_trace(link, 1550.0, W, seed=6)
        np.testing.assert_array_equal(a.level_db, b.level_db)
        self.assertGreater(float(np.abs(a.level_db - c.level_db).max()), 0.1)
        tail = a.level_db[-300:]
        # rectified unit Gaussian noise: median of 5 log10 |n| is 5 log10(0.6745)
        self.assertAlmostEqual(float(np.median(tail)), 5.0 * math.log10(0.6745), delta=0.35)

    def test_invalid_settings_are_rejected_with_a_clear_error(self):
        link = single_span()
        for kwargs in ({"pulse_width_ns": 0.0}, {"sample_spacing_m": -1.0}, {"averaging_s": 0.0}):
            args = dict(wavelength_nm=1550.0, pulse_width_ns=W)
            args.update(kwargs)
            with self.assertRaises(ValueError):
                simulate_trace(link, **args)

    def test_integral_float_seed_is_accepted(self):
        a = simulate_trace(single_span(), 1550.0, W, seed=1310.0)
        b = simulate_trace(single_span(), 1550.0, W, seed=1310)
        np.testing.assert_array_equal(a.level_db, b.level_db)

    def test_trace_metadata(self):
        tr = simulate_trace(single_span(), 1625.0, 500.0, averaging_s=90.0, sample_spacing_m=4.0, seed=1,
                            instrument=InstrumentModel(reference_dr_db=30.0))
        self.assertEqual(tr.wavelength_nm, 1625.0)
        self.assertEqual(tr.pulse_width_ns, 500.0)
        self.assertAlmostEqual(tr.sample_spacing_m, 4.0)
        self.assertAlmostEqual(tr.saturation_db, physics.dynamic_range_db(1625.0, 500.0, 90.0, 30.0) + 14.0)
        self.assertEqual(tr.extra["simulated"], "true")

    def test_range_and_oversampling_options(self):
        tr = simulate_trace(single_span(), 1550.0, W, range_m=6000.0, noise=False)
        self.assertAlmostEqual(tr.distance_m[-1], 6000.0, delta=2.0)
        fine = simulate_trace(single_span(events=[PointEvent("SP", "splice", 4000.0, 0.5)]), 1550.0, W,
                              noise=False, instrument=InstrumentModel(oversample=8))
        coarse = simulate_trace(single_span(events=[PointEvent("SP", "splice", 4000.0, 0.5)]), 1550.0, W,
                                noise=False, instrument=InstrumentModel(oversample=2))
        np.testing.assert_allclose(fine.level_db[300:4000], coarse.level_db[300:4000], atol=0.02)


if __name__ == "__main__":
    unittest.main()
