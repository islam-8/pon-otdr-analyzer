"""OTDR event detection and measurement engine.

Algorithm (all steps are deterministic and use only the trace and its metadata)
-------------------------------------------------------------------------------
1. **Noise model.**  The local noise sigma of every sample is estimated from the rolling
   median of ``|dy|`` (robust against events).  The noise floor and the end of the usable
   signal come from the noise-only tail of the trace.
2. **Reflective events.**  A reflection is a rising edge of height ``H`` that persists for
   about one pulse length.  Edges are found with a two-window mean difference and located
   with sub-sample accuracy at the half-height crossing in the linear power domain.
3. **Loss events.**  Between reflective events the trace is segmented recursively
   (binary segmentation).  For every candidate split the two sides are fitted by weighted
   least-squares straight lines and the step between the lines, extrapolated to the split,
   is tested with a t-statistic.  The ramp region that the finite pulse smears over one
   pulse length is excluded from both fits.
4. **Dead zones.**  After every event the first sample from which the trace follows the
   segment's own line again is found from the residuals; everything before it is excluded.
5. **Measurement.**  Event loss is the difference of the two neighbouring segment lines at
   the event position (LSA method); reflectance follows from the peak height over the local
   backscatter; section attenuation is the segment slope.
6. **Terminal drop.**  A non-reflective fibre end is located from the residual crossing of
   the last segment and corrected for the pulse ramp, ``z_end = z_cross - Lp (1 - 10**(-D/5))``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from . import physics
from .trace import Trace

_SIGMA_FLOOR_DB = 0.003
_PRIOR_SLOPE_SIGMA_DB_KM = 0.03


@dataclass
class AnalysisParams:
    """Tunable detection thresholds."""

    min_loss_db: float = 0.05            # smallest loss step that is reported
    min_reflection_height_db: float = 1.5
    step_t_threshold: float = 6.0        # significance of a loss step
    noise_margin_db: float = 6.0         # signal must exceed the noise floor by this much
    systematic_sigma_db: float = 0.005   # model-mismatch floor added to every step test
    settle_slope_tol_db_km: float = 0.12  # dead zone ends when consecutive local slopes agree this well
    terminal_drop_db: float = 1.0        # residual that marks the end of the fibre
    saturation_tolerance_db: float = 0.4
    max_gain_db: float = 1.5             # larger apparent gains are artefacts, not events
    min_section_samples: int = 24        # shorter segments use the reference slope
    noise_floor_db: Optional[float] = None


@dataclass
class Event:
    """A detected trace event."""

    position_m: float
    kind: str                              # "reflective" | "loss" | "end"
    index: int = 0
    loss_db: Optional[float] = None
    loss_sigma_db: Optional[float] = None
    reflectance_db: Optional[float] = None
    peak_height_db: Optional[float] = None
    saturated: bool = False
    dead_zone_m: float = 0.0
    cumulative_loss_db: Optional[float] = None

    @property
    def likely(self) -> str:
        """Plain-language hint based on the trace signature alone."""
        note = " (saturated peak: reflectance is only a lower bound)" if self.saturated else ""
        strong = self.reflectance_db is not None and self.reflectance_db > -30.0
        if self.kind == "end":
            if strong:
                return "fibre end or break (strong reflection)"
            return "fibre end" + note
        if self.kind == "reflective":
            if strong:
                return "high-reflectance event (damaged or dirty connector, break)"
            return "connector or mechanical splice" + note
        if self.loss_db is not None and self.loss_db >= 2.5:
            return "splitter or large loss"
        return "fusion splice or bend"

    def to_dict(self) -> Dict[str, Any]:
        def r(v: Optional[float], nd: int) -> Optional[float]:
            return None if v is None else round(float(v), nd)
        return {"position_m": round(self.position_m, 2), "kind": self.kind,
                "loss_db": r(self.loss_db, 3), "loss_sigma_db": r(self.loss_sigma_db, 3),
                "reflectance_db": r(self.reflectance_db, 2),
                "peak_height_db": r(self.peak_height_db, 2), "saturated": self.saturated,
                "dead_zone_m": round(self.dead_zone_m, 1),
                "cumulative_loss_db": r(self.cumulative_loss_db, 3), "likely": self.likely}


@dataclass
class Section:
    """A fibre section between two events with its fitted attenuation."""

    start_m: float
    end_m: float
    attenuation_db_km: float
    sigma_db_km: float
    n_samples: int
    reference_slope: bool
    level_start_db: float = 0.0       # fitted trace level at ``start_m``

    @property
    def length_m(self) -> float:
        return self.end_m - self.start_m

    def level_at(self, position_m: float) -> float:
        """Fitted trace level (dB) at a distance inside or near the section."""
        return self.level_start_db - self.attenuation_db_km * (position_m - self.start_m) / 1000.0

    def to_dict(self) -> Dict[str, Any]:
        return {"start_m": round(self.start_m, 1), "end_m": round(self.end_m, 1),
                "attenuation_db_km": round(self.attenuation_db_km, 4),
                "sigma_db_km": round(self.sigma_db_km, 4), "n_samples": self.n_samples,
                "reference_slope": self.reference_slope,
                "level_start_db": round(self.level_start_db, 3)}


@dataclass
class AnalysisResult:
    label: str
    wavelength_nm: float
    pulse_width_ns: float
    sample_spacing_m: float
    pulse_length_m: float
    noise_floor_db: Optional[float]
    signal_end_m: float
    median_attenuation_db_km: float
    events: List[Event] = field(default_factory=list)
    sections: List[Section] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"label": self.label, "wavelength_nm": self.wavelength_nm,
                "pulse_width_ns": self.pulse_width_ns,
                "sample_spacing_m": round(self.sample_spacing_m, 3),
                "pulse_length_m": round(self.pulse_length_m, 1),
                "noise_floor_db": None if self.noise_floor_db is None else round(self.noise_floor_db, 2),
                "signal_end_m": round(self.signal_end_m, 1),
                "median_attenuation_db_km": round(self.median_attenuation_db_km, 4),
                "events": [e.to_dict() for e in self.events],
                "sections": [s.to_dict() for s in self.sections],
                "warnings": list(self.warnings)}


# ---------------------------------------------------------------------------- helpers
def _rolling_median(a: np.ndarray, window: int, chunk: int = 20000) -> np.ndarray:
    window |= 1
    pad = window // 2
    padded = np.pad(a, pad, mode="reflect")
    view = np.lib.stride_tricks.sliding_window_view(padded, window)
    out = np.empty(len(a))
    for s in range(0, len(a), chunk):
        out[s:s + chunk] = np.median(view[s:s + chunk], axis=1)
    return out


def _local_sigma(y: np.ndarray, window: int = 61, floor: float = _SIGMA_FLOOR_DB) -> np.ndarray:
    """White-noise sigma (dB) from the rolling median of |first difference|."""
    d = np.abs(np.diff(y, prepend=y[0]))
    return np.maximum(_rolling_median(d, window) * 1.0483, floor)


def _moving_mean(a: np.ndarray, k: int) -> np.ndarray:
    c = np.concatenate(([0.0], np.cumsum(a)))
    return (c[k:] - c[:-k]) / k


class _Sums:
    """Prefix sums for O(1) weighted straight-line fits over any index range."""

    def __init__(self, x_km: np.ndarray, y: np.ndarray, sigma: np.ndarray) -> None:
        w = 1.0 / sigma ** 2
        self.x0 = float(x_km[len(x_km) // 2])
        self.y0 = float(np.median(y))
        self.xs = x_km - self.x0
        ys = y - self.y0
        zero = np.zeros(1)
        self.c0 = np.concatenate((zero, np.cumsum(w)))
        self.c1 = np.concatenate((zero, np.cumsum(w * self.xs)))
        self.c2 = np.concatenate((zero, np.cumsum(w * self.xs * self.xs)))
        self.t0 = np.concatenate((zero, np.cumsum(w * ys)))
        self.t1 = np.concatenate((zero, np.cumsum(w * self.xs * ys)))
        self.t2 = np.concatenate((zero, np.cumsum(w * ys * ys)))

    def rss(self, a, b):
        """Weighted residual sum of squares of the straight-line fit over ``[a, b)``."""
        alpha, beta, *_ = self.fit(a, b)
        t0 = self.t0[b] - self.t0[a]
        t1 = self.t1[b] - self.t1[a]
        t2 = self.t2[b] - self.t2[a]
        return t2 - alpha * t0 - beta * t1

    def fit(self, a, b):
        """Return (alpha, beta, S0, S1, S2, D) for the weighted line over ``[a, b)``."""
        s0 = self.c0[b] - self.c0[a]
        s1 = self.c1[b] - self.c1[a]
        s2 = self.c2[b] - self.c2[a]
        t0 = self.t0[b] - self.t0[a]
        t1 = self.t1[b] - self.t1[a]
        d = s0 * s2 - s1 * s1
        d = np.where(d == 0.0, np.finfo(float).tiny, d)
        beta = (s0 * t1 - s1 * t0) / d
        alpha = (t0 - beta * s1) / s0
        return alpha, beta, s0, s1, s2, d


@dataclass
class _Line:
    x0: float
    y0: float
    slope: float          # dB per km
    s0: float
    slope_var: float
    fixed: bool
    n: int

    def value(self, x_km):
        return self.y0 + self.slope * (np.asarray(x_km) - self.x0)

    def var(self, x_km: float) -> float:
        return 1.0 / self.s0 + (x_km - self.x0) ** 2 * self.slope_var


def _fit_line(x_km: np.ndarray, y: np.ndarray, w: np.ndarray,
              fixed_slope: Optional[float] = None) -> Optional[_Line]:
    """Weighted straight-line fit with one 4-sigma outlier-rejection pass."""
    n = len(x_km)
    if n < 3:
        return None
    keep = np.ones(n, dtype=bool)
    line: Optional[_Line] = None
    for _ in range(2):
        ww = w * keep
        s0 = float(ww.sum())
        if s0 <= 0.0:
            return None
        x0 = float((ww * x_km).sum() / s0)
        dx = x_km - x0
        if fixed_slope is None:
            sxx = float((ww * dx * dx).sum())
            if sxx <= 0.0:
                return None
            slope = float((ww * dx * y).sum() / sxx)
            slope_var = 1.0 / sxx
        else:
            slope = fixed_slope
            slope_var = _PRIOR_SLOPE_SIGMA_DB_KM ** 2
        y0 = float((ww * (y - slope * dx)).sum() / s0)
        line = _Line(x0, y0, slope, s0, slope_var, fixed_slope is not None, int(keep.sum()))
        res = (y - (y0 + slope * dx)) * np.sqrt(w)
        new_keep = np.abs(res) < 4.0
        if new_keep.sum() < 3 or new_keep.all():
            break
        keep = new_keep
    return line


@dataclass
class _Ev:
    kind: str                 # "reflective" | "step"
    pos: float
    idx: int
    pre_power: float = 0.0    # mean linear power in front of a reflective edge
    margin: int = 0           # samples before the edge that the receiver rise contaminates
    loss: Optional[float] = None
    sigma: Optional[float] = None
    dead: float = 0.0
    post_level: Optional[float] = None
    pre_level: Optional[float] = None


@dataclass
class _Seg:
    raw: int
    a: int
    b: int
    line: Optional[_Line]


# ---------------------------------------------------------------------------- engine
class _Engine:
    def __init__(self, trace: Trace, params: AnalysisParams) -> None:
        self.tr = trace
        self.p = params
        self.x = trace.distance_m
        self.y = trace.level_db
        self.n = len(self.y)
        self.dx = trace.sample_spacing_m
        self.xkm = self.x / 1000.0
        self.n_p = max(1.0, trace.pulse_length_m / self.dx)
        self.sigma = _local_sigma(self.y)
        self.sums = _Sums(self.xkm, self.y, self.sigma)
        self.warnings: List[str] = []
        self._noise_and_range()
        self.a_start = min(self.n - 1, int(math.ceil(self.n_p)) + 2)
        self.pre_margin = max(2, int(math.ceil(0.25 * self.n_p)))
        self.ref_slope = self._reference_slope()

    # ------------------------------------------------------------ noise & range
    def _noise_and_range(self) -> None:
        p = self.p
        tail = self.y[-max(32, self.n // 20):]
        if p.noise_floor_db is not None:
            self.floor = float(p.noise_floor_db)
            self.has_floor = True
        else:
            self.floor = float(np.median(tail))
            tail_sigma = float(np.mean(_local_sigma(tail, window=31, floor=0.0)))
            self.has_floor = tail_sigma > 0.3
        if not self.has_floor:
            self.warnings.append("no noise floor visible at the end of the trace: "
                                 "terminal events and the usable range are not analysed")
            self.i_sig = self.n
            self.i_stop = self.n
            return
        k = max(5, int(round(self.n_p))) | 1
        med = _rolling_median(self.y, k)
        above = np.nonzero(med > self.floor + p.noise_margin_db)[0]
        self.i_sig = min(self.n, int(above[-1]) + k // 2 + 1) if above.size else 0
        self.i_stop = max(0, self.i_sig - int(math.ceil(self.n_p)) - 2)

    def _reference_slope(self) -> float:
        """Typical backscatter slope (dB/km, negative) of this trace.

        Only windows whose straight-line fit is statistically clean (reduced chi-square
        close to one, so no step, tail or ramp inside) contribute; their median slope is
        immune to events that would bias a plain median of window slopes.
        """
        w = max(40, int(3 * self.n_p) + 20)
        fallback = -physics.attenuation_db_km(self.tr.wavelength_nm)
        starts = np.arange(self.a_start, self.i_stop - w, max(1, w // 2))
        if len(starts) == 0:
            return fallback
        beta = self.sums.fit(starts, starts + w)[1]
        chi2 = self.sums.rss(starts, starts + w) / (w - 2)
        clean = (chi2 < 2.5) & (-beta > 0.0) & (-beta < 1.5)
        if int(clean.sum()) < 3:
            return fallback
        return float(np.median(beta[clean]))

    # ------------------------------------------------------------ line fits
    def _fit(self, a: int, b: int, force_fixed: bool = False) -> Optional[_Line]:
        n = b - a
        if n < 3:
            return None
        w = 1.0 / self.sigma[a:b] ** 2
        fixed = self.ref_slope if (force_fixed or n < self.p.min_section_samples) else None
        line = _fit_line(self.xkm[a:b], self.y[a:b], w, fixed)
        if (line is not None and fixed is None and n < int(8 * self.n_p)
                and abs(line.slope - self.ref_slope) > max(0.15, 6.0 * math.sqrt(line.slope_var))):
            line = _fit_line(self.xkm[a:b], self.y[a:b], w, self.ref_slope)
        return line

    def settle(self, a0: int, b: int) -> int:
        """First index >= a0 from which the trace is clean backscatter again.

        A recovery tail or a loss ramp has a *changing* slope; clean backscatter has two
        consecutive local slopes that agree and are physically plausible attenuations.  The
        test needs no reference line, so it cannot be fooled by a real step further along the
        segment (which would look like a long tail to a reference-based criterion).
        """
        floor_skip = int(0.9 * self.n_p)
        start = a0 + floor_skip
        w = max(8, int(round(0.4 * self.n_p)))
        limit = min(b - 3 * w - 2, a0 + int(30.0 * self.n_p))
        if limit <= start:
            return min(start, b)
        idx = np.arange(start, limit)
        _, b1, s0a, _, _, da = self.sums.fit(idx, idx + w)
        _, b2, s0b, _, _, db = self.sums.fit(idx + w, idx + 2 * w)
        tol = np.maximum(self.p.settle_slope_tol_db_km, 3.0 * np.sqrt(s0a / da + s0b / db))
        lo, hi = -0.3, 1.5                                   # plausible attenuation, dB/km
        ok = (np.abs(b1 - b2) <= tol) & (-b1 > lo) & (-b1 < hi) & (-b2 > lo) & (-b2 < hi)
        k = max(3, int(self.n_p / 3.0))
        csum = np.concatenate(([0], np.cumsum(~ok)))
        sustained = (csum[k:] - csum[:-k]) == 0
        if sustained.any():
            return start + int(np.argmax(sustained))
        return b          # no clean backscatter before the next event: the segment is unusable

    # ------------------------------------------------------------ reflective events
    def detect_peaks(self) -> List[_Ev]:
        p = self.p
        y, n = self.y, self.n
        k = max(2, int(round(0.5 * self.n_p)))
        lo = int(1.5 * self.n_p) + 2 + k
        hi = min(n - k, (self.i_sig + k) if self.has_floor else n - k)
        if hi <= lo:
            return []
        cs = np.concatenate(([0.0], np.cumsum(y)))
        idx = np.arange(lo, hi)
        after = (cs[idx + k] - cs[idx]) / k
        before = (cs[idx] - cs[idx - k]) / k
        rise = after - before
        thr = np.maximum(p.min_reflection_height_db,
                         5.0 * self.sigma[idx] * math.sqrt(2.0 / k))
        floor = self.floor if self.has_floor else -1e9
        ok = (rise > thr) & (before > floor + 3.0) & (after > floor + p.noise_margin_db)
        hits = idx[ok]
        if hits.size == 0:
            return []
        groups = np.split(hits, np.nonzero(np.diff(hits) > k)[0] + 1)
        power = 10.0 ** (y / 5.0)
        peaks: List[_Ev] = []
        last = -10 ** 9
        for grp in groups:
            i0 = int(grp[int(np.argmax(rise[grp - lo]))])
            if i0 - last < int(self.n_p):
                continue
            h2 = max(1, k // 2)
            pb = float(power[i0 - k:i0 - h2].mean())
            pt = float(power[i0 + h2:i0 + k].mean())
            half = 0.5 * (pb + pt)
            window = power[i0 - k:i0 + k]
            j = i0 - k + int(np.argmax(window >= half))
            pos = float(self.x[j])
            if j > 0 and power[j] > power[j - 1]:
                frac = (half - power[j - 1]) / (power[j] - power[j - 1])
                pos = float(self.x[j - 1] + min(max(frac, 0.0), 1.0) * self.dx)
            j0 = int(math.ceil(pos / self.dx))
            top = float(np.median(power[j0 + 1:j0 + max(2, int(0.8 * self.n_p))]))
            height = 5.0 * math.log10(max(top, pb) / pb)
            margin = max(2, int(math.ceil(self.n_p * (0.25 + 0.012 * min(height, 35.0)))))
            peaks.append(_Ev("reflective", pos, int(math.floor(pos / self.dx)), pre_power=pb,
                             margin=margin))
            last = i0
        return peaks

    # ------------------------------------------------------------ loss events
    def best_split(self, a: int, b: int):
        p = self.p
        r = int(math.ceil(self.n_p)) + 1
        m_min = max(10, int(math.ceil(self.n_p)))
        lo, hi = a + m_min, b - m_min - r
        if hi < lo:
            return None
        c = np.arange(lo, hi + 1)
        s = self.sums
        aL, bL, s0L, s1L, s2L, dL = s.fit(a, c)
        aR, bR, s0R, s1R, s2R, dR = s.fit(c + r, b)
        xc = s.xs[c]
        step = (aL + bL * xc) - (aR + bR * xc)
        var_l = (s2L - 2.0 * xc * s1L + xc * xc * s0L) / dL
        var_r = (s2R - 2.0 * xc * s1R + xc * xc * s0R) / dR
        t = np.abs(step) / np.sqrt(var_l + var_r + p.systematic_sigma_db ** 2)
        j = int(np.argmax(t))
        if t[j] >= p.step_t_threshold and abs(step[j]) >= 0.7 * p.min_loss_db:
            return int(c[j])
        return None

    def search_steps(self, peaks: List[_Ev]) -> List[_Ev]:
        plateau = int(math.ceil(self.n_p))
        starts = [self.a_start] + [e.idx + plateau for e in peaks]
        ends = [e.idx - e.margin for e in peaks] + [self.i_stop]
        stack = [(s, e) for s, e in zip(starts, ends) if e - s > 8]
        found: List[_Ev] = []
        while stack and len(found) < 400:
            raw, b = stack.pop()
            a = self.settle(raw, b)
            c = self.best_split(a, b)
            if c is None:
                continue
            found.append(_Ev("step", float(self.x[c]), c))
            stack.append((raw, c))
            stack.append((c, b))
        return found

    # ------------------------------------------------------------ segments & measurement
    def segments(self, evs: List[_Ev]) -> List[_Seg]:
        plateau = int(math.ceil(self.n_p))
        starts = [self.a_start] + [e.idx + (plateau if e.kind == "reflective" else 0) for e in evs]
        ends = [e.idx - (e.margin if e.kind == "reflective" else 0) for e in evs]
        ends.append(self.i_stop)
        segs: List[_Seg] = []
        for raw, e in zip(starts, ends):
            if e - raw < 6:
                segs.append(_Seg(raw, raw, e, None))
                continue
            a = self.settle(raw, e)
            line = self._fit(a, e) if e - a >= 6 else None
            segs.append(_Seg(raw, a, e, line))
        return segs

    def measure(self, evs: List[_Ev], segs: List[_Seg]) -> None:
        for k, ev in enumerate(evs):
            pre, post = segs[k], segs[k + 1]
            xk = ev.pos / 1000.0
            ev.pre_level = float(pre.line.value(xk)) if pre.line is not None else None
            ev.post_level = float(post.line.value(xk)) if post.line is not None else None
            ev.dead = max(0.0, (post.a - ev.idx) * self.dx)
            ev.loss = None
            ev.sigma = None
            if pre.line is not None and post.line is not None:
                loss = ev.pre_level - ev.post_level
                if loss < -self.p.max_gain_db and ev.kind == "reflective":
                    post.line = None          # recovery tail or noise, not backscatter
                    ev.post_level = None
                else:
                    ev.loss = loss
                    ev.sigma = math.sqrt(pre.line.var(xk) + post.line.var(xk))

    def refine_steps(self, evs: List[_Ev], segs: List[_Seg]) -> None:
        """Maximum-likelihood position of every loss step from the pulse-ramp model.

        Between the pre- and post-event lines the trace is
        ``5 log10(P_pre (1 - g) + P_post g)`` with ``g = clip((z - z_e) / Lp, 0, 1)``.
        The position ``z_e`` that minimises the weighted squared error is searched on a
        quarter-sample grid around the coarse binary-segmentation estimate.
        """
        lp = self.tr.pulse_length_m
        for k, ev in enumerate(evs):
            if ev.kind != "step":
                continue
            pre, post = segs[k], segs[k + 1]
            if pre.line is None or post.line is None:
                continue
            lo = max(pre.a, ev.idx - int(0.8 * self.n_p) - 2)
            hi = min(self.n, ev.idx + int(2.0 * self.n_p) + 4)
            if hi - lo < 8:
                continue
            xs, ys = self.x[lo:hi], self.y[lo:hi]
            w = 1.0 / self.sigma[lo:hi] ** 2
            p_pre = 10.0 ** (pre.line.value(xs / 1000.0) / 5.0)
            p_post = 10.0 ** (post.line.value(xs / 1000.0) / 5.0)
            cands = ev.pos + np.arange(-0.8 * self.n_p, 0.8 * self.n_p + 1e-9, 0.25) * self.dx
            g = np.clip((xs[None, :] - cands[:, None]) / lp, 0.0, 1.0)
            model = 5.0 * np.log10(p_pre[None, :] * (1.0 - g) + p_post[None, :] * g)
            sse = (w[None, :] * (ys[None, :] - model) ** 2).sum(axis=1)
            ev.pos = float(cands[int(np.argmin(sse))])
            ev.idx = int(round(ev.pos / self.dx))

    # ------------------------------------------------------------ top level
    def run(self) -> AnalysisResult:
        p = self.p
        peaks = self.detect_peaks()
        evs = sorted(peaks + self.search_steps(peaks), key=lambda e: e.pos)
        segs = self.segments(evs)
        for _ in range(6):
            self.measure(evs, segs)
            weak = [e for e in evs if e.kind == "step" and e.loss is not None
                    and (abs(e.loss) < p.min_loss_db or e.loss < -p.max_gain_db)]
            if not weak:
                break
            for e in weak:
                evs.remove(e)
            segs = self.segments(evs)
        self.measure(evs, segs)
        self.refine_steps(evs, segs)
        evs.sort(key=lambda e: e.pos)
        segs = self.segments(evs)
        self.measure(evs, segs)

        events = [self._to_event(e) for e in evs]
        first_level = None
        for e in evs:
            if e.pre_level is not None:
                first_level = e.pre_level
                break
        if first_level is None and segs and segs[0].line is not None:
            first_level = float(segs[0].line.value(self.x[segs[0].a] / 1000.0))

        # Terminal events -------------------------------------------------------------
        last_seg = segs[-1]
        if self.has_floor:
            if events and events[-1].kind == "reflective" and last_seg.line is None:
                events[-1].kind = "end"
                events[-1].loss_db = None
                events[-1].loss_sigma_db = None
            elif last_seg.line is not None:
                end_ev = self._terminal_drop(last_seg)
                if end_ev is not None:
                    events.append(end_ev)

        # Cumulative loss -------------------------------------------------------------
        for ev, raw in zip(events, evs):
            if first_level is None:
                break
            level = raw.post_level if raw.post_level is not None else raw.pre_level
            if level is not None:
                ev.cumulative_loss_db = first_level - level
        if events and events[-1].kind == "end" and events[-1].cumulative_loss_db is None \
                and first_level is not None and last_seg.line is not None:
            xk = events[-1].position_m / 1000.0
            events[-1].cumulative_loss_db = first_level - float(last_seg.line.value(xk))

        sections = [Section(float(self.x[s.a]), float(self.x[max(s.a, s.b - 1)]),
                            -s.line.slope, math.sqrt(s.line.slope_var), s.line.n, s.line.fixed,
                            float(s.line.value(self.x[s.a] / 1000.0)))
                    for s in segs if s.line is not None]
        long_sections = [s for s in sections if not s.reference_slope and
                         s.length_m >= 3.0 * self.tr.pulse_length_m]
        pool = long_sections or sections
        if pool:
            order = np.argsort([s.attenuation_db_km for s in pool])
            weights = np.array([s.length_m for s in pool])[order]
            cum = np.cumsum(weights)
            med = pool[int(order[int(np.searchsorted(cum, 0.5 * cum[-1]))])].attenuation_db_km
        else:
            med = -self.ref_slope
        return AnalysisResult(
            label=self.tr.label, wavelength_nm=self.tr.wavelength_nm,
            pulse_width_ns=self.tr.pulse_width_ns, sample_spacing_m=self.dx,
            pulse_length_m=self.tr.pulse_length_m,
            noise_floor_db=self.floor if self.has_floor else None,
            signal_end_m=float(self.x[min(self.i_sig, self.n - 1)]),
            median_attenuation_db_km=float(med), events=events, sections=sections,
            warnings=self.warnings)

    def _to_event(self, e: _Ev) -> Event:
        ev = Event(position_m=e.pos, kind="reflective" if e.kind == "reflective" else "loss",
                   index=e.idx, loss_db=e.loss, loss_sigma_db=e.sigma, dead_zone_m=e.dead)
        if e.kind == "reflective":
            j0 = int(math.ceil(e.pos / self.dx))
            top = np.median(10.0 ** (self.y[j0 + 1:j0 + max(2, int(0.8 * self.n_p))] / 5.0))
            base = 10.0 ** (e.pre_level / 5.0) if e.pre_level is not None else e.pre_power
            if top > base:
                height = 5.0 * math.log10(top / base)
                ev.peak_height_db = height
                ev.reflectance_db = physics.reflectance_from_height_db(height, self.tr.backscatter_db)
                sat = self.tr.saturation_db
                ev.saturated = sat is not None and 5.0 * math.log10(top) >= sat - self.p.saturation_tolerance_db
        return ev

    def _terminal_drop(self, seg: _Seg) -> Optional[Event]:
        p = self.p
        line = seg.line
        j0 = max(seg.a, seg.b - 2)
        j1 = min(self.n, self.i_sig + int(self.n_p) + 8)
        if j1 - j0 < 6:
            return None
        resid = self.y[j0:j1] - line.value(self.xkm[j0:j1])
        sm = _moving_mean(resid, 3)                    # sm[i] is centred on index j0 + i + 1
        below = np.nonzero(sm <= -p.terminal_drop_db)[0]
        if below.size == 0:
            return None
        i = int(below[0])
        if i == 0:
            z_cross = float(self.x[j0 + 1])
        else:
            frac = (-p.terminal_drop_db - sm[i - 1]) / (sm[i] - sm[i - 1])
            z_cross = float(self.x[j0 + i] + min(max(frac, 0.0), 1.0) * self.dx)
        level_at = float(line.value(z_cross / 1000.0))
        if level_at - self.floor < p.noise_margin_db + 4.0:
            self.warnings.append("signal reaches the noise floor before the fibre end "
                                 "(dynamic-range limited); no end-of-fibre event reported")
            return None
        z_end = z_cross - self.tr.pulse_length_m * (1.0 - 10.0 ** (-p.terminal_drop_db / 5.0))
        return Event(position_m=z_end, kind="end", index=int(round(z_end / self.dx)),
                     dead_zone_m=0.0)


def analyze(trace: Trace, params: Optional[AnalysisParams] = None) -> AnalysisResult:
    """Detect and measure all events of an OTDR trace."""
    return _Engine(trace, params or AnalysisParams()).run()
