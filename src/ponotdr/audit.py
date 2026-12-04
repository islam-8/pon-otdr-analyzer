"""Design-aware acceptance audit of OTDR traces for a PON optical distribution network.

The audit compares the events measured on one or more traces (one per wavelength) with the
events the design predicts, and produces a verdict with located, explained findings.

Engineering notes
-----------------
* **Resolution.**  Design events closer than ``1.5 * Lp`` cannot be told apart on a trace
  (dead zones); they are merged into a *cluster* and judged together.
* **Alignment.**  Clusters and measured events are matched by dynamic programming
  (minimum-cost monotonic alignment) so that one missing or extra event never shifts the
  matching of its neighbours.
* **PON backscatter sharing.**  After a splitter the trace shows the *sum* of all lit
  branches.  Events in a branch are diluted and reflection peaks are measured against the
  summed backscatter; the design's forward model supplies the share so measured values can
  be compared exactly and converted back to true branch values.
* **Bend or splice.**  A macrobend loses much more at 1625 nm than at 1310/1550 nm, a splice
  or connector does not; an unexpected loss is classified from its wavelength signature.
* **Break localisation.**  A missing branch end together with an unexpected strong
  reflection inside the same span is reported as a fibre break at that distance.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import physics
from .analyzer import AnalysisResult, Event
from .link import ExpectedEvent, Link, Span

SEVERITIES = ("INFO", "WARN", "FAIL")
_RANK = {s: i for i, s in enumerate(SEVERITIES)}
_ATTEN_LIMITS = {1310.0: 0.40, 1490.0: 0.28, 1550.0: 0.26, 1625.0: 0.30, 1650.0: 0.32}
_OPERATING_WAVELENGTHS = (1310.0, 1490.0)


@dataclass
class Limits:
    """Acceptance limits (typical operator values for a GPON ODN, adjustable)."""

    splice_loss_max_db: float = 0.30
    splice_loss_warn_db: float = 0.15
    connector_loss_max_db: float = 0.50
    connector_loss_warn_db: float = 0.35
    reflectance_upc_max_db: float = -45.0
    reflectance_apc_max_db: float = -55.0
    reflectance_degraded_db: float = 8.0      # worse than design by this much is a warning
    splitter_tolerance_db: float = 1.0
    end_step_tolerance_db: float = 0.4
    unexpected_loss_fail_db: float = 0.30
    unexpected_reflection_fail_db: float = -35.0
    attenuation_max_db_km: Dict[float, float] = field(default_factory=lambda: dict(_ATTEN_LIMITS))
    attenuation_warn_margin_db_km: float = 0.02
    min_section_check_m: float = 1500.0
    position_tolerance_m: float = 20.0
    bend_min_delta_db: float = 0.10
    bend_min_relative: float = 0.30
    odn_class: str = "B+"
    odn_warn_margin_db: float = 1.0
    detection_limit_db: float = 0.05          # smallest step the analyser reports
    unresolvable_below_db: float = 0.12       # expected steps below this may legitimately go unseen

    def attenuation_limit(self, wavelength_nm: float) -> float:
        keys = sorted(self.attenuation_max_db_km)
        return float(np.interp(wavelength_nm, keys, [self.attenuation_max_db_km[k] for k in keys]))


@dataclass
class Finding:
    severity: str
    code: str
    message: str
    wavelength_nm: Optional[float] = None
    element: str = ""
    position_m: Optional[float] = None
    location: str = ""
    measured: Optional[float] = None
    expected: Optional[float] = None
    limit: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        def r(v: Optional[float]) -> Optional[float]:
            return None if v is None else round(float(v), 3)
        return {"severity": self.severity, "code": self.code, "message": self.message,
                "wavelength_nm": self.wavelength_nm, "element": self.element,
                "position_m": None if self.position_m is None else round(self.position_m, 1),
                "location": self.location, "measured": r(self.measured),
                "expected": r(self.expected), "limit": r(self.limit)}


@dataclass
class Row:
    """One line of the event table."""

    wavelength_nm: float
    element: str
    expected_position_m: Optional[float]
    measured_position_m: Optional[float]
    expected_loss_db: Optional[float]
    measured_loss_db: Optional[float]
    expected_reflectance_db: Optional[float]
    measured_reflectance_db: Optional[float]
    saturated: bool
    status: str

    def to_dict(self) -> Dict[str, Any]:
        def r(v: Optional[float], nd: int = 2) -> Optional[float]:
            return None if v is None else round(float(v), nd)
        return {"wavelength_nm": self.wavelength_nm, "element": self.element,
                "expected_position_m": r(self.expected_position_m, 1),
                "measured_position_m": r(self.measured_position_m, 1),
                "expected_loss_db": r(self.expected_loss_db, 3),
                "measured_loss_db": r(self.measured_loss_db, 3),
                "expected_reflectance_db": r(self.expected_reflectance_db, 1),
                "measured_reflectance_db": r(self.measured_reflectance_db, 1),
                "saturated": self.saturated, "status": self.status}


@dataclass
class BudgetRow:
    wavelength_nm: float
    leaf: str
    nominal_db: float
    estimated_db: float
    class_max_db: float
    class_min_db: float
    status: str

    @property
    def margin_db(self) -> float:
        return self.class_max_db - self.estimated_db

    def to_dict(self) -> Dict[str, Any]:
        return {"wavelength_nm": self.wavelength_nm, "leaf": self.leaf,
                "nominal_db": round(self.nominal_db, 2), "estimated_db": round(self.estimated_db, 2),
                "class_max_db": self.class_max_db, "margin_db": round(self.margin_db, 2),
                "status": self.status}


# ---------------------------------------------------------------------------- clustering
@dataclass
class _Cluster:
    members: List[ExpectedEvent]

    @property
    def position_m(self) -> float:
        return self.members[0].position_m

    @property
    def name(self) -> str:
        return " + ".join(m.name for m in self.members)

    @property
    def kinds(self) -> set:
        return {m.kind for m in self.members}

    @property
    def reflective(self) -> bool:
        return any(m.reflective for m in self.members)

    @property
    def loss_db(self) -> Optional[float]:
        vals = [m.loss_db for m in self.members if m.loss_db is not None]
        return float(sum(vals)) if vals else None

    @property
    def dominant(self) -> Optional[ExpectedEvent]:
        refl = [m for m in self.members if m.reflective]
        return max(refl, key=lambda m: m.apparent_reflectance_db) if refl else None

    @property
    def spans(self) -> List[str]:
        return [m.span for m in self.members]


def cluster_expected(events: Sequence[ExpectedEvent], merge_m: float) -> List[_Cluster]:
    """Group design events that are too close to be resolved on a trace."""
    clusters: List[_Cluster] = []
    for ev in sorted(events, key=lambda e: e.position_m):
        if clusters and ev.position_m - clusters[-1].members[-1].position_m <= merge_m:
            clusters[-1].members.append(ev)
        else:
            clusters.append(_Cluster([ev]))
    return clusters


def _is_reflective(ev: Event) -> bool:
    return ev.kind in ("reflective", "end") and ev.reflectance_db is not None


def _compatible(cl: _Cluster, ev: Event) -> bool:
    if cl.reflective:
        return _is_reflective(ev) or ev.kind == "end" or (cl.kinds == {"end"} and ev.kind == "loss")
    return ev.kind == "loss"


def align(clusters: Sequence[_Cluster], measured: Sequence[Event], tol_of) -> Tuple[
        List[Tuple[int, int]], List[int], List[int]]:
    """Minimum-cost monotonic alignment of design clusters and measured events.

    Returns ``(pairs, missing_cluster_indices, extra_event_indices)``.  A pair costs
    ``distance / tolerance`` (below 1), a miss or an extra event costs 1, so a match is always
    preferred when it is within tolerance and compatible.
    """
    n, m = len(clusters), len(measured)
    inf = float("inf")
    cost = np.full((n + 1, m + 1), inf)
    move: Dict[Tuple[int, int], str] = {}
    cost[0, 0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            best, mv = inf, ""
            if i > 0 and cost[i - 1, j] + 1.0 < best:
                best, mv = cost[i - 1, j] + 1.0, "miss"
            if j > 0 and cost[i, j - 1] + 1.0 < best:
                best, mv = cost[i, j - 1] + 1.0, "extra"
            if i > 0 and j > 0:
                cl, ev = clusters[i - 1], measured[j - 1]
                d = abs(ev.position_m - cl.position_m)
                tol = tol_of(cl)
                if d <= tol and _compatible(cl, ev) and cost[i - 1, j - 1] + d / tol < best:
                    best, mv = cost[i - 1, j - 1] + d / tol, "match"
            cost[i, j], move[(i, j)] = best, mv
    pairs: List[Tuple[int, int]] = []
    missing: List[int] = []
    extra: List[int] = []
    i, j = n, m
    while i > 0 or j > 0:
        mv = move[(i, j)]
        if mv == "match":
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif mv == "miss":
            missing.append(i - 1)
            i -= 1
        else:
            extra.append(j - 1)
            j -= 1
    pairs.reverse()
    missing.reverse()
    extra.reverse()
    return pairs, missing, extra


@dataclass
class AuditReport:
    design: str
    wavelengths: List[float]
    findings: List[Finding]
    rows: List[Row]
    budget: List[BudgetRow]
    results: Dict[float, AnalysisResult]
    limits: Limits

    @property
    def verdict(self) -> str:
        top = max((_RANK[f.severity] for f in self.findings), default=0)
        return {0: "PASS", 1: "WARN", 2: "FAIL"}[top]

    def counts(self) -> Dict[str, int]:
        out = {s: 0 for s in SEVERITIES}
        for f in self.findings:
            out[f.severity] += 1
        return out

    def codes(self, minimum: str = "WARN") -> List[str]:
        return sorted({f.code for f in self.findings if _RANK[f.severity] >= _RANK[minimum]})

    def to_dict(self) -> Dict[str, Any]:
        return {"design": self.design, "wavelengths_nm": self.wavelengths,
                "verdict": self.verdict, "counts": self.counts(),
                "findings": [f.to_dict() for f in self.findings],
                "events": [r.to_dict() for r in self.rows],
                "odn_budget": [b.to_dict() for b in self.budget],
                "analysis": {f"{wl:g}": res.to_dict() for wl, res in self.results.items()}}

    def to_markdown(self) -> str:
        c = self.counts()
        lines = [f"# OTDR acceptance audit: {self.design}", "",
                 f"**Verdict: {self.verdict}** ({c['FAIL']} FAIL, {c['WARN']} WARN, {c['INFO']} INFO)  ",
                 "Wavelengths: " + ", ".join(f"{w:g} nm" for w in self.wavelengths), ""]
        lines += ["## Findings", ""]
        if not self.findings:
            lines += ["No findings.", ""]
        else:
            lines += ["| Severity | Code | Where | Wavelength | Finding |", "|---|---|---|---|---|"]
            for f in self.findings:
                where = f.location or (f.element or "-")
                wl = "all" if f.wavelength_nm is None else f"{f.wavelength_nm:g} nm"
                lines.append(f"| {f.severity} | {f.code} | {where} | {wl} | {f.message} |")
            lines.append("")
        for wl in self.wavelengths:
            lines += [f"## Event table, {wl:g} nm", "",
                      "| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] "
                      "| Exp. refl. [dB] | Meas. refl. [dB] | Status |", "|---|---|---|---|---|---|---|---|"]
            for r in (x for x in self.rows if x.wavelength_nm == wl):
                def num(v: Optional[float], fmt: str) -> str:
                    return "-" if v is None else format(v, fmt)
                refl = num(r.measured_reflectance_db, ".1f")
                if r.saturated and r.measured_reflectance_db is not None:
                    refl = ">= " + refl
                lines.append(f"| {r.element} | {num(r.expected_position_m, ',.0f')} | "
                             f"{num(r.measured_position_m, ',.0f')} | {num(r.expected_loss_db, '.2f')} | "
                             f"{num(r.measured_loss_db, '.2f')} | {num(r.expected_reflectance_db, '.1f')} | "
                             f"{refl} | {r.status} |")
            lines.append("")
        if self.budget:
            lines += ["## ODN path-loss estimate", "",
                      f"Class {self.limits.odn_class} limit; estimate = design loss plus measured deviations. "
                      "Acceptance applies at the 1310/1490 nm operating wavelengths.", "",
                      "| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |",
                      "|---|---|---|---|---|---|---|"]
            for b in self.budget:
                lines.append(f"| {b.wavelength_nm:g} nm | {b.leaf} | {b.nominal_db:.2f} | {b.estimated_db:.2f} "
                             f"| {b.class_max_db:.0f} | {b.margin_db:.1f} | {b.status} |")
            lines.append("")
        lines += ["## Notes", "",
                  "* Distances are optical distances from the OTDR port. Uncertainty is "
                  "1 m + one sample + 0.034 % of the distance.",
                  "* Events in parallel PON branches are measured against the summed backscatter of "
                  "all lit branches; the audit corrects them with the design's backscatter share.",
                  "* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.", ""]
        return "\n".join(lines)


# ---------------------------------------------------------------------------- auditor
class Auditor:
    """Audit measured traces against a design."""

    def __init__(self, link: Link, limits: Optional[Limits] = None) -> None:
        self.link = link
        self.limits = limits or Limits()

    # ------------------------------------------------------------ helpers
    def _where(self, position_m: float) -> str:
        hits = self.link.locate(position_m)
        if not hits:
            return f"{position_m:,.0f} m"
        trunk = [h for h in hits if h[0].children or h[0] is self.link.root]
        shown = (trunk or hits)[:3]
        text = " / ".join(f"{s.name} +{off:,.0f} m" for s, off in shown)
        return f"{position_m:,.0f} m ({text})"

    def _tol(self, cl: _Cluster, res: AnalysisResult) -> float:
        tol = self.limits.position_tolerance_m + physics.distance_uncertainty_m(
            cl.position_m, res.sample_spacing_m)
        if not cl.reflective:
            tol += 0.25 * res.pulse_length_m
        return tol

    def _reflectance_limit(self, member: ExpectedEvent) -> float:
        lim = self.limits
        return lim.reflectance_apc_max_db if member.reflectance_db <= lim.reflectance_apc_max_db \
            else lim.reflectance_upc_max_db

    # ------------------------------------------------------------ main entry
    def run(self, results: Sequence[AnalysisResult]) -> AuditReport:
        if not results:
            raise ValueError("at least one analysed trace is required")
        ordered = sorted(results, key=lambda r: r.wavelength_nm)
        wls = [r.wavelength_nm for r in ordered]
        if len(set(wls)) != len(wls):
            raise ValueError("each wavelength may be audited only once; got duplicates: "
                             + ", ".join(f"{w:g} nm" for w in wls))
        findings: List[Finding] = []
        rows: List[Row] = []
        unexpected: Dict[float, List[Tuple[Event, Finding]]] = {}
        matched_dev: Dict[float, List[Tuple[_Cluster, float]]] = {}
        for res in ordered:
            f, r, u, dev = self._audit_wavelength(res)
            findings += f
            rows += r
            unexpected[res.wavelength_nm] = u
            matched_dev[res.wavelength_nm] = dev
            findings += self._attenuation(res)
        findings = self._classify_bends(ordered, unexpected, findings)
        budget, budget_findings = self._budget(ordered, matched_dev, unexpected, findings)
        findings += budget_findings
        findings.sort(key=lambda f: (-_RANK[f.severity],
                                     f.position_m if f.position_m is not None else 1e12, f.code))
        return AuditReport(design=self.link.name, wavelengths=[r.wavelength_nm for r in ordered],
                           findings=findings, rows=rows, budget=budget,
                           results={r.wavelength_nm: r for r in ordered}, limits=self.limits)

    # ------------------------------------------------------------ one wavelength
    def _audit_wavelength(self, res: AnalysisResult):
        lim = self.limits
        wl = res.wavelength_nm
        findings: List[Finding] = []
        rows: List[Row] = []
        for w in res.warnings:
            findings.append(Finding("INFO", "ANALYSIS_NOTE", w, wl))
        clusters = cluster_expected(self.link.expected_events(wl), 1.5 * res.pulse_length_m)
        floor_m = self.link.launch_cable_m - lim.position_tolerance_m
        measured = [e for e in res.events if e.position_m >= floor_m]
        pairs, missing, extra = align(clusters, measured, lambda cl: self._tol(cl, res))
        deviations: List[Tuple[_Cluster, float]] = []

        for ci, ej in pairs:
            cl, ev = clusters[ci], measured[ej]
            status, fs, dev = self._check_matched(cl, ev, res)
            findings += fs
            if dev is not None:
                deviations.append((cl, dev))
            dom = cl.dominant
            share = dom.share if dom is not None else 1.0
            r_true = None
            if ev.reflectance_db is not None:
                r_true = ev.reflectance_db - 10.0 * math.log10(share)
            rows.append(Row(wl, cl.name, cl.position_m, ev.position_m, cl.loss_db, ev.loss_db,
                            None if dom is None else dom.reflectance_db, r_true, ev.saturated, status))

        missing_info: List[Tuple[int, Finding]] = []
        for ci in missing:
            cl = clusters[ci]
            exp_loss = cl.loss_db
            if cl.position_m > res.signal_end_m + self._tol(cl, res) and res.noise_floor_db is not None:
                status, f = "INFO", Finding("INFO", "BEYOND_RANGE", f"{cl.name} lies beyond the usable "
                                            "dynamic range of this trace", wl, cl.name, cl.position_m,
                                            self._where(cl.position_m))
            elif not cl.reflective and exp_loss is not None and exp_loss < lim.unresolvable_below_db:
                status, f = "NOT RESOLVED", None      # step below what the noise resolves: design-consistent
            else:
                status, f = "MISSING", Finding(
                    "FAIL", "MISSING_EVENT", f"expected {cl.name} not found on the trace", wl, cl.name,
                    cl.position_m, self._where(cl.position_m))
                missing_info.append((ci, f))
            if f is not None:
                findings.append(f)
            dom = cl.dominant
            rows.append(Row(wl, cl.name, cl.position_m, None, exp_loss, None,
                            None if dom is None else dom.reflectance_db, None, False, status))

        extra_pairs: List[Tuple[Event, Finding]] = []
        for ej in extra:
            ev = measured[ej]
            f = self._unexpected(ev, res)
            findings.append(f)
            extra_pairs.append((ev, f))
            rows.append(Row(wl, "UNEXPECTED", None, ev.position_m, None, ev.loss_db, None,
                            ev.reflectance_db, ev.saturated, "FAIL" if f.severity == "FAIL" else "WARN"))
        findings = self._locate_breaks(findings, missing_info, extra_pairs, clusters, wl, rows)
        return findings, rows, extra_pairs, deviations

    # ------------------------------------------------------------ matched cluster checks
    def _check_matched(self, cl: _Cluster, ev: Event, res: AnalysisResult):
        lim = self.limits
        wl = res.wavelength_nm
        fs: List[Finding] = []
        status = "PASS"
        where = self._where(ev.position_m)
        dev: Optional[float] = None

        def add(sev: str, code: str, msg: str, meas=None, exp=None, limit=None) -> None:
            nonlocal status
            fs.append(Finding(sev, code, msg, wl, cl.name, ev.position_m, where, meas, exp, limit))
            if _RANK[sev] > _RANK["INFO"]:
                status = sev

        kinds = cl.kinds
        exp_loss = cl.loss_db
        if ev.loss_db is not None and exp_loss is not None:
            dev = ev.loss_db - exp_loss
            share = cl.members[0].share
            if "splitter" in kinds:
                if abs(dev) > lim.splitter_tolerance_db:
                    spl = next(m for m in cl.members if m.kind == "splitter")
                    est = spl.true_loss_db + dev
                    add("FAIL", "SPLITTER_LOSS",
                        f"{cl.name}: loss {ev.loss_db:.2f} dB vs design {exp_loss:.2f} dB "
                        f"({dev:+.2f} dB); splitter insertion loss is about {est:.1f} dB vs "
                        f"{spl.true_loss_db:.1f} dB designed", ev.loss_db, exp_loss,
                        exp_loss + lim.splitter_tolerance_db)
            elif kinds <= {"connector"}:
                true_loss = physics.undilute_loss_db(ev.loss_db, share) or ev.loss_db
                if true_loss > lim.connector_loss_max_db:
                    add("FAIL", "CONNECTOR_LOSS", f"{cl.name}: connector loss {true_loss:.2f} dB exceeds "
                        f"{lim.connector_loss_max_db:.2f} dB (design {cl.members[0].true_loss_db:.2f} dB)",
                        true_loss, cl.members[0].true_loss_db, lim.connector_loss_max_db)
                elif true_loss > lim.connector_loss_warn_db:
                    add("WARN", "CONNECTOR_LOSS", f"{cl.name}: connector loss {true_loss:.2f} dB is above "
                        f"{lim.connector_loss_warn_db:.2f} dB", true_loss, cl.members[0].true_loss_db,
                        lim.connector_loss_warn_db)
            elif kinds <= {"splice", "bend", "other"}:
                true_loss = physics.undilute_loss_db(ev.loss_db, share) or ev.loss_db
                if true_loss > lim.splice_loss_max_db:
                    add("FAIL", "SPLICE_LOSS", f"{cl.name}: splice loss {true_loss:.2f} dB exceeds "
                        f"{lim.splice_loss_max_db:.2f} dB (design {cl.members[0].true_loss_db:.2f} dB)",
                        true_loss, cl.members[0].true_loss_db, lim.splice_loss_max_db)
                elif true_loss > lim.splice_loss_warn_db:
                    add("WARN", "SPLICE_LOSS", f"{cl.name}: splice loss {true_loss:.2f} dB is above "
                        f"{lim.splice_loss_warn_db:.2f} dB", true_loss, cl.members[0].true_loss_db,
                        lim.splice_loss_warn_db)
            elif kinds == {"end"}:
                if abs(dev) > lim.end_step_tolerance_db:
                    add("WARN", "BRANCH_END_STEP",
                        f"{cl.name}: backscatter step at the branch end is {ev.loss_db:.2f} dB, the "
                        f"design predicts {exp_loss:.2f} dB (branch imbalance or an unlisted event)",
                        ev.loss_db, exp_loss, exp_loss + lim.end_step_tolerance_db)
            elif abs(dev) > max(0.4, 0.15 * exp_loss):
                add("WARN", "CLUSTER_LOSS", f"{cl.name}: loss {ev.loss_db:.2f} dB vs design "
                    f"{exp_loss:.2f} dB", ev.loss_db, exp_loss)

        dom = cl.dominant
        if dom is not None and ev.reflectance_db is not None:
            r_true = ev.reflectance_db - 10.0 * math.log10(dom.share)
            limit = self._reflectance_limit(dom)
            if r_true > limit:
                bound = "at least " if ev.saturated else ""
                add("FAIL", "REFLECTANCE", f"{cl.name}: reflectance {bound}{r_true:.1f} dB is worse than "
                    f"the {limit:.0f} dB limit (design {dom.reflectance_db:.0f} dB)"
                    + (" (receiver saturated, true value is higher)" if ev.saturated else ""),
                    r_true, dom.reflectance_db, limit)
            elif ev.saturated:
                add("INFO", "SATURATED", f"{cl.name}: peak saturated the receiver, reflectance is only "
                    f"known to be at least {r_true:.1f} dB; repeat with a shorter pulse",
                    r_true, dom.reflectance_db, limit)
            elif r_true > dom.reflectance_db + lim.reflectance_degraded_db:
                add("WARN", "REFLECTANCE_DEGRADED", f"{cl.name}: reflectance {r_true:.1f} dB is "
                    f"{r_true - dom.reflectance_db:.0f} dB worse than the design value "
                    f"{dom.reflectance_db:.0f} dB", r_true, dom.reflectance_db, limit)
        return status, fs, dev

    # ------------------------------------------------------------ unexpected events
    def _unexpected(self, ev: Event, res: AnalysisResult) -> Finding:
        lim = self.limits
        wl = res.wavelength_nm
        where = self._where(ev.position_m)
        if _is_reflective(ev) or ev.kind == "end":
            r = ev.reflectance_db
            strong = ev.saturated or (r is not None and r > lim.unexpected_reflection_fail_db)
            txt = "" if r is None else f" ({'>= ' if ev.saturated else ''}{r:.1f} dB)"
            return Finding("FAIL" if strong else "WARN", "UNEXPECTED_REFLECTION",
                           f"unexpected reflective event{txt} that is not in the design",
                           wl, "", ev.position_m, where, r, None, lim.unexpected_reflection_fail_db)
        loss = ev.loss_db if ev.loss_db is not None else 0.0
        sev = "FAIL" if loss >= lim.unexpected_loss_fail_db else "WARN"
        return Finding(sev, "UNEXPECTED_LOSS",
                       f"unexpected {loss:.2f} dB loss event that is not in the design",
                       wl, "", ev.position_m, where, loss, None, lim.unexpected_loss_fail_db)

    def _locate_breaks(self, findings: List[Finding], missing_info, extra_pairs, clusters,
                       wl: float, rows: List[Row]) -> List[Finding]:
        """Turn 'missing branch end + unexpected strong reflection in its path' into a break."""
        if not missing_info or not extra_pairs:
            return findings
        paths = {p[-1].name: [s.name for s in p] for p in self.link.leaf_paths()}
        for ci, _ in list(missing_info):
            cl = clusters[ci]
            leaves = [m.span for m in cl.members if m.kind == "end"]
            if not leaves:
                continue
            path = paths.get(leaves[0], [])
            for ev, ex_f in extra_pairs:
                if ex_f.code != "UNEXPECTED_REFLECTION" or not any(ex_f is f for f in findings):
                    continue
                spans_here = {s.name for s, _ in self.link.locate(ev.position_m)}
                on_path = [n for n in path if n in spans_here]
                if not on_path:
                    continue
                span = self.link.find_span(on_path[-1])
                start = self.link.span_start_m(span.name)
                short = cl.position_m - ev.position_m
                msg = (f"probable fibre break in span {span.name} at {ev.position_m:,.0f} m "
                       f"({ev.position_m - start:,.0f} m into the span); {cl.name} is not seen"
                       + (f", {short:,.0f} m beyond the break" if short > 0 else ""))
                new = Finding("FAIL", "FIBRE_BREAK", msg, wl, span.name, ev.position_m,
                              self._where(ev.position_m), ev.reflectance_db, None, None)
                findings = [f for f in findings if f is not ex_f]
                findings.append(new)
                for r in rows:
                    if r.wavelength_nm == wl and r.element == "UNEXPECTED" and \
                            r.measured_position_m == ev.position_m:
                        r.element = f"BREAK in {span.name}"
                break
        return findings

    # ------------------------------------------------------------ attenuation
    def _attenuation(self, res: AnalysisResult) -> List[Finding]:
        """One finding per wavelength: sections over the limit (FAIL) or close to it (WARN)."""
        lim = self.limits
        limit = lim.attenuation_limit(res.wavelength_nm)
        checked = [s for s in res.sections
                   if not s.reference_slope and s.length_m >= lim.min_section_check_m]
        fails = [s for s in checked if s.attenuation_db_km > limit]
        warns = [s for s in checked if limit - lim.attenuation_warn_margin_db_km < s.attenuation_db_km <= limit]
        out: List[Finding] = []
        for group, sev, verb in ((fails, "FAIL", "exceed"), (warns, "WARN", "are within "
                                 f"{lim.attenuation_warn_margin_db_km:.2f} dB/km of")):
            if not group:
                continue
            worst = max(group, key=lambda s: s.attenuation_db_km)
            mid = 0.5 * (worst.start_m + worst.end_m)
            span_txt = f"{min(s.start_m for s in group):,.0f} to {max(s.end_m for s in group):,.0f} m"
            out.append(Finding(
                sev, "ATTENUATION",
                f"{len(group)} of {len(checked)} checked fibre section(s) {verb} the {limit:.2f} dB/km "
                f"limit ({span_txt}); worst {worst.attenuation_db_km:.3f} dB/km at "
                f"{worst.start_m:,.0f} to {worst.end_m:,.0f} m",
                res.wavelength_nm, "", mid, self._where(mid), worst.attenuation_db_km, None, limit))
        return out

    # ------------------------------------------------------------ bend vs splice
    def _classify_bends(self, results: Sequence[AnalysisResult],
                        unexpected: Dict[float, List[Tuple[Event, Finding]]],
                        findings: List[Finding]) -> List[Finding]:
        lim = self.limits
        wls = [r.wavelength_nm for r in results]
        groups: List[Dict[float, Tuple[Event, Finding]]] = []
        for wl in wls:
            for ev, f in unexpected[wl]:
                if f.code != "UNEXPECTED_LOSS":
                    continue
                for g in groups:
                    ref = next(iter(g.values()))[0]
                    if wl not in g and abs(ref.position_m - ev.position_m) <= 30.0 + \
                            0.5 * results[0].pulse_length_m:
                        g[wl] = (ev, f)
                        break
                else:
                    groups.append({wl: (ev, f)})
        for g in groups:
            if len(wls) < 2:
                for wl, (ev, f) in g.items():
                    f.message += "; measure a second wavelength (1550/1625 nm) to tell a bend from a splice"
                continue
            losses = {wl: (g[wl][0].loss_db if wl in g else None) for wl in wls}
            hi_wl = max(w for w in wls)
            lo_wl = min(w for w in wls)
            l_hi = losses[hi_wl] if losses[hi_wl] is not None else lim.detection_limit_db
            l_lo = losses[lo_wl] if losses[lo_wl] is not None else lim.detection_limit_db
            if l_hi - l_lo >= max(lim.bend_min_delta_db, lim.bend_min_relative * l_lo):
                pos = float(np.mean([e.position_m for e, _ in g.values()]))
                sev = "FAIL" if l_hi >= lim.unexpected_loss_fail_db else "WARN"
                detail = ", ".join(f"{wl:g} nm: " + ("below detection" if losses[wl] is None
                                                      else f"{losses[wl]:.2f} dB") for wl in wls)
                new = Finding(sev, "MACROBEND",
                              f"macrobend signature ({detail}): loss grows with wavelength, a splice or "
                              "connector would not; check cable routing and bend radius here",
                              None, "", pos, self._where(pos), l_hi, None, lim.unexpected_loss_fail_db)
                drop = {id(f) for _, f in g.values()}
                for _, f in g.values():
                    f.code = "MACROBEND"
                findings = [x for x in findings if id(x) not in drop] + [new]
            else:
                for wl, (ev, f) in g.items():
                    f.message += " (loss is wavelength independent: splice or connector damage, not a bend)"
        return findings

    # ------------------------------------------------------------ ODN budget
    def _nominal_path_loss(self, path: List[Span], wl: float) -> float:
        alpha = physics.attenuation_db_km(wl) / 1000.0
        total = 0.0
        for idx, span in enumerate(path):
            total += alpha * span.attenuation_scale * span.length_m
            total += sum(e.loss_at(wl) for e in span.events)
            if idx + 1 < len(path) and span.splitter is not None:
                k = next(i for i, c in enumerate(span.children) if c is path[idx + 1])
                total += span.splitter.branch_loss_db(k)
        return total

    def _budget(self, results: Sequence[AnalysisResult],
                matched_dev: Dict[float, List[Tuple[_Cluster, float]]],
                unexpected: Dict[float, List[Tuple[Event, Finding]]], findings: List[Finding]):
        lim = self.limits
        lo, hi = physics.GPON_CLASSES[lim.odn_class]
        rows: List[BudgetRow] = []
        out: List[Finding] = []
        macrobends = [f for f in findings if f.code == "MACROBEND"]
        for res in results:
            wl = res.wavelength_nm
            alpha = physics.attenuation_db_km(wl)
            for path in self.link.leaf_paths():
                names = {s.name for s in path}
                nominal = self._nominal_path_loss(path, wl)
                extra = 0.0
                for cl, dev in matched_dev.get(wl, []):
                    if any(m.span in names and m.share >= 0.95 for m in cl.members):
                        extra += dev
                for ev, f in unexpected.get(wl, []):
                    here = {s.name for s, _ in self.link.locate(ev.position_m)}
                    if f.code == "UNEXPECTED_LOSS" and ev.loss_db and here <= names:
                        extra += ev.loss_db
                for f in macrobends:
                    if f.position_m is None:
                        continue
                    if {s.name for s, _ in self.link.locate(f.position_m)} <= names:
                        extra += sum(e.loss_db for e in res.events
                                     if abs(e.position_m - f.position_m) < 60.0
                                     and e.loss_db is not None and e.kind == "loss")
                for span in path:
                    start = self.link.span_start_m(span.name)
                    inside = [s for s in res.sections if not s.reference_slope
                              and s.length_m >= lim.min_section_check_m
                              and s.start_m >= start and s.end_m <= start + span.length_m + 1.0]
                    if inside:
                        w = np.array([s.length_m for s in inside])
                        a_meas = float(np.average([s.attenuation_db_km for s in inside], weights=w))
                        extra += (a_meas - alpha * span.attenuation_scale) * span.length_m / 1000.0
                est = nominal + extra
                if est > hi:
                    status = "FAIL"
                elif est > hi - lim.odn_warn_margin_db:
                    status = "WARN"
                else:
                    status = "PASS"
                rows.append(BudgetRow(wl, path[-1].name, nominal, est, hi, lo, status))
                if status != "PASS" and wl in _OPERATING_WAVELENGTHS:
                    out.append(Finding("FAIL" if status == "FAIL" else "WARN", "ODN_BUDGET",
                                       f"estimated optical path loss to {path[-1].name} is {est:.1f} dB "
                                       f"at {wl:g} nm, class {lim.odn_class} allows {hi:.0f} dB",
                                       wl, path[-1].name, None, "", est, nominal, hi))
        return rows, out


def audit(link: Link, results: Sequence[AnalysisResult], limits: Optional[Limits] = None) -> AuditReport:
    """Audit analysed traces (one per wavelength) against the design *link*."""
    return Auditor(link, limits).run(results)
