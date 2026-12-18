"""Short motion history kept per track (no identity, no images)."""
from __future__ import annotations

from typing import List

from ..types import TrackPoint


def trim_history(history: List[TrackPoint], now_s: float, keep_seconds: float, max_points: int = 200) -> List[TrackPoint]:
    """Keep only recent points so memory stays bounded and estimates stay local."""
    cutoff = now_s - keep_seconds
    trimmed = [p for p in history if p.timestamp_s >= cutoff]
    return trimmed[-max_points:]


def window(history: List[TrackPoint], now_s: float, seconds: float) -> List[TrackPoint]:
    return [p for p in history if p.timestamp_s >= now_s - seconds]
