"""Optical network model: a tree of fibre spans with point events and splitters."""
from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

from . import physics

EVENT_KINDS = ("connector", "splice", "bend", "other")
TERMINATION_DEFAULT_REFLECTANCE = {"connector": -50.0, "apc": -65.0, "absorbing": -75.0}


@dataclass
class PointEvent:
    """A localised loss and/or reflection inside a span.

    ``loss_db`` is the true one-way insertion loss (at 1550 nm for bends).
    ``bsc_step_db`` is the change of backscatter coefficient across the joint
    (after minus before, 10 log domain); it makes a splice look lossier or
    gainier than it is, depending on the direction of measurement.
    """

    name: str
    kind: str
    position_m: float
    loss_db: float = 0.0
    reflectance_db: Optional[float] = None
    bsc_step_db: float = 0.0
    bend_decade_nm: float = 250.0

    def loss_at(self, wavelength_nm: float) -> float:
        if self.kind == "bend":
            return self.loss_db * 10.0 ** ((wavelength_nm - 1550.0) / self.bend_decade_nm)
        return self.loss_db

    def apparent_loss_at(self, wavelength_nm: float) -> float:
        """Loss an OTDR reports for this joint (true loss minus half the backscatter step)."""
        return self.loss_at(wavelength_nm) - 0.5 * self.bsc_step_db


@dataclass
class Splitter:
    name: str
    ratio: int
    excess_loss_db: Optional[float] = None
    port_offsets_db: List[float] = field(default_factory=list)

    def excess(self) -> float:
        if self.excess_loss_db is not None:
            return self.excess_loss_db
        return physics.splitter_excess_db(self.ratio)

    def branch_loss_db(self, k: int) -> float:
        off = self.port_offsets_db[k] if k < len(self.port_offsets_db) else 0.0
        return 10.0 * math.log10(self.ratio) + self.excess() + off


@dataclass
class Termination:
    kind: str = "connector"  # open | connector | apc | absorbing
    reflectance_db: Optional[float] = None

    def reflectance(self, group_index: float) -> float:
        if self.reflectance_db is not None:
            return self.reflectance_db
        if self.kind == "open":
            return physics.fresnel_reflectance_db(group_index)
        return TERMINATION_DEFAULT_REFLECTANCE[self.kind]


@dataclass
class Span:
    name: str
    length_m: float
    events: List[PointEvent] = field(default_factory=list)
    attenuation_scale: float = 1.0
    splitter: Optional[Splitter] = None
    children: List["Span"] = field(default_factory=list)
    termination: Optional[Termination] = None

    def validate(self) -> None:
        if self.length_m <= 0:
            raise ValueError(f"span {self.name}: length must be positive")
        for ev in self.events:
            if not 0.0 <= ev.position_m <= self.length_m + 1e-9:
                raise ValueError(f"span {self.name}: event {ev.name} outside the span")
            if ev.kind not in EVENT_KINDS:
                raise ValueError(f"event {ev.name}: unknown kind {ev.kind!r}")
        if len(self.children) > 1:
            if self.splitter is None:
                raise ValueError(f"span {self.name}: several children require a splitter")
            if len(self.children) > self.splitter.ratio:
                raise ValueError(f"span {self.name}: more children than splitter ports")
        for ch in self.children:
            ch.validate()


