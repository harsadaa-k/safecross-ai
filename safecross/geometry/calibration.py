"""Image-to-ground-plane calibration (Section 12.2, FR-06/FR-07).

The operator records at least four reference points on the road surface whose
real-world positions are measured (in metres) at the test location. A
planar homography maps image pixels to ground-plane metres. Without a valid
calibration SafeCross never reports km/h or metres (graceful degradation).

Calibration file format (``config/calibration.example.json``)::

    {
      "enabled": true,
      "method": "homography",
      "frame_size": [1280, 720],
      "image_points": [[x, y], ...],     # pixels
      "ground_points": [[X, Y], ...],    # metres on the road plane
      "status": "measured | approximate | synthetic",
      "notes": "..."
    }
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Sequence, Tuple

import cv2
import numpy as np

Point = Tuple[float, float]


@dataclass
class Calibration:
    enabled: bool
    homography: Optional[np.ndarray] = None       # image -> ground
    inverse: Optional[np.ndarray] = None          # ground -> image
    status: str = "unavailable"                   # measured / approximate / synthetic / unavailable
    reprojection_error_m: Optional[float] = None
    note: str = ""
    invalidated_reason: str = ""
    raw: Dict = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return self.enabled and self.homography is not None and not self.invalidated_reason

    def describe(self) -> str:
        if not self.enabled:
            return "UNCALIBRATED - calibration disabled; speed/distance unavailable"
        if self.homography is None:
            return f"UNCALIBRATED - {self.note or 'no valid calibration'}"
        if self.invalidated_reason:
            return f"CALIBRATION INVALID - {self.invalidated_reason}; recalibrate"
        err = f", reprojection error {self.reprojection_error_m:.2f} m" if self.reprojection_error_m is not None else ""
        return f"Calibrated ({self.status}{err})"

    def invalidate(self, reason: str) -> None:
        self.invalidated_reason = reason

    def restore(self) -> None:
        self.invalidated_reason = ""

    # -- projection ---------------------------------------------------------
    def image_to_ground(self, pt: Point) -> Optional[Point]:
        if not self.valid:
            return None
        v = self.homography @ np.array([pt[0], pt[1], 1.0])
        if abs(v[2]) < 1e-12:
            return None
        return float(v[0] / v[2]), float(v[1] / v[2])

    def polygon_to_ground(self, poly: np.ndarray) -> Optional[np.ndarray]:
        if not self.valid:
            return None
        pts = cv2.perspectiveTransform(poly.reshape(-1, 1, 2).astype(np.float64), self.homography)
        return pts.reshape(-1, 2)

    def ground_to_image(self, pt: Point) -> Optional[Point]:
        if self.inverse is None:
            return None
        v = self.inverse @ np.array([pt[0], pt[1], 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    # -- construction -------------------------------------------------------
    @classmethod
    def from_points(
        cls,
        image_points: Sequence[Sequence[float]],
        ground_points: Sequence[Sequence[float]],
        status: str = "measured",
        scale: Tuple[float, float] = (1.0, 1.0),
        raw: Optional[Dict] = None,
    ) -> "Calibration":
        img = np.asarray(image_points, dtype=np.float64) * np.asarray(scale, dtype=np.float64)
        gnd = np.asarray(ground_points, dtype=np.float64)
        if img.shape != gnd.shape or img.ndim != 2 or img.shape[1] != 2:
            return cls(True, note="image_points and ground_points must be matching lists of [x, y]", raw=raw or {})
        if len(img) < 4:
            return cls(True, note="at least 4 reference points are required", raw=raw or {})
        H, _ = cv2.findHomography(img, gnd, 0)
        if H is None or not np.isfinite(H).all() or abs(np.linalg.det(H)) < 1e-12:
            return cls(True, note="reference points are degenerate (collinear or duplicated)", raw=raw or {})
        proj = cv2.perspectiveTransform(img.reshape(-1, 1, 2), H).reshape(-1, 2)
        err = float(np.mean(np.linalg.norm(proj - gnd, axis=1)))
        return cls(True, homography=H, inverse=np.linalg.inv(H), status=status, reprojection_error_m=err, raw=raw or {})

    @classmethod
    def from_dict(cls, data: Dict, frame_size: Optional[Tuple[int, int]] = None) -> "Calibration":
        if not data or not data.get("enabled", False):
            return cls(False, note="calibration disabled", raw=data or {})
        scale = (1.0, 1.0)
        src = data.get("frame_size")
        if frame_size and src and tuple(src) != tuple(frame_size):
            scale = (frame_size[0] / src[0], frame_size[1] / src[1])
        try:
            return cls.from_points(
                data["image_points"], data["ground_points"], status=data.get("status", "measured"), scale=scale, raw=data
            )
        except KeyError as exc:
            return cls(True, note=f"missing field {exc}", raw=data)
