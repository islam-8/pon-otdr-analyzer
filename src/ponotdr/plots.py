"""Engineering plots (matplotlib, headless)."""
from __future__ import annotations

from typing import Dict, Optional, Sequence

import numpy as np

from .analyzer import AnalysisResult
from .audit import AuditReport
from .trace import Trace

_STATUS_COLOR = {"PASS": "#2e8b57", "WARN": "#e08a00", "FAIL": "#c62828", "MISSING": "#c62828",
                 "INFO": "#607d8b", "NOT RESOLVED": "#607d8b", "": "#455a64"}


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _event_status(report: Optional[AuditReport], wavelength_nm: float) -> Dict[float, str]:
    if report is None:
        return {}
    return {r.measured_position_m: r.status for r in report.rows
            if r.wavelength_nm == wavelength_nm and r.measured_position_m is not None}


def _label(ev) -> str:
    parts = []
    if ev.kind == "end":
        parts.append("end")
    if ev.loss_db is not None:
        parts.append(f"{ev.loss_db:.2f} dB")
    if ev.reflectance_db is not None:
        parts.append(f"R {'>=' if ev.saturated else ''}{ev.reflectance_db:.0f} dB")
    return "  ".join(parts) if parts else ev.kind


def plot_analysis(trace: Trace, result: AnalysisResult, path: str,
                  report: Optional[AuditReport] = None, title: Optional[str] = None) -> str:
    """Trace, fitted sections, annotated events and the residual of the piecewise-linear model."""
    plt = _plt()
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True,
                                  gridspec_kw={"height_ratios": [3.2, 1.0], "hspace": 0.06})
    x_km = trace.distance_m / 1000.0
    ax.plot(x_km, trace.level_db, color="#90a4ae", lw=0.7, label="OTDR trace")
    model = np.full(len(trace.level_db), np.nan)
    for k, sec in enumerate(result.sections):
        sel = (trace.distance_m >= sec.start_m) & (trace.distance_m <= sec.end_m)
        model[sel] = [sec.level_at(d) for d in trace.distance_m[sel]]
        ax.plot(trace.distance_m[sel] / 1000.0, model[sel], color="#ef6c00", lw=1.6,
                label="fitted sections" if k == 0 else None)
    if result.noise_floor_db is not None:
        ax.axhline(result.noise_floor_db, color="#8d6e63", ls=":", lw=1.0, label="noise floor")
    status = _event_status(report, result.wavelength_nm)
    top = float(np.nanmax(trace.level_db))
    low = float(np.nanmin(trace.level_db[trace.level_db > -5.0])) if np.any(trace.level_db > -5.0) else 0.0
    for k, ev in enumerate(result.events):
        color = _STATUS_COLOR.get(status.get(ev.position_m, ""), "#455a64")
        ax.axvline(ev.position_m / 1000.0, color=color, ls="--", lw=1.0, alpha=0.85)
        ypos = top - 1.5 - 3.2 * (k % 4)
        ax.text(ev.position_m / 1000.0, ypos, " " + _label(ev), color=color, fontsize=7.5,
                rotation=90, va="top", ha="right", bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.5))
    ax.set_ylabel("level above noise RMS [dB, 5 log]")
    ax.set_ylim(low - 2.0, top + 3.0)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper right", fontsize=8)
    verdict = f"   |   audit: {report.verdict}" if report is not None else ""
    ax.set_title(title or f"{result.label}   |   {result.wavelength_nm:g} nm, {result.pulse_width_ns:g} ns"
                 f"   |   {len(result.events)} events{verdict}", fontsize=11)
    resid = trace.level_db - model
    ax2.plot(x_km, resid, color="#546e7a", lw=0.5)
    ax2.axhline(0.0, color="k", lw=0.6)
    ax2.set_ylim(-0.6, 0.6)
    ax2.set_ylabel("residual [dB]")
    ax2.set_xlabel("distance from the OTDR port [km]")
    ax2.grid(alpha=0.25)
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_bend_signature(traces: Sequence[Trace], results: Sequence[AnalysisResult],
                        position_m: float, path: str, window_m: float = 700.0) -> str:
    """Overlay the traces of several wavelengths around one event and plot loss versus wavelength."""
    plt = _plt()
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 4.6), gridspec_kw={"width_ratios": [2.2, 1]})
    colors = {1310.0: "#1565c0", 1490.0: "#2e7d32", 1550.0: "#ef6c00", 1625.0: "#c62828", 1650.0: "#6a1b9a"}
    wls, losses = [], []
    for tr, res in zip(traces, results):
        sel = (tr.distance_m > position_m - window_m) & (tr.distance_m < position_m + window_m)
        before = (tr.distance_m > position_m - window_m) & (tr.distance_m < position_m - 120.0)
        ref = float(np.median(tr.level_db[before]))
        c = colors.get(tr.wavelength_nm, "#455a64")
        ax.plot(tr.distance_m[sel] / 1000.0, tr.level_db[sel] - ref, color=c, lw=0.9,
                label=f"{tr.wavelength_nm:g} nm")
        near = [e for e in res.events if abs(e.position_m - position_m) < 60.0 and e.loss_db is not None]
        wls.append(tr.wavelength_nm)
        losses.append(sum(e.loss_db for e in near) if near else 0.0)
        for e in near:
            ax.axvline(e.position_m / 1000.0, color=c, ls=":", lw=0.8)
    ax.set_xlabel("distance [km]")
    ax.set_ylabel("level relative to the section before the event [dB]")
    ax.set_title(f"Same event, several wavelengths (around {position_m:,.0f} m)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=9)
    ax2.plot(wls, losses, "o-", color="#c62828")
    for w, l in zip(wls, losses):
        ax2.annotate(f"{l:.2f} dB", (w, l), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9)
    ax2.set_xlabel("wavelength [nm]")
    ax2.set_ylabel("measured event loss [dB]")
    ax2.set_title("Loss grows with wavelength: macrobend")
    ax2.set_ylim(0.0, max(losses) * 1.3 + 0.1)
    ax2.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def plot_benchmark(metrics: Dict[str, Sequence[float]], path: str, title: str = "Analyzer benchmark") -> str:
    """Histograms of position, loss and reflectance errors from the Monte-Carlo benchmark."""
    plt = _plt()
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.9))
    spec = [("position_error_m", "Position error [m]", "#1565c0"),
            ("loss_error_db", "Loss error [dB]", "#2e7d32"),
            ("reflectance_error_db", "Reflectance error [dB]", "#ef6c00")]
    for ax, (key, label, color) in zip(axes, spec):
        data = np.asarray(metrics.get(key, []), dtype=float)
        if data.size:
            lim = float(np.percentile(np.abs(data), 99))
            lim = max(lim, 1e-6)
            ax.hist(np.clip(data, -lim, lim), bins=41, color=color, alpha=0.85)
            ax.axvline(float(np.median(data)), color="k", lw=1.0, ls="--")
            ax.set_title(f"{label}\nmedian {np.median(data):+.3f}, 95th pct |e| "
                         f"{np.percentile(np.abs(data), 95):.3f}", fontsize=10)
        ax.set_xlabel(label)
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("count")
    fig.suptitle(title + " (histogram tails clipped at the 99th percentile)", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def plot_topology_loss(report: AuditReport, wavelength_nm: float, path: str) -> str:
    """Bar chart of the estimated ODN path loss per ONT against the class limit."""
    plt = _plt()
    rows = [b for b in report.budget if b.wavelength_nm == wavelength_nm]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    x = np.arange(len(rows))
    ax.bar(x - 0.18, [b.nominal_db for b in rows], 0.36, label="design", color="#90a4ae")
    ax.bar(x + 0.18, [b.estimated_db for b in rows], 0.36, label="estimated from OTDR", color="#1565c0")
    if rows:
        ax.axhline(rows[0].class_max_db, color="#c62828", ls="--", label=f"class {report.limits.odn_class} max")
    ax.set_xticks(x)
    ax.set_xticklabels([b.leaf for b in rows])
    ax.set_ylabel("optical path loss [dB]")
    ax.set_title(f"ODN path loss at {wavelength_nm:g} nm")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
