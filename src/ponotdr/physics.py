"""Physical constants and closed-form OTDR relations.

Conventions used throughout the package
---------------------------------------
* Distances are optical-path distances in metres unless a name says otherwise.
* Trace levels use the OTDR "5 log" convention: ``level_dB = 5 * log10(P)``.
  A one-way fibre loss of *x* dB therefore appears as a drop of exactly *x* dB
  on the trace (the light travels the loss twice, and 5 log10 halves the
  round-trip figure).
* Event losses and attenuations are one-way quantities.
"""
from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

import numpy as np

C_VACUUM = 299_792_458.0  # m/s
DEFAULT_GROUP_INDEX = 1.4682  # typical ITU-T G.652 group index at 1550 nm

#: d(5*log10(p)) = NOISE_DB_PER_RELATIVE_POWER * dp / p  (small-noise limit)
NOISE_DB_PER_RELATIVE_POWER = 5.0 / math.log(10.0)

# Typical Rayleigh backscatter coefficient of G.652 fibre for a 1 us pulse.
_BSC_1US_DB: Tuple[Tuple[float, float], ...] = (
    (1310.0, -79.0),
    (1490.0, -80.4),
    (1550.0, -81.0),
    (1625.0, -82.0),
    (1650.0, -82.4),
)

# Typical installed-cable attenuation of G.652.D fibre (dB/km).
_ATTEN_DB_KM: Tuple[Tuple[float, float], ...] = (
    (1310.0, 0.34),
    (1490.0, 0.22),
    (1550.0, 0.20),
    (1625.0, 0.23),
    (1650.0, 0.25),
)

#: Representative insertion loss (dB) of 1:N PLC splitters (typical, not worst case).
SPLITTER_IL_DB: Dict[int, float] = {2: 3.6, 4: 7.1, 8: 10.2, 16: 13.4, 32: 16.5, 64: 20.0}

#: ITU-T G.984.2 optical path loss classes: (minimum dB, maximum dB).
GPON_CLASSES: Dict[str, Tuple[float, float]] = {
    "A": (5.0, 20.0),
    "B": (10.0, 25.0),
    "C": (15.0, 30.0),
    "B+": (13.0, 28.0),
    "C+": (17.0, 32.0),
}


def _interp(table: Tuple[Tuple[float, float], ...], wavelength_nm: float) -> float:
    xs = [t[0] for t in table]
    ys = [t[1] for t in table]
    return float(np.interp(wavelength_nm, xs, ys))


def attenuation_db_km(wavelength_nm: float) -> float:
    """Typical installed-fibre attenuation (dB/km) at *wavelength_nm*."""
    return _interp(_ATTEN_DB_KM, wavelength_nm)


def backscatter_db(wavelength_nm: float, pulse_width_ns: float) -> float:
    """Backscatter coefficient (dB) for the given wavelength and pulse width.

    The coefficient is proportional to the pulse width, so it is referenced to a
    1 us pulse and scaled by ``10*log10(W / 1 us)``.
    """
    return _interp(_BSC_1US_DB, wavelength_nm) + 10.0 * math.log10(pulse_width_ns / 1000.0)


def pulse_length_m(pulse_width_ns: float, group_index: float = DEFAULT_GROUP_INDEX) -> float:
    """Spatial length of the pulse in fibre as seen on the trace, ``v_g * W / 2``."""
    return C_VACUUM / group_index * pulse_width_ns * 1e-9 / 2.0


def fresnel_reflectance_db(refractive_index: float = DEFAULT_GROUP_INDEX) -> float:
    """Reflectance (dB) of a flat glass/air interface, e.g. a clean break or open end."""
    r = ((refractive_index - 1.0) / (refractive_index + 1.0)) ** 2
    return 10.0 * math.log10(r)


def peak_height_db(reflectance_db: float, bsc_db: float) -> float:
    """Height of a reflection peak above the local backscatter level, in trace dB.

    ``H = 5 * log10(1 + R / BSC)`` with R and BSC as linear power ratios.
    """
    ratio = 10.0 ** ((reflectance_db - bsc_db) / 10.0)
    return 5.0 * math.log10(1.0 + ratio)


def reflectance_from_height_db(height_db: float, bsc_db: float) -> float:
    """Inverse of :func:`peak_height_db`; returns reflectance in dB."""
    x = 10.0 ** (height_db / 5.0) - 1.0
    if x <= 0.0:
        return -math.inf
    return bsc_db + 10.0 * math.log10(x)


def splitter_excess_db(ratio: int) -> float:
    """Excess loss (dB) implied by the typical insertion-loss table."""
    il = SPLITTER_IL_DB.get(ratio)
    if il is None:
        raise ValueError(f"unsupported splitter ratio 1:{ratio}")
    return il - 10.0 * math.log10(ratio)


def splitter_apparent_drop_db(ratio: int, overlap: Optional[int] = None,
                              excess_db: Optional[float] = None) -> float:
    """Drop an OTDR shows at a 1:N splitter when *overlap* identical branches are in view.

    The backscatter of M branches adds in power while each branch is attenuated
    twice by 1/N, so the displayed (5 log) drop is ``10 log10 N - 5 log10 M + ex``.
    With M = 1 this equals the one-way insertion loss; with M = N it is only
    ``5 log10 N + ex``.
    """
    m = ratio if overlap is None else overlap
    ex = splitter_excess_db(ratio) if excess_db is None else excess_db
    return 10.0 * math.log10(ratio) - 5.0 * math.log10(m) + ex


def dynamic_range_db(wavelength_nm: float, pulse_width_ns: float, averaging_s: float,
                     reference_db: float = 26.0) -> float:
    """One-way RMS dynamic range of a representative mid-range field OTDR.

    Thermal-noise-limited receiver: signal power scales with W, noise amplitude with
    ``W**-0.5`` (matched bandwidth), so the 5-log dynamic range grows by
    ``7.5 dB`` per decade of pulse width; averaging N pulses lowers the noise by
    ``sqrt(N)`` giving ``2.5 dB`` per decade of averaging time.  The reference is a
    1 us pulse, 60 s averaging at 1550 nm.
    """
    bsc_adj = 0.5 * (_interp(_BSC_1US_DB, wavelength_nm) - _interp(_BSC_1US_DB, 1550.0))
    return (reference_db + 7.5 * math.log10(pulse_width_ns / 1000.0)
            + 2.5 * math.log10(averaging_s / 60.0) + bsc_adj)


def distance_uncertainty_m(distance_m: float, sample_spacing_m: float,
                           group_index_tolerance: float = 5e-4,
                           group_index: float = DEFAULT_GROUP_INDEX,
                           offset_m: float = 1.0) -> float:
    """Worst-case distance uncertainty: offset + sampling + group-index error."""
    return offset_m + sample_spacing_m + distance_m * group_index_tolerance / group_index


def dilute_loss_db(loss_db: float, share: float) -> float:
    """Apparent trace step of a loss in one of several overlapped PON branches.

    ``share`` is the fraction (0..1) of the displayed backscatter power that comes from the
    branch containing the event.  Only that fraction is attenuated, so the displayed
    (5 log) step is ``-5 log10(1 - share * (1 - 10**(-loss/5)))``.
    """
    return -5.0 * math.log10(1.0 - share * (1.0 - 10.0 ** (-loss_db / 5.0)))


def undilute_loss_db(step_db: float, share: float) -> Optional[float]:
    """Inverse of :func:`dilute_loss_db`; ``None`` when the step is not reachable."""
    t = 1.0 - (1.0 - 10.0 ** (-step_db / 5.0)) / share
    if t <= 0.0:
        return None
    return -5.0 * math.log10(t)
