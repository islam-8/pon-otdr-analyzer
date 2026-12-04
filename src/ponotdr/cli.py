"""Command-line interface: ``python -m ponotdr <command>`` or ``ponotdr <command>``."""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from typing import List, Optional, Sequence

from . import __version__
from .analyzer import AnalysisParams, analyze
from .audit import Limits, audit
from .link import load_link
from .scenario import load_scenario, run_scenario, trace_filename
from .simulator import simulate_trace
from .trace import Trace

EXIT_CODES = {"PASS": 0, "WARN": 1, "FAIL": 2}


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _params(args: argparse.Namespace) -> AnalysisParams:
    p = AnalysisParams()
    if getattr(args, "min_loss", None) is not None:
        p.min_loss_db = args.min_loss
    if getattr(args, "noise_floor", None) is not None:
        p.noise_floor_db = args.noise_floor
    return p


# ---------------------------------------------------------------------------- commands
def cmd_simulate(args: argparse.Namespace) -> int:
    link = load_link(args.design)
    trace = simulate_trace(link, args.wavelength, args.pulse_ns, averaging_s=args.averaging_s,
                           sample_spacing_m=args.spacing_m, range_m=args.range_m, seed=args.seed)
    trace.to_csv(args.out)
    print(f"wrote {args.out}: {len(trace.level_db)} samples, {trace.extra['dynamic_range_db']} dB dynamic range")
    return 0


def cmd_scenario(args: argparse.Namespace) -> int:
    sc = load_scenario(args.scenario)
    for path in run_scenario(sc, args.out):
        print("wrote", path)
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from .plots import plot_analysis
    trace = Trace.from_csv(args.trace)
    result = analyze(trace, _params(args))
    print(f"{result.label or args.trace}: {len(result.events)} events, noise floor "
          f"{result.noise_floor_db if result.noise_floor_db is None else round(result.noise_floor_db, 2)} dB, "
          f"median attenuation {result.median_attenuation_db_km:.3f} dB/km")
    print(f"{'position [m]':>13}  {'kind':<10} {'loss [dB]':>10} {'refl [dB]':>10}  hint")
    for ev in result.events:
        loss = "-" if ev.loss_db is None else f"{ev.loss_db:.3f}"
        refl = "-" if ev.reflectance_db is None else f"{'>=' if ev.saturated else ''}{ev.reflectance_db:.1f}"
        print(f"{ev.position_m:13,.1f}  {ev.kind:<10} {loss:>10} {refl:>10}  {ev.likely}")
    for w in result.warnings:
        print("note:", w)
    if args.json:
        _write(args.json, json.dumps(result.to_dict(), indent=2) + "\n")
    if args.plot:
        plot_analysis(trace, result, args.plot)
        print("plot:", args.plot)
    return 0


def _limits(args: argparse.Namespace) -> Limits:
    lim = Limits()
    if getattr(args, "odn_class", None):
        lim.odn_class = args.odn_class
    return lim


def cmd_audit(args: argparse.Namespace) -> int:
    from .plots import plot_analysis
    link = load_link(args.design)
    traces = [Trace.from_csv(p) for p in args.trace]
    params = _params(args)
    results = [analyze(t, params) for t in traces]
    report = audit(link, results, _limits(args))
    print(f"verdict: {report.verdict}  {report.counts()}")
    for f in report.findings:
        if f.severity != "INFO" or args.verbose:
            wl = "all" if f.wavelength_nm is None else f"{f.wavelength_nm:g} nm"
            print(f"  [{f.severity}] {f.code} ({wl}) {f.location}: {f.message}")
    if args.report:
        _write(args.report, report.to_markdown())
        print("report:", args.report)
    if args.json:
        _write(args.json, json.dumps(report.to_dict(), indent=2) + "\n")
        print("json:", args.json)
    if args.plot_dir:
        os.makedirs(args.plot_dir, exist_ok=True)
        for tr, res in zip(traces, results):
            out = os.path.join(args.plot_dir, f"audit_{res.wavelength_nm:g}nm.png")
            plot_analysis(tr, res, out, report=report)
            print("plot:", out)
    return EXIT_CODES[report.verdict]


