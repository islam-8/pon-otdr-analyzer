import json
import unittest

import numpy as np

from ponotdr import physics
from ponotdr.analyzer import AnalysisParams, analyze
from ponotdr.link import Link, PointEvent, Span, Termination, load_link
from ponotdr.simulator import simulate_trace

from tests import DESIGN

W = 1000.0


def point_to_point(events, length=10000.0, end=-50.0, launch=1000.0):
    return Link("p2p", Span("S", length, events=events, termination=Termination("connector", end)),
                launch_cable_m=launch)


REFERENCE_EVENTS = [
    PointEvent("ODF", "connector", 0.0, 0.25, -58.0),
    PointEvent("SPLICE", "splice", 3000.0, 0.40),
    PointEvent("CONN", "connector", 6000.0, 0.30, -52.0),
]


class BlindDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.link = point_to_point(REFERENCE_EVENTS)
        cls.results = [analyze(simulate_trace(cls.link, 1550.0, W, seed=seed)) for seed in (11, 12, 13)]

    def test_events_are_found_in_order_with_the_right_kinds(self):
        for res in self.results:
            self.assertEqual([e.kind for e in res.events], ["reflective", "loss", "reflective", "end"])

    def test_positions_are_accurate_to_a_few_metres(self):
        truth = [1000.0, 4000.0, 7000.0, 11000.0]
        for res in self.results:
            for ev, z in zip(res.events, truth):
                tol = 8.0 if ev.kind == "loss" else 2.5
                self.assertAlmostEqual(ev.position_m, z, delta=tol, msg=ev.kind)

    def test_losses_are_accurate_to_a_few_hundredths_of_a_db(self):
        for res in self.results:
            self.assertAlmostEqual(res.events[0].loss_db, 0.25, delta=0.04)
            self.assertAlmostEqual(res.events[1].loss_db, 0.40, delta=0.03)
            self.assertAlmostEqual(res.events[2].loss_db, 0.30, delta=0.03)
            self.assertIsNone(res.events[3].loss_db)

    def test_reflectance_is_accurate_to_a_fraction_of_a_db(self):
        for res in self.results:
            self.assertAlmostEqual(res.events[0].reflectance_db, -58.0, delta=0.5)
            self.assertAlmostEqual(res.events[2].reflectance_db, -52.0, delta=0.5)
            self.assertAlmostEqual(res.events[3].reflectance_db, -50.0, delta=0.5)
            self.assertFalse(any(e.saturated for e in res.events))

    def test_fibre_attenuation_is_recovered(self):
        for res in self.results:
            self.assertAlmostEqual(res.median_attenuation_db_km, physics.attenuation_db_km(1550.0), delta=0.004)
            long = [s for s in res.sections if s.length_m > 2000.0 and not s.reference_slope]
            self.assertTrue(long)
            for s in long:
                self.assertAlmostEqual(s.attenuation_db_km, 0.20, delta=0.01)

    def test_cumulative_loss_is_monotonic_and_totals_the_link_loss(self):
        res = self.results[0]
        cum = [e.cumulative_loss_db for e in res.events]
        self.assertTrue(all(c is not None for c in cum))
        self.assertTrue(all(b >= a - 0.02 for a, b in zip(cum, cum[1:])))
        expected = 0.25 + 0.40 + 0.30 + 0.20 * 10.0
        self.assertAlmostEqual(cum[-1], expected, delta=0.12)

    def test_noise_floor_and_signal_end(self):
        res = self.results[0]
        self.assertAlmostEqual(res.noise_floor_db, -0.86, delta=0.4)
        self.assertAlmostEqual(res.signal_end_m, 11100.0, delta=300.0)

    def test_analysis_is_deterministic_and_serialisable(self):
        tr = simulate_trace(self.link, 1550.0, W, seed=11)
        a, b = analyze(tr).to_dict(), analyze(tr).to_dict()
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertIn("events", a)


