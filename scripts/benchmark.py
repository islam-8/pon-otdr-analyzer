#!/usr/bin/env python3
"""Monte-Carlo benchmark: random links -> simulated traces -> analyzer -> ground-truth scoring.

The links are generated here, independently of the analyzer, with random trunk length,
splices, connectors, optional 1:N splitter with several drop cables, random wavelength,
pulse width and noise seed.  Every trace is analysed blind and the detected events are
matched to the exact design events (the simulator's ground truth).

Test conditions (stated, not hidden): events are placed at least ``max(700 m, 5 Lp)`` apart so
that they are resolvable, and links whose worst path loss would leave less than 8 dB of signal
above the noise floor are skipped (an operator would choose a longer pulse for such a link).

Usage:  PYTHONPATH=src python scripts/benchmark.py --n 300 --seed 2026 --out results/benchmark.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from ponotdr import physics  # noqa: E402
from ponotdr.analyzer import analyze  # noqa: E402
from ponotdr.audit import align, cluster_expected  # noqa: E402
from ponotdr.link import Link, PointEvent, Span, Splitter, Termination  # noqa: E402
from ponotdr.simulator import simulate_trace  # noqa: E402

WAVELENGTHS = (1310.0, 1550.0, 1625.0)
PULSES_NS = (500.0, 1000.0, 2000.0)
MIN_VISIBLE_STEP_DB = 0.15      # smaller truth steps are optional, not counted in the recall


def _place(rng: np.random.Generator, n: int, lo: float, hi: float, sep: float,
           taken: List[float]) -> Optional[List[float]]:
    out: List[float] = []
    for _ in range(n):
        for _attempt in range(300):
            x = float(rng.uniform(lo, hi))
            if all(abs(x - t) >= sep for t in taken + out):
                out.append(x)
                break
        else:
            return None
    return sorted(out)


def random_link(rng: np.random.Generator, pulse_ns: float) -> Link:
    lp = physics.pulse_length_m(pulse_ns)
    sep = max(700.0, 5.0 * lp)
    launch = max(1000.0, 8.0 * lp)
    while True:
        trunk = float(rng.uniform(2500.0, 10000.0))
        with_splitter = rng.random() < 0.7
        n_splice = int(rng.integers(2, 6))
        n_conn = int(rng.integers(1, 3))
        taken = [0.0, trunk]
        pos = _place(rng, n_splice + n_conn, 0.0, trunk, sep, taken)
        if pos is not None:
            break
    kinds = ["connector"] * n_conn + ["splice"] * n_splice
    rng.shuffle(kinds)
    events = [PointEvent("ODF", "connector", 0.0, float(rng.uniform(0.15, 0.5)),
                         float(rng.uniform(-62.0, -52.0)))]
    for k, (p, kind) in enumerate(zip(pos, kinds)):
        if kind == "connector":
            events.append(PointEvent(f"C{k}", "connector", p, float(rng.uniform(0.1, 0.6)),
                                     float(rng.uniform(-60.0, -42.0))))
        else:
            events.append(PointEvent(f"S{k}", "splice", p, float(rng.uniform(0.05, 0.4))))
    trunk_span = Span("TRUNK", trunk, events=events)
    if with_splitter:
        trunk_span.events.append(PointEvent("FDH", "connector", trunk, float(rng.uniform(0.1, 0.5)),
                                            float(rng.uniform(-60.0, -50.0))))
        ratio = int(rng.choice([4, 8, 16]))
        n_br = int(rng.integers(2, min(ratio, 4) + 1))
        lens = _place(rng, n_br, sep, 5000.0, sep, [0.0])
        while lens is None:
            lens = _place(rng, n_br, sep, 5000.0, sep, [0.0])
        trunk_span.splitter = Splitter("SPL", ratio, port_offsets_db=[float(rng.normal(0.0, 0.12))
                                                                      for _ in range(n_br)])
        trunk_span.children = [Span(f"BR{k}", length, termination=Termination(
            "connector", float(rng.uniform(-60.0, -45.0)))) for k, length in enumerate(lens)]
    else:
        trunk_span.termination = Termination("connector", float(rng.uniform(-60.0, -45.0)))
    link = Link("random", trunk_span, launch_cable_m=launch)
    link.validate()
    return link


def worst_loss_db(link: Link, wl: float) -> float:
    exp = link.expected_events(wl)
    cum = 0.0
    worst = 0.0
    for e in exp:
        if e.loss_db is not None:
            cum += e.loss_db
        worst = max(worst, cum)
    alpha = physics.attenuation_db_km(wl) / 1000.0
    extent = max(s + sp.length_m for sp, s in link.iter_spans()) - link.launch_cable_m
    return worst + alpha * extent


def category(cl) -> str:
    if "splitter" in cl.kinds:
        return "splitter cluster"
    if "end" in cl.kinds:
        return "branch/link end"
    if cl.reflective:
        return "connector"
    return "splice"


def summarise(values: List[float]) -> Dict[str, Optional[float]]:
    if not values:
        return {"n": 0, "median": None, "p95_abs": None, "max_abs": None}
    a = np.asarray(values, dtype=float)
    return {"n": int(a.size), "median": round(float(np.median(a)), 4),
            "p95_abs": round(float(np.percentile(np.abs(a), 95)), 4),
            "max_abs": round(float(np.max(np.abs(a))), 4)}


def run(n: int, seed: int) -> Dict:
    rng = np.random.default_rng(seed)
    truth_count: Dict[str, int] = defaultdict(int)
    found_count: Dict[str, int] = defaultdict(int)
    pos_err: List[float] = []
    loss_err: Dict[str, List[float]] = defaultdict(list)
    refl_err: List[float] = []
    refl_sat = 0
    false_pos = 0
    by_pulse: Dict[float, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    traces = 0
    skipped = 0
    while traces < n:
        pulse = float(rng.choice(PULSES_NS))
        wl = float(rng.choice(WAVELENGTHS))
        link = random_link(rng, pulse)
        dr = physics.dynamic_range_db(wl, pulse, 180.0)
        if worst_loss_db(link, wl) > dr - 8.0:
            skipped += 1
            continue
        trace = simulate_trace(link, wl, pulse, averaging_s=180.0, sample_spacing_m=2.0,
                               seed=int(rng.integers(0, 2 ** 31 - 1)))
        res = analyze(trace)
        clusters = cluster_expected(link.expected_events(wl), 1.5 * res.pulse_length_m)
        measured = [e for e in res.events if e.position_m >= link.launch_cable_m - 20.0]

        def tol(cl):
            t = 20.0 + physics.distance_uncertainty_m(cl.position_m, res.sample_spacing_m)
            return t if cl.reflective else t + 0.25 * res.pulse_length_m

        pairs, _, extra = align(clusters, measured, tol)
        matched = {ci: ej for ci, ej in pairs}
        traces += 1
        for ci, cl in enumerate(clusters):
            cat = category(cl)
            counted = cl.reflective or (cl.loss_db is not None and cl.loss_db >= MIN_VISIBLE_STEP_DB)
            if counted:
                truth_count[cat] += 1
                by_pulse[pulse]["truth"] += 1
                if ci in matched:
                    found_count[cat] += 1
                    by_pulse[pulse]["found"] += 1
            if ci in matched:
                ev = measured[matched[ci]]
                pos_err.append(ev.position_m - cl.position_m)
                if ev.loss_db is not None and cl.loss_db is not None:
                    loss_err[cat].append(ev.loss_db - cl.loss_db)
                dom = cl.dominant
                if dom is not None and ev.reflectance_db is not None:
                    if ev.saturated:
                        refl_sat += 1
                    else:
                        refl_err.append(ev.reflectance_db - dom.apparent_reflectance_db)
        false_pos += len(extra)
        by_pulse[pulse]["false_positives"] += len(extra)
        by_pulse[pulse]["traces"] += 1
    all_loss = [v for vals in loss_err.values() for v in vals]
    recall = {k: round(found_count[k] / truth_count[k], 4) for k in truth_count}
    total_truth = sum(truth_count.values())
    total_found = sum(found_count.values())
    return {
        "config": {"traces": traces, "seed": seed, "skipped_links": skipped, "wavelengths_nm": list(WAVELENGTHS),
                   "pulse_widths_ns": list(PULSES_NS), "sample_spacing_m": 2.0, "averaging_s": 180.0,
                   "min_visible_step_db": MIN_VISIBLE_STEP_DB},
        "detection": {"truth_events": total_truth, "detected": total_found,
                      "recall_overall": round(total_found / total_truth, 4),
                      "recall_by_category": recall, "truth_by_category": dict(truth_count),
                      "false_positives": false_pos,
                      "false_positives_per_trace": round(false_pos / traces, 4)},
        "by_pulse_width_ns": {f"{p:g}": {
            "recall": round(v["found"] / max(v["truth"], 1), 4),
            "false_positives_per_trace": round(v["false_positives"] / max(v["traces"], 1), 4),
            "traces": v["traces"]} for p, v in sorted(by_pulse.items())},
        "position_error_m": summarise(pos_err),
        "loss_error_db": summarise(all_loss),
        "loss_error_db_by_category": {k: summarise(v) for k, v in sorted(loss_err.items())},
        "reflectance_error_db": summarise(refl_err),
        "saturated_peaks_excluded_from_reflectance": refl_sat,
        "_raw": {"position_error_m": pos_err, "loss_error_db": all_loss, "reflectance_error_db": refl_err},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=300, help="number of traces")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default="results/benchmark.json")
    ap.add_argument("--plot", default="results/benchmark.png")
    args = ap.parse_args()
    t0 = time.time()
    out = run(args.n, args.seed)
    print(f"benchmark finished in {time.time() - t0:.1f} s", file=sys.stderr)
    raw = out.pop("_raw")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=2)
        fh.write("\n")
    if args.plot:
        from ponotdr.plots import plot_benchmark
        plot_benchmark(raw, args.plot, title=f"Analyzer benchmark, {out['config']['traces']} random traces")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
