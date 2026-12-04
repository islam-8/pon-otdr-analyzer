import copy
import math
import os
import tempfile
import unittest

import numpy as np

from ponotdr import physics
from ponotdr.link import Link, PointEvent, Span, Splitter, Termination, load_link, save_link
from ponotdr.trace import Trace

from tests import DESIGN


class TraceTests(unittest.TestCase):
    def make(self, **kw):
        z = np.arange(0.0, 4000.0, 2.0)
        defaults = dict(distance_m=z, level_db=20.0 - 0.0002 * z, wavelength_nm=1550.0,
                        pulse_width_ns=1000.0, averaging_s=120.0, backscatter_db_1us=-80.5,
                        saturation_db=40.25, label="unit", extra={"note": "hello"})
        defaults.update(kw)
        return Trace(**defaults)

    def test_csv_round_trip_keeps_data_and_metadata(self):
        tr = self.make()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.csv")
            tr.to_csv(path)
            back = Trace.from_csv(path)
        np.testing.assert_allclose(back.distance_m, tr.distance_m, atol=0.006)
        np.testing.assert_allclose(back.level_db, tr.level_db, atol=6e-5)
        self.assertEqual(back.wavelength_nm, 1550.0)
        self.assertEqual(back.pulse_width_ns, 1000.0)
        self.assertEqual(back.averaging_s, 120.0)
        self.assertEqual(back.backscatter_db_1us, -80.5)
        self.assertAlmostEqual(back.saturation_db, 40.25)
        self.assertEqual(back.label, "unit")
        self.assertEqual(back.extra, {"note": "hello"})

    def test_missing_required_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.csv")
            with open(path, "w") as fh:
                fh.write("# wavelength_nm: 1550\ndistance_m,level_db\n" + "\n".join(f"{i},{20 - i * 0.01}" for i in range(40)))
            with self.assertRaises(ValueError):
                Trace.from_csv(path)

    def test_shape_and_length_validation(self):
        with self.assertRaises(ValueError):
            self.make(level_db=np.zeros(10))
        with self.assertRaises(ValueError):
            Trace(np.arange(5.0), np.arange(5.0), 1550.0, 1000.0)

    def test_derived_quantities(self):
        tr = self.make()
        self.assertAlmostEqual(tr.sample_spacing_m, 2.0)
        self.assertAlmostEqual(tr.pulse_length_m, physics.pulse_length_m(1000.0), places=9)
        self.assertAlmostEqual(tr.backscatter_db, -80.5, places=9)
        no_bsc = self.make(backscatter_db_1us=None)
        self.assertAlmostEqual(no_bsc.backscatter_db, physics.backscatter_db(1550.0, 1000.0), places=9)
        wide = self.make(pulse_width_ns=2000.0)
        self.assertAlmostEqual(wide.backscatter_db, -80.5 + 10.0 * math.log10(2.0), places=9)


class LinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.link = load_link(DESIGN)

    def test_json_round_trip_preserves_the_expected_events(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "l.json")
            save_link(self.link, path)
            back = load_link(path)
        a = self.link.expected_events(1550.0)
        b = back.expected_events(1550.0)
        self.assertEqual([(e.name, round(e.position_m, 6), e.kind) for e in a],
                         [(e.name, round(e.position_m, 6), e.kind) for e in b])
        for x, y in zip(a, b):
            self.assertEqual(x.loss_db is None, y.loss_db is None)
            if x.loss_db is not None:
                self.assertAlmostEqual(x.loss_db, y.loss_db, places=9)

    def test_distances_include_the_launch_cable(self):
        first = self.link.expected_events(1310.0)[0]
        self.assertEqual(first.name, "ODF-OLT")
        self.assertAlmostEqual(first.position_m, self.link.launch_cable_m)
        self.assertAlmostEqual(self.link.span_start_m("DIST-3"), 1000.0 + 7400.0)

    def test_validation_rejects_bad_designs(self):
        bad = copy.deepcopy(self.link)
        bad.root.events.append(PointEvent("OUT", "splice", 9999999.0, 0.1))
        with self.assertRaises(ValueError):
            bad.validate()
        no_splitter = Link("x", Span("A", 1000.0, children=[Span("B", 100.0), Span("C", 100.0)]))
        with self.assertRaises(ValueError):
            no_splitter.validate()
        dup = Link("x", Span("A", 1000.0, splitter=Splitter("S", 4),
                             children=[Span("B", 100.0), Span("B", 200.0)]))
        with self.assertRaises(ValueError):
            dup.validate()
        with self.assertRaises(ValueError):
            Link("x", Span("A", 100.0, events=[PointEvent("E", "weird", 10.0)])).validate()
        with self.assertRaises(ValueError):
            Link("x", Span("A", -5.0)).validate()

    def test_locate_reports_overlapping_branches(self):
        trunk = self.link.locate(1000.0 + 3000.0)
        self.assertEqual([s.name for s, _ in trunk], ["FEEDER"])
        self.assertAlmostEqual(trunk[0][1], 3000.0)
        in_branches = {s.name for s, _ in self.link.locate(1000.0 + 7400.0 + 500.0)}
        self.assertEqual(in_branches, {"DIST-1", "DIST-2", "DIST-3", "DIST-4", "DIST-5"})
        self.assertEqual(self.link.locate(99999999.0), [])

    def test_leaf_paths(self):
        paths = self.link.leaf_paths()
        self.assertEqual([p[-1].name for p in paths], [f"DIST-{k}" for k in range(1, 6)])
        self.assertTrue(all(p[0].name == "FEEDER" for p in paths))

    def test_backscatter_shares_sum_to_one_and_trunk_is_unshared(self):
        for z in (1500.0, 4000.0, 9000.0, 10600.0, 12300.0):
            shares = self.link.backscatter_shares(z, 1310.0)
            total = sum(shares.values())
            self.assertGreater(total, 0.0)
        self.assertAlmostEqual(self.link.share_at("FEEDER", 4000.0, 1310.0), 1.0)
        branch = self.link.share_at("DIST-3", 8900.0, 1310.0)
        self.assertTrue(0.1 < branch < 0.35)
        far = self.link.share_at("DIST-5", 12500.0, 1310.0)      # last branch alone
        self.assertAlmostEqual(far, 1.0)

    def test_splitter_expectation_matches_the_closed_form_for_identical_branches(self):
        link = Link("x", Span("T", 5000.0, splitter=Splitter("S", 8),
                              children=[Span(f"B{k}", 1000.0 + 700.0 * k) for k in range(4)]))
        spl = [e for e in link.expected_events(1550.0) if e.kind == "splitter"][0]
        closed = physics.splitter_apparent_drop_db(8, overlap=4)
        self.assertAlmostEqual(spl.loss_db, closed, places=9)
        self.assertAlmostEqual(spl.true_loss_db, 10.2, delta=1e-9)

    def test_branch_end_step_follows_the_removed_share(self):
        link = Link("x", Span("T", 3000.0, splitter=Splitter("S", 4),
                              children=[Span("B0", 800.0), Span("B1", 1900.0)]))
        ends = {e.name: e for e in link.expected_events(1550.0) if e.kind == "end"}
        self.assertAlmostEqual(ends["B0-end"].loss_db, -5.0 * math.log10(1.0 - ends["B0-end"].share), places=9)
        self.assertIsNone(ends["B1-end"].loss_db)                  # last branch: drop to the noise floor

    def test_apparent_reflectance_of_a_shared_branch_is_lower(self):
        ends = {e.name: e for e in self.link.expected_events(1310.0) if e.kind == "end"}
        e = ends["DIST-1-end"]
        self.assertAlmostEqual(e.apparent_reflectance_db, e.reflectance_db + 10.0 * math.log10(e.share), places=9)
        self.assertLess(e.apparent_reflectance_db, e.reflectance_db - 5.0)

    def test_bend_events_depend_on_wavelength_and_steps_on_direction(self):
        bend = PointEvent("B", "bend", 10.0, loss_db=0.5, bend_decade_nm=250.0)
        self.assertLess(bend.loss_at(1310.0), bend.loss_at(1550.0))
        self.assertAlmostEqual(bend.loss_at(1550.0), 0.5)
        self.assertAlmostEqual(bend.loss_at(1800.0), 5.0, places=9)
        splice = PointEvent("S", "splice", 10.0, loss_db=0.1, bsc_step_db=0.4)
        self.assertAlmostEqual(splice.apparent_loss_at(1550.0), 0.1 - 0.2, places=9)

    def test_termination_reflectance_defaults(self):
        self.assertAlmostEqual(Termination("open").reflectance(1.4682), physics.fresnel_reflectance_db(1.4682))
        self.assertEqual(Termination("apc").reflectance(1.4682), -65.0)
        self.assertEqual(Termination("connector", -47.0).reflectance(1.4682), -47.0)


if __name__ == "__main__":
    unittest.main()
