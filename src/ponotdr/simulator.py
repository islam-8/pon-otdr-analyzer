"""Physics-based OTDR trace simulator (5-log display convention).

Signal model
------------
All powers are expressed relative to the RMS receiver noise (noise sigma = 1).
The ideal backscatter profile of a span is::

    P_bsc(z) = 10 ** ((DR - A(z)) / 5 + B(z) / 10)

where ``DR`` is the one-way RMS dynamic range, ``A(z)`` the cumulative one-way loss
(fibre attenuation plus point events plus splitter branch loss) and ``B(z)`` the
accumulated backscatter-coefficient steps.  Parallel PON branches add in power on
the common distance axis.

The pulse of spatial length ``Lp = v_g * W / 2`` turns this profile into the trace by
a *causal box filter*: the sample at distance z averages the backscatter of
``[z - Lp, z]``.  A loss step that starts at ``z_e`` therefore appears as a ramp over
``[z_e, z_e + Lp]``, and a reflection is a rectangle ``[z_e, z_e + Lp]`` whose height
over the local backscatter is ``R / BSC``.  Strong reflections clip at the receiver
saturation level and leave an exponentially decaying overload tail (the dead zone).
The receiver bandwidth is a Gaussian smoothing, and noise is additive Gaussian plus a
small signal-proportional term (speckle, RIN, quantisation).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from . import physics
from .link import Link, Span, Termination
from .trace import Trace


@dataclass
class InstrumentModel:
    """Receiver and front-end parameters of the simulated OTDR."""

    reference_dr_db: float = 26.0       # RMS dynamic range, 1 us pulse, 60 s, 1550 nm
    saturation_margin_db: float = 14.0  # clip level above the launch backscatter level
    relative_noise: float = 0.004       # signal-proportional noise (fraction of power)
    rise_fraction: float = 0.08         # receiver smoothing sigma as a fraction of Lp
    port_reflectance_db: float = -45.0  # instrument front-panel connector
    oversample: int = 4                 # internal grid refinement factor
    bsc_db_1us: Optional[float] = None  # override of the fibre backscatter coefficient


def simulate_trace(link: Link, wavelength_nm: float, pulse_width_ns: float,
                   averaging_s: float = 180.0, sample_spacing_m: float = 2.0,
                   range_m: Optional[float] = None, seed: Optional[int] = 0,
                   noise: bool = True, instrument: Optional[InstrumentModel] = None,
                   label: str = "") -> Trace:
    """Simulate the trace an OTDR would record when looking into *link*."""
    ins = instrument or InstrumentModel()
    if pulse_width_ns <= 0.0 or sample_spacing_m <= 0.0 or averaging_s <= 0.0 or wavelength_nm <= 0.0:
        raise ValueError("wavelength, pulse width, sample spacing and averaging time must be positive")
    if seed is not None:
        seed = int(seed)
    link.validate()
    gi = link.group_index
    lp = physics.pulse_length_m(pulse_width_ns, gi)
    bsc_1us = (ins.bsc_db_1us if ins.bsc_db_1us is not None
               else physics.backscatter_db(wavelength_nm, 1000.0))
    bsc_db = bsc_1us + 10.0 * math.log10(pulse_width_ns / 1000.0)
    dr = physics.dynamic_range_db(wavelength_nm, pulse_width_ns, averaging_s,
                                  ins.reference_dr_db)
    sat_db = dr + ins.saturation_margin_db
    p_sat = 10.0 ** (sat_db / 5.0)
    alpha = physics.attenuation_db_km(wavelength_nm) / 1000.0  # dB per metre

    extent = max(start + span.length_m for span, start in link.iter_spans())
    if range_m is None:
        range_m = 1.15 * extent + 20.0 * lp + 500.0
    q = max(1, int(ins.oversample))
    n = int(round(range_m / sample_spacing_m)) + 1
    dz = sample_spacing_m / q
    nf = (n - 1) * q + 1
    zf = np.arange(nf) * dz
    edges = (np.arange(nf + 1) - 0.5) * dz

    backscatter = np.zeros(nf)
    reflections: List[Tuple[float, float]] = []  # (distance, rectangle amplitude)

    def add_reflection(z_e: float, pre_loss_db: float, pre_bsc_step_db: float,
                       reflectance_db: float) -> None:
        local = 10.0 ** ((dr - pre_loss_db) / 5.0 + pre_bsc_step_db / 10.0)
        reflections.append((z_e, local * 10.0 ** ((reflectance_db - bsc_db) / 10.0)))

    def paint(z0: float, length: float, loss_in: float, bsc_in: float, scale: float,
              events) -> Tuple[float, float]:
        """Paint one span's backscatter; return (end loss, end backscatter step)."""
        k0 = int(math.ceil(z0 / dz - 1e-9))
        k1 = min(int(math.ceil((z0 + length) / dz - 1e-9)), nf)
        u = zf[k0:k1] - z0
        loss = loss_in + alpha * scale * u
        bstep = np.full(u.shape, bsc_in, dtype=float)
        cum_loss = 0.0
        cum_bsc = bsc_in
        for ev in sorted(events, key=lambda e: e.position_m):
            pre_loss = loss_in + alpha * scale * ev.position_m + cum_loss
            if ev.reflectance_db is not None:
                add_reflection(z0 + ev.position_m, pre_loss, cum_bsc, ev.reflectance_db)
            sel = u >= ev.position_m
            loss[sel] += ev.loss_at(wavelength_nm)
            bstep[sel] += ev.bsc_step_db
            cum_loss += ev.loss_at(wavelength_nm)
            cum_bsc += ev.bsc_step_db
        if k1 > k0:
            backscatter[k0:k1] += 10.0 ** ((dr - loss) / 5.0 + bstep / 10.0)
        return loss_in + alpha * scale * length + cum_loss, cum_bsc

    def render(span: Span, z0: float, loss_in: float, bsc_in: float) -> None:
        end_loss, end_bsc = paint(z0, span.length_m, loss_in, bsc_in,
                                  span.attenuation_scale, span.events)
        z1 = z0 + span.length_m
        if span.children:
            for k, child in enumerate(span.children):
                branch = span.splitter.branch_loss_db(k) if span.splitter else 0.0
                render(child, z1, end_loss + branch, end_bsc)
        else:
            term = span.termination or Termination()
            add_reflection(z1, end_loss, end_bsc, term.reflectance(gi))

    add_reflection(0.0, 0.0, 0.0, ins.port_reflectance_db)
    root_loss = 0.0
    if link.launch_cable_m > 0.0:
        root_loss, _ = paint(0.0, link.launch_cable_m, 0.0, 0.0, 1.0, [])
    render(link.root, link.launch_cable_m, root_loss, 0.0)

    # Pulse of finite length: causal box filter of the backscatter profile.
    csum = np.concatenate(([0.0], np.cumsum(backscatter))) * dz
    box = (np.interp(zf, edges, csum) - np.interp(zf - lp, edges, csum)) / lp

    # Reflections: rectangles of width Lp starting at the event.
    rect = np.zeros(nf)
    spans_of: List[Tuple[int, int]] = []
    for z_e, amp in reflections:
        ka = max(0, int(z_e / dz) - 1)
        kb = min(nf, int((z_e + lp) / dz) + 3)
        spans_of.append((ka, kb))
        if ka >= kb:
            continue
        lo = np.maximum(edges[ka:kb], z_e)
        hi = np.minimum(edges[ka + 1:kb + 1], z_e + lp)
        rect[ka:kb] += amp * np.clip(hi - lo, 0.0, None) / dz
    total = box + rect

    # Receiver overload: clip and add an exponentially decaying recovery tail.
    tails = np.zeros(nf)
    l_rec = 0.6 * lp + 2.0
    for (z_e, _), (ka, kb) in zip(reflections, spans_of):
        if ka >= kb:
            continue
        p_in = float(total[ka:kb].max())
        if p_in > p_sat:
            tail0 = 0.01 * p_sat * min(1.0, math.log10(p_in / p_sat))
            start = z_e + lp
            m = zf >= start
            tails[m] += tail0 * np.exp(-(zf[m] - start) / l_rec)
    total = np.minimum(total, p_sat) + tails

    # Receiver bandwidth.
    s = ins.rise_fraction * lp / dz
    if s >= 0.5:
        half = int(math.ceil(4.0 * s))
        kernel = np.exp(-0.5 * (np.arange(-half, half + 1) / s) ** 2)
        kernel /= kernel.sum()
        total = np.convolve(np.pad(total, half, mode="edge"), kernel, mode="valid")

    power = total[::q]
    z = zf[::q]
    if noise:
        rng = np.random.default_rng(seed)
        n0 = rng.standard_normal(n)
        n1 = rng.standard_normal(n)
        raw = power + n0 + ins.relative_noise * power * n1
        level = 5.0 * np.log10(np.maximum(np.abs(raw), 1e-6))
    else:
        level = 5.0 * np.log10(np.maximum(power, 1e-6))

    return Trace(distance_m=z, level_db=level, wavelength_nm=wavelength_nm,
                 pulse_width_ns=pulse_width_ns, group_index=gi, averaging_s=averaging_s,
                 backscatter_db_1us=bsc_1us, saturation_db=sat_db,
                 label=label or link.name,
                 extra={"simulated": "true", "design": link.name,
                        "dynamic_range_db": f"{dr:.2f}", "seed": str(seed)})