class FalsePositiveAndParameterTests(unittest.TestCase):
    def test_clean_fibre_produces_no_false_events(self):
        link = point_to_point([PointEvent("ODF", "connector", 0.0, 0.2, -58.0)], length=12000.0)
        for seed in range(8):
            res = analyze(simulate_trace(link, 1550.0, W, seed=seed))
            self.assertEqual([e.kind for e in res.events], ["reflective", "end"], msg=f"seed {seed}")

    def test_min_loss_parameter_filters_small_steps(self):
        link = point_to_point(REFERENCE_EVENTS)
        tr = simulate_trace(link, 1550.0, W, seed=3)
        default = analyze(tr)
        strict = analyze(tr, AnalysisParams(min_loss_db=0.6))
        self.assertTrue(any(e.kind == "loss" for e in default.events))
        self.assertFalse(any(e.kind == "loss" for e in strict.events))

    def test_strong_reflection_is_flagged_saturated_and_reported_as_a_lower_bound(self):
        link = point_to_point([PointEvent("ODF", "connector", 0.0, 0.2, -58.0),
                               PointEvent("DIRTY", "connector", 5000.0, 1.2, -34.0)])
        res = analyze(simulate_trace(link, 1550.0, W, seed=4))
        dirty = [e for e in res.events if abs(e.position_m - 6000.0) < 5.0][0]
        self.assertTrue(dirty.saturated)
        self.assertLess(dirty.reflectance_db, -34.0)              # a lower bound, as documented
        self.assertAlmostEqual(dirty.loss_db, 1.2, delta=0.06)

    def test_backscatter_step_shows_up_as_a_gainer(self):
        link = point_to_point([PointEvent("ODF", "connector", 0.0, 0.2, -58.0),
                               PointEvent("SP", "splice", 4000.0, 0.1, bsc_step_db=0.5)])
        res = analyze(simulate_trace(link, 1550.0, W, seed=5))
        sp = [e for e in res.events if e.kind == "loss"]
        self.assertEqual(len(sp), 1)
        self.assertAlmostEqual(sp[0].loss_db, 0.1 - 0.25, delta=0.04)

    def test_two_connectors_closer_than_the_pulse_merge_into_one_event(self):
        link = point_to_point([PointEvent("A", "connector", 4000.0, 0.2, -50.0),
                               PointEvent("B", "connector", 4040.0, 0.2, -50.0)])
        res = analyze(simulate_trace(link, 1550.0, W, seed=6))
        near = [e for e in res.events if 4900.0 < e.position_m < 5200.0]
        self.assertEqual(len(near), 1)

    def test_trace_without_a_noise_tail_is_analysed_with_a_warning(self):
        link = point_to_point(REFERENCE_EVENTS)
        tr = simulate_trace(link, 1550.0, W, seed=7, range_m=9000.0)    # cut before the fibre end
        res = analyze(tr)
        self.assertIsNone(res.noise_floor_db)
        self.assertTrue(res.warnings)
        self.assertTrue(any(e.kind == "loss" for e in res.events))

    def test_user_supplied_noise_floor_overrides_the_estimate(self):
        link = point_to_point(REFERENCE_EVENTS)
        tr = simulate_trace(link, 1550.0, W, seed=7, range_m=9000.0)
        res = analyze(tr, AnalysisParams(noise_floor_db=-0.86))
        self.assertAlmostEqual(res.noise_floor_db, -0.86)

    def test_event_hints_describe_the_signature(self):
        link = point_to_point([PointEvent("ODF", "connector", 0.0, 0.2, -58.0),
                               PointEvent("SP", "splice", 4000.0, 0.4)])
        res = analyze(simulate_trace(link, 1550.0, W, seed=8))
        self.assertIn("connector", res.events[0].likely)
        self.assertIn("splice", res.events[1].likely)
        self.assertEqual(res.events[-1].likely, "fibre end")

    def test_event_hint_rules(self):
        from ponotdr.analyzer import Event
        self.assertIn("break", Event(0.0, "end", reflectance_db=-20.0).likely)
        self.assertEqual(Event(0.0, "end", reflectance_db=-50.0).likely, "fibre end")
        self.assertIn("saturated", Event(0.0, "end", reflectance_db=-46.0, saturated=True).likely)
        self.assertIn("high-reflectance", Event(0.0, "reflective", reflectance_db=-25.0).likely)
        self.assertIn("connector", Event(0.0, "reflective", reflectance_db=-55.0).likely)
        self.assertIn("splitter", Event(0.0, "loss", loss_db=3.0).likely)
        self.assertIn("splice", Event(0.0, "loss", loss_db=0.1).likely)


