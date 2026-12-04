import glob
import importlib.util
import os
import tempfile
import unittest

import numpy as np

from ponotdr.analyzer import analyze
from ponotdr.audit import audit
from ponotdr.link import load_link
from ponotdr.plots import plot_analysis, plot_benchmark, plot_bend_signature, plot_topology_loss
from ponotdr.scenario import build_as_built, load_scenario, trace_filename
from ponotdr.simulator import simulate_trace
from ponotdr.trace import Trace

from tests import DESIGN, ROOT, SCENARIOS, TRACES


def is_png(path):
    with open(path, "rb") as fh:
        return fh.read(8) == b"\x89PNG\r\n\x1a\n" and os.path.getsize(path) > 5000


class ShippedDatasetTests(unittest.TestCase):
    def test_every_declared_trace_exists_and_nothing_else_is_shipped(self):
        declared = set()
        for path in glob.glob(os.path.join(SCENARIOS, "*.json")):
            sc = load_scenario(path)
            for acq in sc.acquisitions:
                declared.add(trace_filename(sc, acq))
        shipped = {os.path.basename(p) for p in glob.glob(os.path.join(TRACES, "*.csv"))}
        self.assertEqual(shipped, declared)

    def test_shipped_traces_are_reproducible_from_the_scenario_files(self):
        """Regenerating a trace gives the shipped data (tolerance covers CPU and NumPy differences)."""
        for name in ("baseline", "fiber_cut_drop"):
            sc = load_scenario(os.path.join(SCENARIOS, name + ".json"))
            built = build_as_built(sc)
            for acq in sc.acquisitions:
                fresh = simulate_trace(built, acq.wavelength_nm, acq.pulse_width_ns, acq.averaging_s,
                                       acq.sample_spacing_m, seed=acq.seed)
                shipped = Trace.from_csv(os.path.join(TRACES, trace_filename(sc, acq)))
                self.assertEqual(len(fresh.level_db), len(shipped.level_db))
                np.testing.assert_allclose(fresh.level_db, shipped.level_db, atol=0.01)

    def test_shipped_traces_are_plain_text_with_complete_metadata(self):
        for path in glob.glob(os.path.join(TRACES, "*.csv")):
            with open(path, "r", encoding="utf-8") as fh:
                head = [next(fh) for _ in range(9)]
            self.assertTrue(head[0].startswith("# ponotdr-trace v1"))
            keys = {line[2:].split(":")[0] for line in head if line.startswith("# ")}
            self.assertTrue({"wavelength_nm", "pulse_width_ns", "group_index", "averaging_s"} <= keys)

    def test_audit_of_the_shipped_files_matches_each_scenario_expectation(self):
        design = load_link(DESIGN)
        for path in sorted(glob.glob(os.path.join(SCENARIOS, "*.json"))):
            sc = load_scenario(path)
            results = [analyze(Trace.from_csv(os.path.join(TRACES, trace_filename(sc, a))))
                       for a in sc.acquisitions]
            rep = audit(design, results)
            with self.subTest(scenario=sc.name):
                self.assertEqual(rep.verdict, sc.expected["verdict"])
                self.assertEqual(rep.codes("WARN"), sorted(sc.expected["codes"]))


class PlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = load_scenario(os.path.join(SCENARIOS, "macrobend_feeder.json"))
        cls.traces = [Trace.from_csv(os.path.join(TRACES, trace_filename(cls.sc, a))) for a in cls.sc.acquisitions]
        cls.results = [analyze(t) for t in cls.traces]
        cls.report = audit(load_link(DESIGN), cls.results)

    def test_annotated_trace_plot(self):
        with tempfile.TemporaryDirectory() as d:
            out = plot_analysis(self.traces[1], self.results[1], os.path.join(d, "a.png"), report=self.report)
            self.assertTrue(is_png(out))

    def test_trace_plot_without_an_audit_report(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(is_png(plot_analysis(self.traces[0], self.results[0], os.path.join(d, "b.png"),
                                                 title="custom title")))

    def test_bend_signature_plot(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(is_png(plot_bend_signature(self.traces, self.results, 5600.0, os.path.join(d, "c.png"))))

    def test_budget_plot(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(is_png(plot_topology_loss(self.report, 1310.0, os.path.join(d, "d.png"))))

    def test_benchmark_plot(self):
        rng = np.random.default_rng(0)
        metrics = {"position_error_m": rng.normal(0, 1, 300), "loss_error_db": rng.normal(0, 0.01, 300),
                   "reflectance_error_db": rng.normal(0, 0.05, 300)}
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(is_png(plot_benchmark(metrics, os.path.join(d, "e.png"))))
            self.assertTrue(is_png(plot_benchmark({}, os.path.join(d, "f.png"))))


class BenchmarkScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("benchmark", os.path.join(ROOT, "scripts", "benchmark.py"))
        cls.bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.bench)

    def test_random_links_are_valid_and_resolvable(self):
        rng = np.random.default_rng(3)
        for pulse in self.bench.PULSES_NS:
            for _ in range(10):
                link = self.bench.random_link(rng, pulse)
                link.validate()
                events = sorted(e.position_m for e in link.expected_events(1550.0) if e.kind != "splitter")
                lp = 0.5 * 299792458.0 / 1.4682 * pulse * 1e-9
                gaps = np.diff(events)
                self.assertTrue(np.all(gaps[gaps > 1.0] >= min(700.0, 5.0 * lp) - 1e-6))

    def test_small_benchmark_meets_the_quality_floor(self):
        out = self.bench.run(25, 5)
        out.pop("_raw")
        self.assertEqual(out["config"]["traces"], 25)
        self.assertGreaterEqual(out["detection"]["recall_overall"], 0.97)
        self.assertLessEqual(out["detection"]["false_positives_per_trace"], 0.2)
        self.assertLess(out["loss_error_db"]["p95_abs"], 0.05)
        self.assertLess(out["reflectance_error_db"]["p95_abs"], 0.3)
        self.assertLess(out["position_error_m"]["p95_abs"], 6.0)


if __name__ == "__main__":
    unittest.main()
