"""Crossing geometry configured in image pixels (FR-04).

Zone file format (``config/crossing_zones.example.json``)::

    {
      "frame_size": [1280, 720],          # size the polygons were drawn on
      "crossing": [[x, y], ...],           # pedestrian crossing polygon
      "waiting_areas": {"left": [[x, y], ...], "right": [...]},
      "approach_area": [[x, y], ...]       # road upstream where riders approach
    }

Polygons are rescaled automatically if the processed frame size differs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

Point = Tuple[float, float]


def point_in_polygon(pt: Point, poly: np.ndarray) -> bool:
    """Ray-casting point-in-polygon test (boundary counts as inside)."""
    x, y = float(pt[0]), float(pt[1])
    n = len(poly)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        # On-segment check -> treat as inside.
        cross = (x - xi) * (yj - yi) - (y - yi) * (xj - xi)
        if abs(cross) < 1e-9 and min(xi, xj) - 1e-9 <= x <= max(xi, xj) + 1e-9 and min(yi, yj) - 1e-9 <= y <= max(yi, yj) + 1e-9:
            return True
        if (yi > y) != (yj > y):
            x_int = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_int:
                inside = not inside
        j = i
    return inside


def point_polygon_distance(pt: Point, poly: np.ndarray) -> float:
    """Euclidean distance from a point to a polygon (0 if inside)."""
    if point_in_polygon(pt, poly):
        return 0.0
    p = np.asarray(pt, dtype=float)
    best = float("inf")
    n = len(poly)
    for i in range(n):
        a = np.asarray(poly[i], dtype=float)
        b = np.asarray(poly[(i + 1) % n], dtype=float)
        ab = b - a
        denom = float(ab @ ab)
        t = 0.0 if denom == 0 else float(np.clip((p - a) @ ab / denom, 0.0, 1.0))
        best = min(best, float(np.linalg.norm(p - (a + t * ab))))
    return best


@dataclass
class Zone:
    name: str
    polygon: np.ndarray  # (N, 2) float pixels

    def contains(self, pt: Point) -> bool:
        return point_in_polygon(pt, self.polygon)

    def distance(self, pt: Point) -> float:
        return point_polygon_distance(pt, self.polygon)

    def as_int_points(self) -> np.ndarray:
        return self.polygon.round().astype(np.int32)


def _poly(points: Sequence[Sequence[float]]) -> np.ndarray:
    arr = np.asarray(points, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 2 or len(arr) < 3:
        raise ValueError(f"A zone polygon needs at least 3 [x, y] points, got {points!r}")
    return arr


@dataclass
class CrossingZones:
    crossing: Zone
    waiting_areas: List[Zone]
    approach_area: Optional[Zone]
    frame_size: Tuple[int, int]
    raw: Dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict, frame_size: Optional[Tuple[int, int]] = None) -> "CrossingZones":
        src_size = tuple(data.get("frame_size") or (frame_size or (1280, 720)))
        sx = sy = 1.0
        if frame_size and tuple(frame_size) != src_size:
            sx = frame_size[0] / src_size[0]
            sy = frame_size[1] / src_size[1]
        scale = np.array([sx, sy])
        crossing = Zone("crossing", _poly(data["crossing"]) * scale)
        waits = [Zone(f"waiting:{k}", _poly(v) * scale) for k, v in (data.get("waiting_areas") or {}).items()]
        appr = data.get("approach_area")
        approach = Zone("approach", _poly(appr) * scale) if appr else None
        return cls(crossing, waits, approach, tuple(frame_size or src_size), raw=data)

    def zone_of(self, pt: Point) -> str:
        if self.crossing.contains(pt):
            return "crossing"
        for z in self.waiting_areas:
            if z.contains(pt):
                return "waiting"
        return "outside"

    def in_monitor_area(self, pt: Point) -> bool:
        if self.crossing.contains(pt):
            return True
        return self.approach_area.contains(pt) if self.approach_area is not None else True

    def crossing_fully_visible(self, frame_w: int, frame_h: int) -> bool:
        p = self.crossing.polygon
        return bool((p[:, 0] >= 0).all() and (p[:, 0] <= frame_w).all() and (p[:, 1] >= 0).all() and (p[:, 1] <= frame_h).all())

    def all_zones(self) -> Iterable[Zone]:
        yield self.crossing
        yield from self.waiting_areas
        if self.approach_area is not None:
            yield self.approach_area
