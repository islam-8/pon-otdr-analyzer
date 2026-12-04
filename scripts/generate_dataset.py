#!/usr/bin/env python3
"""Regenerate every trace CSV of the shipped dataset from the scenario files.

The scenario JSON files in ``data/scenarios`` are the single source of truth: each one lists
modifications of the reference design and the acquisitions (wavelength, pulse width, averaging,
sampling, noise seed).  Running this script is deterministic for a given NumPy version.

Usage:  PYTHONPATH=src python scripts/generate_dataset.py [--out data/traces]
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))

from ponotdr.scenario import load_scenario, run_scenario  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenarios", default=os.path.join(ROOT, "data", "scenarios"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "traces"))
    args = ap.parse_args()
    files = sorted(glob.glob(os.path.join(args.scenarios, "*.json")))
    if not files:
        print(f"no scenario files in {args.scenarios}", file=sys.stderr)
        return 2
    total = 0
    for path in files:
        scenario = load_scenario(path)
        written = run_scenario(scenario, args.out)
        total += len(written)
        print(f"{scenario.name:<20} {len(written)} traces")
    print(f"{total} traces written to {os.path.normpath(args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
