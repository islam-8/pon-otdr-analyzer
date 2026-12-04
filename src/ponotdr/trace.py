"""OTDR trace container and a self-describing text (CSV) file format."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional

import numpy as np

from . import physics

FORMAT_TAG = "ponotdr-trace v1"


@dataclass
class Trace:
    """A single-wavelength OTDR acquisition in the 5-log display convention."""

    distance_m: np.ndarray
    level_db: np.ndarray
    wavelength_nm: float
    pulse_width_ns: float
    group_index: float = physics.DEFAULT_GROUP_INDEX
    averaging_s: float = 0.0
    backscatter_db_1us: Optional[float] = None
    saturation_db: Optional[float] = None
    label: str = ""
    extra: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.distance_m = np.asarray(self.distance_m, dtype=float)
        self.level_db = np.asarray(self.level_db, dtype=float)
        if self.distance_m.shape != self.level_db.shape or self.distance_m.ndim != 1:
            raise ValueError("distance_m and level_db must be 1-D arrays of equal length")
        if len(self.distance_m) < 16:
            raise ValueError("trace is too short")

    @property
    def sample_spacing_m(self) -> float:
        return float(np.median(np.diff(self.distance_m)))

    @property
    def pulse_length_m(self) -> float:
        return physics.pulse_length_m(self.pulse_width_ns, self.group_index)

    @property
    def backscatter_db(self) -> float:
        """Backscatter coefficient (dB) for this trace's wavelength and pulse width."""
        base = self.backscatter_db_1us
        if base is None:
            return physics.backscatter_db(self.wavelength_nm, self.pulse_width_ns)
        return base + 10.0 * math.log10(self.pulse_width_ns / 1000.0)

    # ------------------------------------------------------------------ I/O
    def to_csv(self, path: str) -> None:
        header = [
            f"# {FORMAT_TAG}",
            f"# label: {self.label}",
            f"# wavelength_nm: {self.wavelength_nm:g}",
            f"# pulse_width_ns: {self.pulse_width_ns:g}",
            f"# group_index: {self.group_index:.5f}",
            f"# averaging_s: {self.averaging_s:g}",
        ]
        if self.backscatter_db_1us is not None:
            header.append(f"# backscatter_db_1us: {self.backscatter_db_1us:g}")
        if self.saturation_db is not None:
            header.append(f"# saturation_db: {self.saturation_db:.3f}")
        for key in sorted(self.extra):
            header.append(f"# {key}: {self.extra[key]}")
        header.append("distance_m,level_db")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(header) + "\n")
            for d, v in zip(self.distance_m, self.level_db):
                fh.write(f"{d:.2f},{v:.4f}\n")

    @classmethod
    def from_csv(cls, path: str) -> "Trace":
        meta: Dict[str, str] = {}
        dist, lev = [], []
        with open(path, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("#"):
                    body = line[1:].strip()
                    if ":" in body:
                        k, v = body.split(":", 1)
                        meta[k.strip()] = v.strip()
                    continue
                if line.lower().startswith("distance"):
                    continue
                a, b = line.split(",")[:2]
                dist.append(float(a))
                lev.append(float(b))
        for required in ("wavelength_nm", "pulse_width_ns"):
            if required not in meta:
                raise ValueError(f"{path}: missing '# {required}:' metadata line")
        known = {"label", "wavelength_nm", "pulse_width_ns", "group_index", "averaging_s",
                 "backscatter_db_1us", "saturation_db"}
        return cls(
            distance_m=np.array(dist), level_db=np.array(lev),
            wavelength_nm=float(meta["wavelength_nm"]),
            pulse_width_ns=float(meta["pulse_width_ns"]),
            group_index=float(meta.get("group_index", physics.DEFAULT_GROUP_INDEX)),
            averaging_s=float(meta.get("averaging_s", 0.0)),
            backscatter_db_1us=float(meta["backscatter_db_1us"]) if "backscatter_db_1us" in meta else None,
            saturation_db=float(meta["saturation_db"]) if "saturation_db" in meta else None,
            label=meta.get("label", ""),
            extra={k: v for k, v in meta.items() if k not in known and k != FORMAT_TAG},
        )