@dataclass
class Link:
    name: str
    root: Span
    launch_cable_m: float = 0.0
    group_index: float = physics.DEFAULT_GROUP_INDEX
    description: str = ""

    def validate(self) -> None:
        self.root.validate()
        names = [s.name for s, _ in self.iter_spans()]
        if len(set(names)) != len(names):
            raise ValueError("span names must be unique")

    def iter_spans(self) -> Iterator[Tuple[Span, float]]:
        """Yield (span, start distance on the OTDR trace) depth-first.

        Distances are measured from the OTDR port, so they include the launch cable.
        """
        stack = [(self.root, self.launch_cable_m)]
        while stack:
            span, start = stack.pop()
            yield span, start
            for ch in reversed(span.children):
                stack.append((ch, start + span.length_m))

    def find_span(self, name: str) -> Span:
        for s, _ in self.iter_spans():
            if s.name == name:
                return s
        raise KeyError(name)

    def span_start_m(self, name: str) -> float:
        for s, start in self.iter_spans():
            if s.name == name:
                return start
        raise KeyError(name)

    def locate(self, position_m: float) -> List[Tuple[Span, float]]:
        """Spans that contain a trace distance, with the offset into each span.

        Several spans are returned when parallel PON branches overlap at that distance.
        """
        hits: List[Tuple[Span, float]] = []
        for span, start in self.iter_spans():
            if start - 1e-6 <= position_m <= start + span.length_m + 1e-6:
                hits.append((span, position_m - start))
        return hits

    def leaf_paths(self) -> List[List[Span]]:
        out: List[List[Span]] = []

        def rec(span: Span, path: List[Span]) -> None:
            path = path + [span]
            if not span.children:
                out.append(path)
            for ch in span.children:
                rec(ch, path)

        rec(self.root, [])
        return out

    # --------------------------------------------------------- expectations
    def backscatter_shares(self, position_m: float, wavelength_nm: float) -> Dict[str, float]:
        """Relative backscatter power (linear) of every span lit at a trace distance.

        Mirrors the forward model of the simulator: parallel PON branches add in power on
        the common distance axis, each weighted by ``10 ** (-A/5 + B/10)``.
        """
        alpha = physics.attenuation_db_km(wavelength_nm) / 1000.0
        out: Dict[str, float] = {}

        def rec(span: Span, z0: float, loss_in: float, bsc_in: float) -> None:
            u = position_m - z0
            end_loss = loss_in + alpha * span.attenuation_scale * span.length_m \
                + sum(e.loss_at(wavelength_nm) for e in span.events)
            end_bsc = bsc_in + sum(e.bsc_step_db for e in span.events)
            if 0.0 <= u <= span.length_m:
                loss = loss_in + alpha * span.attenuation_scale * u + sum(
                    e.loss_at(wavelength_nm) for e in span.events if e.position_m <= u)
                bsc = bsc_in + sum(e.bsc_step_db for e in span.events if e.position_m <= u)
                out[span.name] = 10.0 ** (-loss / 5.0 + bsc / 10.0)
            z1 = z0 + span.length_m
            for k, child in enumerate(span.children):
                branch = span.splitter.branch_loss_db(k) if span.splitter else 0.0
                rec(child, z1, end_loss + branch, end_bsc)

        rec(self.root, self.launch_cable_m, alpha * self.launch_cable_m, 0.0)
        return out

    def share_at(self, span_name: str, position_m: float, wavelength_nm: float) -> float:
        """Fraction of the displayed backscatter power that belongs to *span_name*."""
        shares = self.backscatter_shares(position_m, wavelength_nm)
        total = sum(shares.values())
        return shares.get(span_name, 0.0) / total if total > 0.0 else 1.0

    def expected_events(self, wavelength_nm: float = 1550.0) -> List["ExpectedEvent"]:
        """Events an OTDR should display for this design, in trace terms.

        ``loss_db`` is the *apparent* trace step (diluted by the share of the branch,
        corrected for backscatter steps); ``true_loss_db`` is the physical insertion loss.
        ``reflectance_db`` is the true reflectance, ``apparent_reflectance_db`` what the
        trace shows relative to the summed backscatter of all lit branches.
        """
        out: List[ExpectedEvent] = []
        for span, start in self.iter_spans():
            for ev in span.events:
                z = start + ev.position_m
                # evaluate the share just inside the span so that an event at either end
                # is weighted by the light that actually reaches it
                z_eval = start + min(max(ev.position_m, 1e-3), span.length_m - 1e-3)
                share = self.share_at(span.name, z_eval, wavelength_nm)
                apparent = physics.dilute_loss_db(ev.apparent_loss_at(wavelength_nm), share)
                refl = ev.reflectance_db
                out.append(ExpectedEvent(
                    name=ev.name, kind=ev.kind, position_m=z, loss_db=apparent,
                    true_loss_db=ev.loss_at(wavelength_nm), reflectance_db=refl,
                    apparent_reflectance_db=None if refl is None else refl + 10.0 * math.log10(share),
                    span=span.name, share=share))
            z_end = start + span.length_m
            if span.children:
                sp = span.splitter
                if sp is not None:
                    drop = -5.0 * math.log10(sum(
                        10.0 ** (-sp.branch_loss_db(k) / 5.0) for k in range(len(span.children))))
                    out.append(ExpectedEvent(
                        name=sp.name, kind="splitter", position_m=z_end, loss_db=drop,
                        true_loss_db=10.0 * math.log10(sp.ratio) + sp.excess(),
                        reflectance_db=None, apparent_reflectance_db=None,
                        span=span.name, share=1.0))
            else:
                term = span.termination or Termination()
                refl = term.reflectance(self.group_index)
                share = self.share_at(span.name, z_end - 1e-3, wavelength_nm)
                step = None if share >= 0.999 else -5.0 * math.log10(1.0 - share)
                out.append(ExpectedEvent(
                    name=f"{span.name}-end", kind="end", position_m=z_end, loss_db=step,
                    true_loss_db=None, reflectance_db=refl,
                    apparent_reflectance_db=refl + 10.0 * math.log10(share),
                    span=span.name, share=share))
        out.sort(key=lambda e: (e.position_m, e.kind == "end"))
        return out

    # ------------------------------------------------------------------ JSON
    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "description": self.description,
                "launch_cable_m": self.launch_cable_m, "group_index": self.group_index,
                "root": _span_to_dict(self.root)}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Link":
        link = cls(name=d["name"], root=_span_from_dict(d["root"]),
                   launch_cable_m=float(d.get("launch_cable_m", 0.0)),
                   group_index=float(d.get("group_index", physics.DEFAULT_GROUP_INDEX)),
                   description=d.get("description", ""))
        link.validate()
        return link

    def copy(self) -> "Link":
        return copy.deepcopy(self)


