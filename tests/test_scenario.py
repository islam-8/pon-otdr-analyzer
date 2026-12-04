import glob
import json
import os
import tempfile
import unittest

import numpy as np

from ponotdr.link import load_link
from ponotdr.scenario import (Acquisition, apply_modifications, build_as_built, load_scenario,
                              run_scenario, trace_filename)
from ponotdr.trace import Trace

from tests import DESIGN, SCENARIOS


class ModificationTests(unittest.TestCase):
    def setUp(self):
        self.link = load_link(DESIGN)

    def test_original_design_is_never_mutated(self):
        before = json.dumps(self.link.to_dict(), sort_keys=True)
        apply_modifications(self.link, [{"op": "set_event", "event": "SPLICE-3", "set": {"loss_db": 0.9}},
                                        {"op": "cut_span", "span": "DIST-3", "at_m": 1000.0}])
        self.assertEqual(json.dumps(self.link.to_dict(), sort_keys=True), before)

    def test_add_event_keeps_events_sorted(self):
        out = apply_modifications(self.link, [{"op": "add_event", "span": "FEEDER", "event": {
            "name": "BEND-X", "kind": "bend", "position_m": 2500.0, "loss_db": 0.4}}])
        names = [e.name for e in out.find_span("FEEDER").events]
        self.assertEqual(names, ["ODF-OLT", "SPLICE-1", "BEND-X", "CONN-MH2", "SPLICE-3", "FDH-IN"])
        self.assertEqual(out.find_span("FEEDER").events[2].bend_decade_nm, 250.0)

    def test_set_event_changes_only_the_named_fields(self):
        out = apply_modifications(self.link, [{"op": "set_event", "event": "CONN-MH2",
                                               "set": {"loss_db": 1.4, "reflectance_db": -34.0}}])
        ev = [e for e in out.find_span("FEEDER").events if e.name == "CONN-MH2"][0]
        self.assertEqual((ev.loss_db, ev.reflectance_db, ev.position_m), (1.4, -34.0, 3700.0))

    def test_cut_span_removes_everything_beyond_the_break(self):
        out = apply_modifications(self.link, [{"op": "cut_span", "span": "DIST-3", "at_m": 1900.0}])
        span = out.find_span("DIST-3")
        self.assertEqual(span.length_m, 1900.0)
        self.assertEqual(span.events, [])                    # the splice at 2000 m is beyond the cut
        self.assertEqual(span.termination.kind, "open")
        names = [e.name for e in out.expected_events(1310.0)]
        self.assertNotIn("SPLICE-D3", names)

    def test_attenuation_and_splitter_operations(self):
        out = apply_modifications(self.link, [{"op": "set_attenuation", "span": "FEEDER", "scale": 1.5},
                                              {"op": "set_splitter", "span": "FEEDER",
                                               "set": {"excess_loss_db": 3.0}}])
        self.assertEqual(out.find_span("FEEDER").attenuation_scale, 1.5)
        self.assertEqual(out.find_span("FEEDER").splitter.excess_loss_db, 3.0)

    def test_invalid_operations_are_rejected(self):
        bad = [
            [{"op": "nope"}],
            [{"op": "set_event", "event": "MISSING", "set": {"loss_db": 1.0}}],
            [{"op": "set_event", "event": "SPLICE-1", "set": {"colour": "red"}}],
            [{"op": "cut_span", "span": "DIST-3", "at_m": 99999.0}],
            [{"op": "cut_span", "span": "DIST-3", "at_m": 0.0}],
            [{"op": "set_splitter", "span": "DIST-1", "set": {"excess_loss_db": 1.0}}],
            [{"op": "set_splitter", "span": "FEEDER", "set": {"bogus": 1.0}}],
            [{"op": "add_event", "span": "FEEDER", "event": {"name": "X", "kind": "splice", "position_m": 1e9}}],
            [{"op": "add_event", "span": "NOPE", "event": {"name": "X", "kind": "splice", "position_m": 10.0}}],
        ]
        for mods in bad:
            with self.subTest(mods=mods):
                with self.assertRaises((ValueError, KeyError)):
                    apply_modifications(self.link, mods)


class ScenarioFileTests(unittest.TestCase):
    def test_every_scenario_file_loads_and_declares_an_expectation(self):
        files = sorted(glob.glob(os.path.join(SCENARIOS, "*.json")))
        self.assertEqual(len(files), 7)
        for path in files:
            sc = load_scenario(path)
            self.assertTrue(sc.acquisitions)
            self.assertIn(sc.expected["verdict"], ("PASS", "WARN", "FAIL"))
            self.assertTrue(os.path.exists(sc.design_path()))
            self.assertIsInstance(sc.acquisitions[0], Acquisition)
            self.assertEqual(len({a.wavelength_nm for a in sc.acquisitions}), len(sc.acquisitions))
            build_as_built(sc)

    def test_run_scenario_writes_the_declared_traces(self):
        sc = load_scenario(os.path.join(SCENARIOS, "bad_splice.json"))
        with tempfile.TemporaryDirectory() as d:
            paths = run_scenario(sc, d)
            self.assertEqual([os.path.basename(p) for p in paths],
                             [trace_filename(sc, a) for a in sc.acquisitions])
            tr = Trace.from_csv(paths[0])
            self.assertEqual(tr.wavelength_nm, sc.acquisitions[0].wavelength_nm)
            self.assertEqual(tr.extra["scenario"], "bad_splice")
            self.assertGreater(len(tr.level_db), 5000)

    def test_run_scenario_is_deterministic(self):
        sc = load_scenario(os.path.join(SCENARIOS, "baseline.json"))
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            pa, pb = run_scenario(sc, a)[0], run_scenario(sc, b)[0]
            np.testing.assert_array_equal(Trace.from_csv(pa).level_db, Trace.from_csv(pb).level_db)


if __name__ == "__main__":
    unittest.main()
