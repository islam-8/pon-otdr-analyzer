import contextlib
import io
import json
import os
import tempfile
import unittest

from ponotdr.cli import main

from tests import DESIGN, ROOT, SCENARIOS, TRACES


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_simulate_then_analyze_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            csv = os.path.join(d, "t.csv")
            code, out, _ = run("simulate", "--design", DESIGN, "--wavelength", "1310", "--pulse-ns", "1000",
                               "--seed", "3", "--out", csv)
            self.assertEqual(code, 0)
            self.assertIn("dynamic range", out)
            js = os.path.join(d, "a.json")
            png = os.path.join(d, "a.png")
            code, out, _ = run("analyze", csv, "--json", js, "--plot", png)
            self.assertEqual(code, 0)
            self.assertIn("position [m]", out)
            self.assertIn("fibre end", out)
            with open(js, encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertGreaterEqual(len(data["events"]), 9)
            with open(png, "rb") as fh:
                self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")

    def test_scenario_command_writes_traces(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run("scenario", os.path.join(SCENARIOS, "bad_splice.json"), "--out", d)
            self.assertEqual(code, 0)
            self.assertEqual(sorted(os.listdir(d)), ["bad_splice_1310nm.csv", "bad_splice_1550nm.csv"])

    def test_audit_exit_codes_follow_the_verdict(self):
        base = [os.path.join(TRACES, f"baseline_{w}nm.csv") for w in (1310, 1550, 1625)]
        args = ["audit", "--design", DESIGN] + sum((["--trace", t] for t in base), [])
        code, out, _ = run(*args)
        self.assertEqual(code, 0)
        self.assertIn("verdict: PASS", out)
        cut = [os.path.join(TRACES, f"fiber_cut_drop_{w}nm.csv") for w in (1310, 1550)]
        code, out, _ = run("audit", "--design", DESIGN, *sum((["--trace", t] for t in cut), []))
        self.assertEqual(code, 2)
        self.assertIn("FIBRE_BREAK", out)

    def test_audit_writes_reports_and_plots(self):
        with tempfile.TemporaryDirectory() as d:
            md, js, plots = os.path.join(d, "r.md"), os.path.join(d, "r.json"), os.path.join(d, "p")
            code, out, _ = run("audit", "--design", DESIGN,
                               "--trace", os.path.join(TRACES, "bad_splice_1310nm.csv"),
                               "--trace", os.path.join(TRACES, "bad_splice_1550nm.csv"),
                               "--report", md, "--json", js, "--plot-dir", plots, "--odn-class", "C+")
            self.assertEqual(code, 2)
            with open(md, encoding="utf-8") as fh:
                self.assertIn("SPLICE_LOSS", fh.read())
            with open(js, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["verdict"], "FAIL")
            self.assertEqual(sorted(os.listdir(plots)), ["audit_1310nm.png", "audit_1550nm.png"])

    def test_demo_self_check_passes_on_the_shipped_dataset(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run("demo", "--scenarios", SCENARIOS, "--traces", TRACES, "--out", d)
            self.assertEqual(code, 0, msg=out)
            self.assertIn("all scenarios behave as designed", out)
            self.assertEqual(out.count("| OK |"), 7)
            self.assertTrue(os.path.exists(os.path.join(d, "summary.md")))
            self.assertTrue(os.path.exists(os.path.join(d, "macrobend_feeder", "bend_signature.png")))
            self.assertTrue(os.path.exists(os.path.join(d, "baseline", "report.md")))

    def test_demo_reports_missing_traces(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, err = run("demo", "--scenarios", SCENARIOS, "--traces", d, "--out", d)
            self.assertEqual(code, 2)
            self.assertIn("missing trace", err)

    def test_errors_are_reported_cleanly(self):
        code, _, err = run("analyze", os.path.join(ROOT, "does-not-exist.csv"))
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_version_and_help(self):
        with self.assertRaises(SystemExit) as cm:
            run("--version")
        self.assertEqual(cm.exception.code, 0)
        with self.assertRaises(SystemExit):
            run()


if __name__ == "__main__":
    unittest.main()