def cmd_demo(args: argparse.Namespace) -> int:
    """Audit every shipped scenario and check the outcome against what it was designed to provoke."""
    from .plots import plot_analysis, plot_bend_signature, plot_topology_loss
    files = sorted(glob.glob(os.path.join(args.scenarios, "*.json")))
    if not files:
        print(f"no scenario files in {args.scenarios}", file=sys.stderr)
        return 2
    failures = 0
    table: List[str] = []
    for path in files:
        sc = load_scenario(path)
        design = load_link(sc.design_path())
        traces: List[Trace] = []
        for acq in sc.acquisitions:
            tpath = os.path.join(args.traces, trace_filename(sc, acq))
            if not os.path.exists(tpath):
                print(f"missing trace {tpath}; run 'make dataset' first", file=sys.stderr)
                return 2
            traces.append(Trace.from_csv(tpath))
        results = [analyze(t) for t in traces]
        report = audit(design, results)
        out_dir = os.path.join(args.out, sc.name)
        os.makedirs(out_dir, exist_ok=True)
        _write(os.path.join(out_dir, "report.md"), report.to_markdown())
        _write(os.path.join(out_dir, "report.json"), json.dumps(report.to_dict(), indent=2) + "\n")
        for tr, res in zip(traces, results):
            plot_analysis(tr, res, os.path.join(out_dir, f"trace_{res.wavelength_nm:g}nm.png"), report=report)
        if report.budget:
            plot_topology_loss(report, report.wavelengths[0], os.path.join(out_dir, "odn_loss.png"))
        for f in report.findings:
            if f.code == "MACROBEND" and f.position_m is not None:
                plot_bend_signature(traces, results, f.position_m, os.path.join(out_dir, "bend_signature.png"))
                break
        want = sc.expected
        got_codes = report.codes("WARN")
        ok = report.verdict == want.get("verdict") and got_codes == sorted(want.get("codes", []))
        failures += 0 if ok else 1
        table.append(f"| {sc.name} | {want.get('verdict')} | {report.verdict} | "
                     f"{', '.join(got_codes) or '-'} | {'OK' if ok else 'MISMATCH'} |")
    header = ["| Scenario | Expected | Audit verdict | Finding codes (WARN+) | Check |",
              "|---|---|---|---|---|"]
    summary = "\n".join(header + table) + "\n"
    _write(os.path.join(args.out, "summary.md"), summary)
    print(summary)
    print("self-check:", "all scenarios behave as designed" if failures == 0 else f"{failures} mismatches")
    return 0 if failures == 0 else 1


# ---------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ponotdr", description=__doc__)
    ap.add_argument("--version", action="version", version=f"ponotdr {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    s = sub.add_parser("simulate", help="simulate a trace of a design")
    s.add_argument("--design", required=True)
    s.add_argument("--wavelength", type=float, default=1550.0)
    s.add_argument("--pulse-ns", type=float, default=1000.0)
    s.add_argument("--averaging-s", type=float, default=180.0)
    s.add_argument("--spacing-m", type=float, default=2.0)
    s.add_argument("--range-m", type=float, default=None)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_simulate)

    s = sub.add_parser("scenario", help="simulate all traces of a scenario file")
    s.add_argument("scenario")
    s.add_argument("--out", default="data/traces")
    s.set_defaults(func=cmd_scenario)

    s = sub.add_parser("analyze", help="detect and measure the events of a trace")
    s.add_argument("trace")
    s.add_argument("--json")
    s.add_argument("--plot")
    s.add_argument("--min-loss", type=float, help="smallest reported loss step [dB]")
    s.add_argument("--noise-floor", type=float, help="noise floor level [dB] if the trace has no noise tail")
    s.set_defaults(func=cmd_analyze)

    s = sub.add_parser("audit", help="audit trace(s) against a design (exit code 0/1/2 = PASS/WARN/FAIL)")
    s.add_argument("--design", required=True)
    s.add_argument("--trace", action="append", required=True, help="repeat for each wavelength")
    s.add_argument("--report", help="write a Markdown report")
    s.add_argument("--json", help="write a JSON report")
    s.add_argument("--plot-dir", help="write annotated trace plots")
    s.add_argument("--odn-class", choices=["A", "B", "C", "B+", "C+"], default=None)
    s.add_argument("--min-loss", type=float)
    s.add_argument("--noise-floor", type=float)
    s.add_argument("--verbose", action="store_true", help="also print INFO findings")
    s.set_defaults(func=cmd_audit)

    s = sub.add_parser("demo", help="audit all shipped scenarios and self-check the outcomes")
    s.add_argument("--scenarios", default="data/scenarios")
    s.add_argument("--traces", default="data/traces")
    s.add_argument("--out", default="results")
    s.set_defaults(func=cmd_demo)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