class PonBlindTests(unittest.TestCase):
    """The reference ODN: every strong event is found and every value matches the design."""

    @classmethod
    def setUpClass(cls):
        cls.link = load_link(DESIGN)

    def check(self, wavelength, pulse, seed):
        res = analyze(simulate_trace(self.link, wavelength, pulse, seed=seed))
        expected = self.link.expected_events(wavelength)
        by_name = {e.name: e for e in expected}

        def find(name):
            z = by_name[name].position_m
            hits = [e for e in res.events if abs(e.position_m - z) < 20.0]
            self.assertEqual(len(hits), 1, msg=f"{name} at {z}: {[e.position_m for e in res.events]}")
            return hits[0]

        odf = find("ODF-OLT")
        self.assertAlmostEqual(odf.reflectance_db, -58.0, delta=0.6)
        mh2 = find("CONN-MH2")
        self.assertAlmostEqual(mh2.loss_db, 0.25, delta=0.05)
        cluster = find("FDH-IN")
        self.assertAlmostEqual(cluster.loss_db, by_name["FDH-IN"].loss_db + by_name["SPL-1"].loss_db, delta=0.1)
        for leaf in ("DIST-1-end", "DIST-2-end", "DIST-3-end", "DIST-4-end", "DIST-5-end"):
            ev = find(leaf)
            self.assertAlmostEqual(ev.reflectance_db, by_name[leaf].apparent_reflectance_db, delta=0.6, msg=leaf)
        self.assertEqual(find("DIST-5-end").kind, "end")
        self.assertAlmostEqual(res.median_attenuation_db_km, physics.attenuation_db_km(wavelength), delta=0.01)
        return res

    def test_baseline_at_1310_nm(self):
        self.check(1310.0, 1000.0, 21)

    def test_baseline_at_1550_nm(self):
        self.check(1550.0, 1000.0, 22)

    def test_baseline_at_1625_nm(self):
        self.check(1625.0, 1000.0, 23)

    def test_longer_pulse(self):
        self.check(1550.0, 2000.0, 24)

    def test_shorter_pulse(self):
        self.check(1310.0, 500.0, 25)

    def test_fibre_cut_is_located_and_flagged_saturated(self):
        from ponotdr.scenario import apply_modifications
        cut = apply_modifications(self.link, [{"op": "cut_span", "span": "DIST-3", "at_m": 1900.0}])
        res = analyze(simulate_trace(cut, 1310.0, 1000.0, seed=26))
        z = 1000.0 + 7400.0 + 1900.0
        hit = [e for e in res.events if abs(e.position_m - z) < 6.0]
        self.assertEqual(len(hit), 1)
        self.assertTrue(hit[0].saturated)
        self.assertGreater(hit[0].reflectance_db, -45.0)
        self.assertFalse(any(abs(e.position_m - 10900.0) < 40.0 for e in res.events))     # ONT-3 end is gone


class RobustnessTests(unittest.TestCase):
    def test_pure_noise_trace_does_not_crash(self):
        rng = np.random.default_rng(0)
        from ponotdr.trace import Trace
        tr = Trace(np.arange(0.0, 8000.0, 2.0), 5.0 * np.log10(np.abs(rng.standard_normal(4000))),
                   1550.0, 1000.0)
        res = analyze(tr)
        self.assertEqual(res.events, [])

    def test_very_short_trace_does_not_crash(self):
        from ponotdr.trace import Trace
        tr = Trace(np.arange(0.0, 200.0, 2.0), np.linspace(20.0, 19.0, 100), 1550.0, 100.0)
        analyze(tr)


if __name__ == "__main__":
    unittest.main()
