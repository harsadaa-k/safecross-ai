"""Detect camera movement that would invalidate calibration (Section 14).

Compares each sampled frame against a reference frame using phase
correlation on a down-scaled grayscale image. Moving road users only occupy
a small part of the frame, so a persistent global shift indicates that the
camera itself moved. When that happens the calibration is invalidated and the
dashboard requests recalibration.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class CameraMotionStatus:
    moved: bool
    shift_px: float
    note: str = ""


class CameraMotionMonitor:
    def __init__(self, enabled: bool = True, check_every_n_frames: int = 15, max_shift_px: float = 8.0,
                 consecutive_checks: int = 3, work_width: int = 320):
        self.enabled = enabled
        self.every = max(1, int(check_every_n_frames))
        self.max_shift = float(max_shift_px)
        self.needed = max(1, int(consecutive_checks))
        self.work_width = work_width
        self._ref: Optional[np.ndarray] = None
        self._scale = 1.0
        self._count = 0
        self._exceed = 0
        self.last_shift = 0.0
        self.moved = False

    def _prep(self, frame: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        h, w = gray.shape[:2]
        self._scale = w / float(self.work_width)
        small = cv2.resize(gray, (self.work_width, max(1, int(h / self._scale))), interpolation=cv2.INTER_AREA)
        return np.float32(small)

    def reset(self, frame: Optional[np.ndarray] = None) -> None:
        self._ref = self._prep(frame) if frame is not None else None
        self._count = 0
        self._exceed = 0
        self.moved = False
        self.last_shift = 0.0

    def update(self, frame: np.ndarray) -> CameraMotionStatus:
        if not self.enabled:
            return CameraMotionStatus(False, 0.0, "camera-motion check disabled")
        if self._ref is None:
            self.reset(frame)
            return CameraMotionStatus(False, 0.0, "reference captured")
        self._count += 1
        if self._count % self.every:
            return CameraMotionStatus(self.moved, self.last_shift)
        cur = self._prep(frame)
        if cur.shape != self._ref.shape:
            self.reset(frame)
            return CameraMotionStatus(False, 0.0, "frame size changed; reference reset")
        win = cv2.createHanningWindow(cur.shape[::-1], cv2.CV_32F)
        (dx, dy), _ = cv2.phaseCorrelate(self._ref, cur, win)
        self.last_shift = float(np.hypot(dx, dy) * self._scale)
        if self.last_shift > self.max_shift:
            self._exceed += 1
        else:
            self._exceed = 0
        if self._exceed >= self.needed:
            self.moved = True
        note = f"camera shift {self.last_shift:.1f}px" + (" - camera moved" if self.moved else "")
        return CameraMotionStatus(self.moved, self.last_shift, note)
