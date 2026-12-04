import glob
import json
import os
import unittest

from ponotdr.analyzer import Event, analyze
from ponotdr.audit import Auditor, Limits, align, audit, cluster_expected
from ponotdr.link import ExpectedEvent, load_link
from ponotdr.scenario import build_as_built, load_scenario
from ponotdr.simulator import simulate_trace

from tests import DESIGN, SCENARIOS


def exp(name, kind, pos, loss=None, refl=None, span="S", share=1.0):
    return ExpectedEvent(name, kind, pos, loss, loss, refl, None if refl is None else refl, span, share)


def meas(pos, kind="reflective", loss=None, refl=-50.0):
    return Event(position_m=pos, kind=kind, loss_db=loss, reflectance_db=refl if kind != "loss" else None)


class ClusterAndAlignTests(unittest.TestCase):
    def test_close_events_are_merged_into_one_cluster(self):
        events = [exp("A", "connector", 1000.0, 0.3, -55.0), exp("B", "splitter", 1000.0, 6.7),
                  exp("C", "splice", 1500.0, 0.1)]
        clusters = cluster_expected(events, merge_m=150.0)
        self.assertEqual([c.name for c in clusters], ["A + B", "C"])
        self.assertAlmostEqual(clusters[0].loss_db, 7.0)
        self.assertTrue(clusters[0].reflective)
        self.assertFalse(clusters[1].reflective)

    def test_clustering_chains_neighbours(self):
        events = [exp(str(i), "splice", 100.0 * i, 0.1) for i in range(5)]
        self.assertEqual(len(cluster_expected(events, merge_m=120.0)), 1)
        self.assertEqual(len(cluster_expected(events, merge_m=80.0)), 5)

    def test_perfect_match(self):
        clusters = cluster_expected([exp("A", "connector", 1000.0, 0.2, -55.0),
                                     exp("B", "splice", 2000.0, 0.1)], 100.0)
        events = [meas(1003.0, "reflective", 0.2), meas(1998.0, "loss", 0.1)]
        pairs, missing, extra = align(clusters, events, lambda c: 30.0)
        self.assertEqual((pairs, missing, extra), ([(0, 0), (1, 1)], [], []))

    def test_missing_and_extra_events_do_not_shift_the_neighbours(self):
        clusters = cluster_expected([exp("A", "connector", 1000.0, 0.2, -55.0),
                                     exp("B", "connector", 2000.0, 0.2, -55.0),
                                     exp("C", "connector", 3000.0, 0.2, -55.0)], 100.0)
        events = [meas(1002.0), meas(2500.0), meas(3001.0)]
        pairs, missing, extra = align(clusters, events, lambda c: 30.0)
        self.assertEqual(pairs, [(0, 0), (2, 2)])
        self.assertEqual(missing, [1])
        self.assertEqual(extra, [1])

    def test_incompatible_kinds_are_not_matched(self):
        clusters = cluster_expected([exp("S", "splice", 1000.0, 0.2)], 100.0)
        pairs, missing, extra = align(clusters, [meas(1000.0, "reflective")], lambda c: 30.0)
        self.assertEqual(pairs, [])
        self.assertEqual((missing, extra), ([0], [0]))

    def test_end_clusters_accept_non_reflective_drops(self):
        clusters = cluster_expected([exp("E", "end", 5000.0, None, -60.0)], 100.0)
        pairs, _, _ = align(clusters, [Event(5005.0, "loss", loss_db=3.0)], lambda c: 30.0)
        self.assertEqual(pairs, [(0, 0)])

    def test_tolerance_is_respected(self):
        clusters = cluster_expected([exp("A", "connector", 1000.0, 0.2, -55.0)], 100.0)
        pairs, missing, extra = align(clusters, [meas(1100.0)], lambda c: 30.0)
        self.assertEqual((pairs, missing, extra), ([], [0], [0]))