@dataclass
class ExpectedEvent:
    """An event as the design predicts it on the OTDR trace."""

    name: str
    kind: str
    position_m: float
    loss_db: Optional[float]               # apparent trace step
    true_loss_db: Optional[float]          # physical insertion loss
    reflectance_db: Optional[float]        # true reflectance
    apparent_reflectance_db: Optional[float]
    span: str
    share: float = 1.0

    @property
    def reflective(self) -> bool:
        return self.reflectance_db is not None


def _drop_none(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


def _span_to_dict(s: Span) -> Dict[str, Any]:
    d: Dict[str, Any] = {"name": s.name, "length_m": s.length_m}
    if s.attenuation_scale != 1.0:
        d["attenuation_scale"] = s.attenuation_scale
    d["events"] = [_drop_none({
        "name": e.name, "kind": e.kind, "position_m": e.position_m, "loss_db": e.loss_db,
        "reflectance_db": e.reflectance_db,
        "bsc_step_db": e.bsc_step_db or None,
        "bend_decade_nm": e.bend_decade_nm if e.kind == "bend" else None}) for e in s.events]
    if s.splitter is not None:
        d["splitter"] = _drop_none({"name": s.splitter.name, "ratio": s.splitter.ratio,
                                    "excess_loss_db": s.splitter.excess_loss_db,
                                    "port_offsets_db": s.splitter.port_offsets_db or None})
    if s.termination is not None:
        d["termination"] = _drop_none({"kind": s.termination.kind,
                                       "reflectance_db": s.termination.reflectance_db})
    if s.children:
        d["children"] = [_span_to_dict(c) for c in s.children]
    return d


def _span_from_dict(d: Dict[str, Any]) -> Span:
    events = [PointEvent(name=e["name"], kind=e["kind"], position_m=float(e["position_m"]),
                         loss_db=float(e.get("loss_db", 0.0)),
                         reflectance_db=e.get("reflectance_db"),
                         bsc_step_db=float(e.get("bsc_step_db", 0.0)),
                         bend_decade_nm=float(e.get("bend_decade_nm", 250.0)))
              for e in d.get("events", [])]
    sp = d.get("splitter")
    splitter = Splitter(name=sp["name"], ratio=int(sp["ratio"]),
                        excess_loss_db=sp.get("excess_loss_db"),
                        port_offsets_db=list(sp.get("port_offsets_db", []))) if sp else None
    t = d.get("termination")
    term = Termination(kind=t.get("kind", "connector"), reflectance_db=t.get("reflectance_db")) if t else None
    kids = [_span_from_dict(c) for c in d.get("children", [])]
    return Span(name=d["name"], length_m=float(d["length_m"]), events=events,
                attenuation_scale=float(d.get("attenuation_scale", 1.0)),
                splitter=splitter, children=kids, termination=term)


def load_link(path: str) -> Link:
    with open(path, "r", encoding="utf-8") as fh:
        return Link.from_dict(json.load(fh))


def save_link(link: Link, path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(link.to_dict(), fh, indent=2)
        fh.write("\n")
