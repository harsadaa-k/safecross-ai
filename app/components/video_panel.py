"""Video panel: annotated frame with boxes, track IDs and zone overlay (Section 8)."""
from __future__ import annotations

import cv2
import numpy as np


def to_display(frame_bgr: np.ndarray, max_width: int = 1100) -> np.ndarray:
    h, w = frame_bgr.shape[:2]
    if w > max_width:
        frame_bgr = cv2.resize(frame_bgr, (max_width, int(h * max_width / w)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)


def show_frame(placeholder, frame_bgr: np.ndarray, caption: str | None = None) -> None:
    placeholder.image(to_display(frame_bgr), caption=caption, width="stretch")
