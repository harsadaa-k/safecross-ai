"""Synthetic crossing scene used for reproducible demos and scenario tests.

SIMULATION ONLY. The scene is a rendered perspective view of a straight road
with a zebra crossing, generated from a known ground-plane geometry. Because
the true positions/speeds are known, it allows S1-S3 logic, speed-estimation
error and warning latency to be measured deterministically. It is NOT evidence
of real-world detection performance (see docs/test_results.md).

Ground coordinates (metres): X = lateral (0..7 = carriageway), Y = distance
from the camera-side kerb line along the road (motorcycles approach from
large Y toward the crossing at Y = 3..7).
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import cv2
import numpy as np

FRAME_W, FRAME_H = 1280, 720
FPS = 20.0

ROAD_X = (0.0, 7.0)
SIDEWALK_L = (-3.0, 0.0)
SIDEWALK_R = (7.0, 10.0)
CROSSING_Y = (3.0, 7.0)
ROAD_FAR_Y = 70.0
APPROACH_MAX_Y = 62.0

# Ground -> image correspondences defining the virtual camera.
_GROUND_REF = np.float32([[0, 0], [7, 0], [7, 50], [0, 50]])
_IMAGE_REF = np.float32([[380, 690], [900, 690], [690, 150], [590, 150]])
H_GROUND_TO_IMAGE = cv2.getPerspectiveTransform(_GROUND_REF, _IMAGE_REF)
H_IMAGE_TO_GROUND = np.linalg.inv(H_GROUND_TO_IMAGE)


def to_image(x: float, y: float) -> Tuple[float, float]:
    v = H_GROUND_TO_IMAGE @ np.array([x, y, 1.0])
    return float(v[0] / v[2]), float(v[1] / v[2])


def poly_to_image(points: Sequence[Tuple[float, float]]) -> List[List[float]]:
    return [[round(c, 1) for c in to_image(x, y)] for x, y in points]


def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def zones_config() -> Dict:
    """Crossing-zone configuration (image pixels) matching the synthetic scene."""
    return {
        "frame_size": [FRAME_W, FRAME_H],
        "description": "Synthetic demo scene. Redraw these polygons for a real camera view (Settings page).",
        "crossing": poly_to_image(rect(ROAD_X[0], ROAD_X[1], *CROSSING_Y)),
        "waiting_areas": {
            "left_kerb": poly_to_image(rect(-2.6, 0.0, 2.0, 8.0)),
            "right_kerb": poly_to_image(rect(7.0, 9.6, 2.0, 8.0)),
        },
        "approach_area": poly_to_image(rect(ROAD_X[0], ROAD_X[1], CROSSING_Y[1], APPROACH_MAX_Y)),
    }


def calibration_config() -> Dict:
    """Four kerb-line reference points (synthetic, exactly known)."""
    ground = [(0.0, 0.0), (7.0, 0.0), (7.0, 40.0), (0.0, 40.0)]
    return {
        "enabled": True,
        "method": "homography",
        "status": "synthetic",
        "frame_size": [FRAME_W, FRAME_H],
        "image_points": poly_to_image(ground),
        "ground_points": [list(p) for p in ground],
        "notes": ("Synthetic scene: reference points are exact. For a real site, mark 4+ points on the road surface "
                  "(e.g. kerb corners of the crossing and a point 20-40 m upstream), measure them with a tape/wheel "
                  "and enter the pixel positions from a frame of the fixed camera. See docs/calibration_guide.md."),
    }


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def _fill(img, ground_poly, colour):
    pts = np.array([to_image(x, y) for x, y in ground_poly], dtype=np.int32)
    cv2.fillPoly(img, [pts], colour, cv2.LINE_AA)


def render_background() -> np.ndarray:
    img = np.zeros((FRAME_H, FRAME_W, 3), np.uint8)
    # sky / horizon band and buildings provide static texture (camera-motion check)
    img[:] = (205, 190, 170)
    rng = np.random.default_rng(7)
    for i in range(14):
        x0 = int(rng.integers(0, FRAME_W - 80))
        w = int(rng.integers(50, 160))
        h = int(rng.integers(40, 120))
        c = tuple(int(v) for v in rng.integers(90, 200, 3))
        cv2.rectangle(img, (x0, 150 - h), (x0 + w, 150), c, -1)
        for wy in range(150 - h + 8, 145, 18):
            for wx in range(x0 + 6, x0 + w - 10, 16):
                cv2.rectangle(img, (wx, wy), (wx + 7, wy + 9), (240, 230, 200), -1)
    _fill(img, rect(-30, 40, -5, ROAD_FAR_Y + 400), (95, 130, 100))      # verge
    _fill(img, rect(SIDEWALK_L[0], SIDEWALK_L[1], -5, ROAD_FAR_Y + 400), (175, 175, 170))
    _fill(img, rect(SIDEWALK_R[0], SIDEWALK_R[1], -5, ROAD_FAR_Y + 400), (175, 175, 170))
    _fill(img, rect(ROAD_X[0], ROAD_X[1], -5, ROAD_FAR_Y + 400), (70, 70, 72))
    # kerb lines
    for xk in (0.0, 7.0):
        _fill(img, rect(xk - 0.08, xk + 0.08, -5, ROAD_FAR_Y + 400), (220, 220, 220))
    # dashed centre line
    y = CROSSING_Y[1] + 2
    while y < ROAD_FAR_Y + 200:
        _fill(img, rect(3.42, 3.58, y, y + 3), (230, 230, 230))
        y += 6
    # stop line before the crossing (approach side)
    _fill(img, rect(3.5, 7.0, CROSSING_Y[1] + 1.5, CROSSING_Y[1] + 1.8), (235, 235, 235))
    # zebra stripes (run along the road direction, spaced across it)
    x = 0.25
    while x < 7.0:
        _fill(img, rect(x, min(x + 0.5, 6.9), CROSSING_Y[0], CROSSING_Y[1]), (240, 240, 240))
        x += 1.0
    # texture noise on asphalt for realism
    noise = rng.normal(0, 4, img.shape).astype(np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return img


def object_bbox(kind: str, x: float, y: float) -> Tuple[float, float, float, float]:
    """Pixel bounding box of an object standing at ground point (x, y)."""
    half_w, height = (0.3, 1.75) if kind == "person" else (0.45, 1.6)
    fx, fy = to_image(x, y)
    lx, _ = to_image(x - half_w, y)
    rx, _ = to_image(x + half_w, y)
    px_per_m = (rx - lx) / (2 * half_w)
    h = height * px_per_m
    return (lx, fy - h, rx, fy)


def draw_object(img: np.ndarray, kind: str, bbox, colour, phase: float = 0.0) -> None:
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1
    if w < 2 or h < 2:
        return
    cx = (x1 + x2) / 2
    if kind == "person":
        head_r = max(1, int(w * 0.28))
        cv2.circle(img, (int(cx), int(y1 + head_r + 1)), head_r, (120, 170, 220), -1, cv2.LINE_AA)
        cv2.rectangle(img, (int(x1 + w * 0.15), int(y1 + h * 0.18)), (int(x2 - w * 0.15), int(y1 + h * 0.6)), colour, -1)
        swing = np.sin(phase) * w * 0.25
        for s in (-1, 1):
            cv2.line(img, (int(cx + s * w * 0.12), int(y1 + h * 0.6)), (int(cx + s * swing), int(y2)), (60, 50, 40),
                     max(1, int(w * 0.14)), cv2.LINE_AA)
    else:  # motorcycle seen head-on with rider
        r = max(1, int(w * 0.2))
        cv2.ellipse(img, (int(cx), int(y2 - r)), (max(1, int(w * 0.12)), r), 0, 0, 360, (20, 20, 20), -1)
        cv2.rectangle(img, (int(x1 + w * 0.1), int(y1 + h * 0.45)), (int(x2 - w * 0.1), int(y2 - h * 0.2)), colour, -1)
        cv2.circle(img, (int(cx), int(y1 + h * 0.5)), max(1, int(w * 0.09)), (200, 240, 255), -1)  # headlight
        cv2.rectangle(img, (int(x1 + w * 0.25), int(y1 + h * 0.15)), (int(x2 - w * 0.25), int(y1 + h * 0.48)),
                      (50, 50, 140), -1)  # rider torso
        cv2.circle(img, (int(cx), int(y1 + h * 0.1)), max(1, int(w * 0.18)), (30, 30, 30), -1)  # helmet