class ScenarioAuditTests(unittest.TestCase):
    """Every shipped scenario provokes exactly the verdict and finding codes it declares."""

    @classmethod
    def setUpClass(cls):
        cls.design = load_link(DESIGN)
        cls.reports = {}
        for path in sorted(glob.glob(os.path.join(SCENARIOS, "*.json"))):
            sc = load_scenario(path)
            built = build_as_built(sc)
            results = [analyze(simulate_trace(built, a.wavelength_nm, a.pulse_width_ns, a.averaging_s,
                                              a.sample_spacing_m, seed=a.seed)) for a in sc.acquisitions]
            cls.reports[sc.name] = (sc, audit(cls.design, results))

    def test_all_scenarios_present(self):
        self.assertEqual(set(self.reports), {"baseline", "macrobend_feeder", "dirty_connector", "bad_splice",
                                             "fiber_cut_drop", "degraded_splitter", "aged_feeder"})

    def test_verdicts_and_codes_match_the_declared_expectations(self):
        for name, (sc, rep) in self.reports.items():
            with self.subTest(scenario=name):
                self.assertEqual(rep.verdict, sc.expected["verdict"])
                self.assertEqual(rep.codes("WARN"), sorted(sc.expected["codes"]))

    def test_healthy_network_passes_without_a_single_warning(self):
        rep = self.reports["baseline"][1]
        self.assertEqual(rep.verdict, "PASS")
        self.assertEqual(rep.counts()["WARN"] + rep.counts()["FAIL"], 0)
        self.assertTrue(all(b.status == "PASS" for b in rep.budget))
        statuses = {r.status for r in rep.rows}
        self.assertTrue(statuses <= {"PASS", "NOT RESOLVED"})

    def test_macrobend_is_distinguished_from_a_splice_by_wavelength(self):
        rep = self.reports["macrobend_feeder"][1]
        bend = [f for f in rep.findings if f.code == "MACROBEND"]
        self.assertEqual(len(bend), 1)
        self.assertAlmostEqual(bend[0].position_m, 5600.0, delta=30.0)
        self.assertIn("FEEDER", bend[0].location)
        self.assertNotIn("UNEXPECTED_LOSS", rep.codes("INFO"))
        self.assertIn("1625 nm: 1.09", bend[0].message)

    def test_bad_splice_is_a_splice_not_a_bend(self):
        rep = self.reports["bad_splice"][1]
        f = [x for x in rep.findings if x.code == "SPLICE_LOSS"][0]
        self.assertEqual(f.severity, "FAIL")
        self.assertIn("SPLICE-3", f.message)
        self.assertAlmostEqual(f.measured, 0.85, delta=0.05)
        self.assertNotIn("MACROBEND", rep.codes("INFO"))

    def test_dirty_connector_fails_on_loss_and_reflectance(self):
        rep = self.reports["dirty_connector"][1]
        loss = [x for x in rep.findings if x.code == "CONNECTOR_LOSS"][0]
        refl = [x for x in rep.findings if x.code == "REFLECTANCE"][0]
        self.assertIn("CONN-MH2", loss.message)
        self.assertAlmostEqual(loss.measured, 1.4, delta=0.07)
        self.assertIn("saturated", refl.message)

    def test_fibre_cut_is_located_in_the_right_span(self):
        rep = self.reports["fiber_cut_drop"][1]
        brk = [x for x in rep.findings if x.code == "FIBRE_BREAK" and x.wavelength_nm == 1310.0][0]
        self.assertIn("DIST-3", brk.message)
        self.assertAlmostEqual(brk.position_m, 1000.0 + 7400.0 + 1900.0, delta=15.0)
        self.assertRegex(brk.message, r"\(1,[89]\d\d m into the span\)")
        missing = [x for x in rep.findings if x.code == "MISSING_EVENT"]
        self.assertTrue(any("DIST-3-end" in m.message for m in missing))

    def test_degraded_splitter_insertion_loss_is_estimated(self):
        rep = self.reports["degraded_splitter"][1]
        f = [x for x in rep.findings if x.code == "SPLITTER_LOSS"][0]
        self.assertIn("13.2", f.message)                               # 10.2 dB designed + 3.0 dB excess

    def test_aged_feeder_is_caught_by_the_attenuation_check_only(self):
        rep = self.reports["aged_feeder"][1]
        self.assertEqual(rep.codes("WARN"), ["ATTENUATION"])
        worst = max(f.measured for f in rep.findings if f.code == "ATTENUATION" and f.wavelength_nm == 1310.0)
        self.assertAlmostEqual(worst, 0.34 * 1.35, delta=0.02)

    def test_odn_budget_has_one_row_per_leaf_and_wavelength(self):
        rep = self.reports["baseline"][1]
        self.assertEqual(len(rep.budget), 5 * 3)
        for b in rep.budget:
            self.assertAlmostEqual(b.estimated_db, b.nominal_db, delta=0.35)
            self.assertGreater(b.margin_db, 8.0)

    def test_budget_estimate_grows_with_the_degradation(self):
        base = {(b.wavelength_nm, b.leaf): b for b in self.reports["baseline"][1].budget}
        for name, delta in (("degraded_splitter", 2.5), ("bad_splice", 0.6)):
            rep = self.reports[name][1]
            for b in rep.budget:
                if b.wavelength_nm == 1310.0 and b.leaf == "DIST-5":
                    ref = base[(1310.0, "DIST-5")]
                    self.assertGreater(b.estimated_db - ref.estimated_db, delta, msg=name)

    def test_reports_are_json_serialisable_and_complete(self):
        rep = self.reports["fiber_cut_drop"][1]
        data = json.loads(json.dumps(rep.to_dict()))
        self.assertEqual(data["verdict"], "FAIL")
        self.assertEqual(data["wavelengths_nm"], [1310.0, 1550.0])
        self.assertTrue(data["findings"] and data["events"] and data["odn_budget"] and data["analysis"])

    def test_markdown_report_has_the_expected_sections(self):
        md = self.reports["macrobend_feeder"][1].to_markdown()
        for needle in ("# OTDR acceptance audit", "**Verdict: FAIL**", "## Findings", "## Event table, 1310 nm",
                       "## Event table, 1625 nm", "## ODN path-loss estimate", "MACROBEND"):
            self.assertIn(needle, md)


class AuditBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = load_link(DESIGN)
        sc = load_scenario(os.path.join(SCENARIOS, "baseline.json"))
        built = build_as_built(sc)
        cls.results = [analyze(simulate_trace(built, a.wavelength_nm, a.pulse_width_ns, a.averaging_s,
                                              a.sample_spacing_m, seed=a.seed)) for a in sc.acquisitions]

    def test_duplicate_wavelengths_are_rejected(self):
        with self.assertRaises(ValueError):
            audit(self.design, [self.results[0], self.results[0]])

    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            audit(self.design, [])

    def test_stricter_limits_change_the_verdict(self):
        strict = Limits(splice_loss_warn_db=0.01)
        rep = audit(self.design, self.results, strict)
        self.assertEqual(rep.verdict, "WARN")
        self.assertIn("SPLICE_LOSS", rep.codes("WARN"))

    def test_attenuation_limits_interpolate_between_wavelengths(self):
        lim = Limits()
        self.assertAlmostEqual(lim.attenuation_limit(1550.0), 0.26)
        self.assertTrue(0.26 < lim.attenuation_limit(1590.0) < 0.30)

    def test_odn_class_limit_is_applied(self):
        rep = audit(self.design, self.results, Limits(odn_class="A", odn_warn_margin_db=5.0))
        self.assertTrue(all(b.class_max_db == 20.0 for b in rep.budget))
        warned = [f for f in rep.findings if f.code == "ODN_BUDGET"]
        self.assertTrue(warned)                              # the farthest ONT is within 5 dB of the class A limit
        self.assertTrue(all(f.wavelength_nm in (1310.0, 1490.0) for f in warned))
        self.assertEqual(audit(self.design, self.results).codes("INFO"), [])

    def test_single_wavelength_unexpected_loss_asks_for_a_second_wavelength(self):
        sc = load_scenario(os.path.join(SCENARIOS, "macrobend_feeder.json"))
        built = build_as_built(sc)
        a = [x for x in sc.acquisitions if x.wavelength_nm == 1550.0][0]
        res = analyze(simulate_trace(built, a.wavelength_nm, a.pulse_width_ns, a.averaging_s,
                                     a.sample_spacing_m, seed=a.seed))
        rep = audit(self.design, [res])
        f = [x for x in rep.findings if x.code == "UNEXPECTED_LOSS"]
        self.assertEqual(len(f), 1)
        self.assertIn("second wavelength", f[0].message)

    def test_auditor_where_describes_trunk_and_branches(self):
        aud = Auditor(self.design)
        self.assertIn("FEEDER +3,000 m", aud._where(4000.0))
        self.assertIn("m", aud._where(99999999.0))


if __name__ == "__main__":
    unittest.main()
