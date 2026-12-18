"""Draw zones, tracks, measurements and the active warning onto a frame (FR-11)."""
from __future__ import annotations

from typing import Dict, List

import cv2
import numpy as np

from ..geometry.zones import CrossingZones
from ..types import FrameResult, VehicleEstimate

# BGR colours
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
PERSON = (255, 170, 40)
MOTO = (40, 200, 255)
ZONE_CROSS = (0, 215, 255)
ZONE_WAIT = (230, 160, 60)
ZONE_APPROACH = (180, 180, 180)
LEVEL_COLOURS = {"NORMAL": (90, 170, 60), "CAUTION": (0, 165, 255), "HIGH": (40, 40, 230), "UNCERTAIN": (160, 90, 200)}
PED_STATE_COLOURS = {"WAITING": (0, 200, 255), "ENTERING": (0, 120, 255), "CROSSING": (40, 40, 230),
                     "EXITING": (200, 160, 0), "CLEAR": (90, 170, 60), "UNKNOWN": (160, 90, 200)}


def _label(img, text, org, colour, scale=0.5, thickness=1):
    (w, h), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    x, y = int(org[0]), int(org[1])
    y = max(y, h + 4)
    cv2.rectangle(img, (x, y - h - 4), (x + w + 4, y + base - 2), colour, -1)
    cv2.putText(img, text, (x + 2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, scale, BLACK, thickness, cv2.LINE_AA)


def draw_zones(img: np.ndarray, zones: CrossingZones, occupied: bool = False) -> None:
    overlay = img.copy()
    if zones.approach_area is not None:
        cv2.polylines(img, [zones.approach_area.as_int_points()], True, ZONE_APPROACH, 1, cv2.LINE_AA)
    for z in zones.waiting_areas:
        cv2.fillPoly(overlay, [z.as_int_points()], ZONE_WAIT)
    cv2.fillPoly(overlay, [zones.crossing.as_int_points()], (40, 40, 230) if occupied else ZONE_CROSS)
    cv2.addWeighted(overlay, 0.22, img, 0.78, 0, img)
    for z in zones.waiting_areas:
        cv2.polylines(img, [z.as_int_points()], True, ZONE_WAIT, 2, cv2.LINE_AA)
    cv2.polylines(img, [zones.crossing.as_int_points()], True, ZONE_CROSS, 2, cv2.LINE_AA)


def _vehicle_text(v: VehicleEstimate) -> str:
    if v.measurement_valid:
        m = f" m{v.stopping_margin_m:+.0f}" if v.stopping_margin_m is not None else ""
        return f"{v.speed_kmh:.0f}km/h {v.distance_m:.0f}m{m}"
    return "speed n/a" if "uncalibrated" in v.invalid_reason else "measuring..."


def annotate(frame: np.ndarray, result: FrameResult, zones: CrossingZones, show_hud: bool = True) -> np.ndarray:
    img = frame.copy()
    draw_zones(img, zones, occupied=result.pedestrian.occupied)
    veh: Dict[int, VehicleEstimate] = {v.track_id: v for v in result.vehicles}
    ped_states = {p.track_id: p.state for p in result.pedestrian.tracks}
    for t in result.tracks:
        x1, y1, x2, y2 = (int(round(v)) for v in t.bbox_xyxy)
        colour = PERSON if t.class_name == "person" else MOTO
        thick = 2 if t.is_visible else 1
        cv2.rectangle(img, (x1, y1), (x2, y2), colour, thick, cv2.LINE_AA)
        cv2.circle(img, (int(t.foot_px[0]), int(t.foot_px[1])), 3, colour, -1)
        label = f"{'ped' if t.class_name == 'person' else 'moto'} #{t.track_id} {t.confidence:.2f}"
        if t.class_name == "person" and t.track_id in ped_states:
            label += f" {ped_states[t.track_id]}"
        if not t.is_visible:
            label += " (lost)"
        _label(img, label, (x1, y1 - 2), colour)
        if t.track_id in veh:
            v = veh[t.track_id]
            arrow = {"approaching": "v", "receding": "^", "stationary": "=", "unknown": "?"}[v.direction]
            _label(img, f"{arrow} {_vehicle_text(v)}", (x1, y2 + 18), colour)
            if len(t.history) > 1:
                pts = np.array([p.foot_px for p in t.history], dtype=np.int32)
                cv2.polylines(img, [pts], False, colour, 1, cv2.LINE_AA)
    if show_hud:
        draw_hud(img, result)
    return img


def draw_hud(img: np.ndarray, r: FrameResult) -> None:
    h, w = img.shape[:2]
    lvl = LEVEL_COLOURS.get(r.risk.level, WHITE)
    cv2.rectangle(img, (0, 0), (w, 34), (25, 25, 25), -1)
    cv2.rectangle(img, (0, 0), (10, 34), lvl, -1)
    cv2.putText(img, f"{r.warning.code}: {r.warning.message}", (18, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, lvl, 2,
                cv2.LINE_AA)
    info = f"PED {r.pedestrian.state} | RISK {r.risk.level} | {r.fps:.1f} FPS"
    (tw, _), _ = cv2.getTextSize(info, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    cv2.putText(img, info, (w - tw - 10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE, 1, cv2.LINE_AA)
    notes: List[str] = []
    if not r.calibration_valid:
        notes.append(r.calibration_note)
    if r.simulation:
        notes.append("SIMULATION - synthetic scene, ground-truth detections")
    for i, n in enumerate(notes):
        _label(img, n, (8, h - 10 - 22 * i), (0, 200, 255), 0.5)
