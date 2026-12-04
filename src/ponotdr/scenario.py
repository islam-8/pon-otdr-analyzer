"""Reproducible test scenarios.

A scenario file is JSON.  ``design`` is the reference (as-designed) network that the audit
compares against; ``modifications`` turn it into the hidden as-built network (faults, bends,
bad splices) that the simulator measures; ``acquisitions`` list the OTDR settings and noise
seeds.  ``expected`` records the audit outcome the scenario is designed to provoke so that the
shipped dataset is self-verifying.

Supported modification operations
---------------------------------
``add_event``      {"op", "span", "event": {...PointEvent fields...}}
``set_event``      {"op", "event": "<name>", "set": {"loss_db": 1.4, "reflectance_db": -34}}
``cut_span``       {"op", "span", "at_m"}  fibre break: everything beyond ``at_m`` is lost and
                   the span ends in an open (Fresnel-reflecting) fibre end
``set_attenuation`` {"op", "span", "scale": 1.4}
``set_splitter``   {"op", "span", "set": {"excess_loss_db": 4.2}}
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .link import Link, PointEvent, Termination, load_link
from .simulator import simulate_trace
from .trace import Trace


@dataclass
class Acquisition:
    wavelength_nm: float
    pulse_width_ns: float
    averaging_s: float = 180.0
    sample_spacing_m: float = 2.0
    seed: int = 0


@dataclass
class Scenario:
    name: str
    description: str
    design: str
    modifications: List[Dict[str, Any]] = field(default_factory=list)
    acquisitions: List[Acquisition] = field(default_factory=list)
    expected: Dict[str, Any] = field(default_factory=dict)
    base_dir: str = "."

    def design_path(self) -> str:
        return os.path.normpath(os.path.join(self.base_dir, self.design))


def load_scenario(path: str) -> Scenario:
    with open(path, "r", encoding="utf-8") as fh:
        d = json.load(fh)
    return Scenario(
        name=d["name"], description=d.get("description", ""), design=d["design"],
        modifications=list(d.get("modifications", [])),
        acquisitions=[Acquisition(**a) for a in d["acquisitions"]],
        expected=dict(d.get("expected", {})), base_dir=os.path.dirname(os.path.abspath(path)))


def _find_event(link: Link, name: str):
    for span, _ in link.iter_spans():
        for ev in span.events:
            if ev.name == name:
                return span, ev
    raise KeyError(f"event {name!r} not found in the design")


def apply_modifications(link: Link, mods: List[Dict[str, Any]]) -> Link:
    """Return a modified deep copy of *link* (the as-built network)."""
    out = link.copy()
    for m in mods:
        op = m["op"]
        if op == "add_event":
            span = out.find_span(m["span"])
            e = m["event"]
            span.events.append(PointEvent(
                name=e["name"], kind=e["kind"], position_m=float(e["position_m"]),
                loss_db=float(e.get("loss_db", 0.0)), reflectance_db=e.get("reflectance_db"),
                bsc_step_db=float(e.get("bsc_step_db", 0.0)),
                bend_decade_nm=float(e.get("bend_decade_nm", 250.0))))
            span.events.sort(key=lambda x: x.position_m)
        elif op == "set_event":
            _, ev = _find_event(out, m["event"])
            for key, value in m["set"].items():
                if not hasattr(ev, key):
                    raise ValueError(f"unknown event field {key!r}")
                setattr(ev, key, value)
        elif op == "cut_span":
            span = out.find_span(m["span"])
            at = float(m["at_m"])
            if not 0.0 < at < span.length_m:
                raise ValueError(f"cut position {at} outside span {span.name}")
            span.length_m = at
            span.events = [e for e in span.events if e.position_m <= at]
            span.children = []
            span.splitter = None
            span.termination = Termination(kind="open")
        elif op == "set_splitter":
            span = out.find_span(m["span"])
            if span.splitter is None:
                raise ValueError(f"span {span.name} has no splitter")
            for key, value in m["set"].items():
                if not hasattr(span.splitter, key):
                    raise ValueError(f"unknown splitter field {key!r}")
                setattr(span.splitter, key, value)
        elif op == "set_attenuation":
            out.find_span(m["span"]).attenuation_scale = float(m["scale"])
        else:
            raise ValueError(f"unknown scenario operation {op!r}")
    out.validate()
    return out


def build_as_built(scenario: Scenario) -> Link:
    return apply_modifications(load_link(scenario.design_path()), scenario.modifications)


def trace_filename(scenario: Scenario, acq: Acquisition) -> str:
    return f"{scenario.name}_{acq.wavelength_nm:g}nm.csv"


def run_scenario(scenario: Scenario, out_dir: str) -> List[str]:
    """Simulate every acquisition of *scenario* and write the traces as CSV files."""
    os.makedirs(out_dir, exist_ok=True)
    as_built = build_as_built(scenario)
    written: List[str] = []
    for acq in scenario.acquisitions:
        trace: Trace = simulate_trace(
            as_built, acq.wavelength_nm, acq.pulse_width_ns, averaging_s=acq.averaging_s,
            sample_spacing_m=acq.sample_spacing_m, seed=acq.seed,
            label=f"{scenario.name} {acq.wavelength_nm:g} nm")
        trace.extra["scenario"] = scenario.name
        path = os.path.join(out_dir, trace_filename(scenario, acq))
        trace.to_csv(path)
        written.append(path)
    return written
