"""Speed estimation from a calibrated ground-plane track (FR-06, Section 6.2).

v = delta_s / delta_t, computed robustly as a least-squares slope of ground
position against time over a short window (reduces box jitter). A raw pixel
displacement is never converted to km/h.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

MPS_TO_KMH = 3.6


def kmh(mps: float) -> float:
    return mps * MPS_TO_KMH


def mps(kmh_value: float) -> float:
    return kmh_value / MPS_TO_KMH


def linear_slope(t: Sequence[float], y: Sequence[float]) -> Optional[float]:
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(t) < 2 or np.ptp(t) <= 0:
        return None
    tc = t - t.mean()
    return float((tc * (y - y.mean())).sum() / (tc * tc).sum())


@dataclass
class SpeedEstimate:
    speed_mps: float
    velocity: Tuple[float, float]
    samples: int
    span_s: float

    @property
    def speed_kmh(self) -> float:
        return kmh(self.speed_mps)


def estimate_speed(times: Sequence[float], ground_xy: Sequence[Tuple[float, float]], min_samples: int = 6,
                   min_span_s: float = 0.4) -> Optional[SpeedEstimate]:
    """Return a speed estimate, or None if the history is too short to be meaningful."""
    if len(times) < min_samples:
        return None
    span = float(max(times) - min(times))
    if span < min_span_s:
        return None
    g = np.asarray(ground_xy, dtype=float)
    vx = linear_slope(times, g[:, 0])
    vy = linear_slope(times, g[:, 1])
    if vx is None or vy is None:
        return None
    return SpeedEstimate(float(np.hypot(vx, vy)), (vx, vy), len(times), span)
