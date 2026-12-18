"""Distance from a road user to the crossing (FR-07)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .calibration import Calibration
from .zones import CrossingZones, point_in_polygon, point_polygon_distance

Point = Tuple[float, float]


@dataclass
class CrossingGeometry:
    """Crossing polygon in both image pixels and (if calibrated) ground metres."""

    zones: CrossingZones
    calibration: Calibration
    crossing_ground: Optional[np.ndarray] = None

    def __post_init__(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.crossing_ground = self.calibration.polygon_to_ground(self.zones.crossing.polygon)

    def ground_point(self, image_pt: Point) -> Optional[Point]:
        return self.calibration.image_to_ground(image_pt)

    def distance_to_crossing_m(self, image_pt: Point) -> Optional[float]:
        """Ground-plane distance (metres) to the crossing polygon; None if uncalibrated."""
        if not self.calibration.valid or self.crossing_ground is None:
            return None
        g = self.ground_point(image_pt)
        if g is None:
            return None
        return point_polygon_distance(g, self.crossing_ground)

    def distance_to_crossing_px(self, image_pt: Point) -> float:
        """Pixel distance to the crossing polygon. Uncalibrated cue only - not metres."""
        return point_polygon_distance(image_pt, self.zones.crossing.polygon)

    def in_crossing(self, image_pt: Point) -> bool:
        return point_in_polygon(image_pt, self.zones.crossing.polygon)
