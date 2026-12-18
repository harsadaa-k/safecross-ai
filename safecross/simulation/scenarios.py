"""Scripted synthetic scenarios S1-S4 with ground truth (SIMULATION ONLY).

Each scenario is a list of actors whose ground-plane positions are simulated
with simple kinematics at the video frame rate. ``render_scenario`` turns them
into frames plus an annotation dict holding per-frame boxes, true positions and
true speeds, plus the warnings the scenario is expected to produce.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

from . import scene

DT = 1.0 / scene.FPS


@dataclass
class ActorTrack:
    gt_id: int
    kind: str                          # "person" | "motorcycle"
    colour: Tuple[int, int, int]
    states: Dict[int, Tuple[float, float, float]] = field(default_factory=dict)  # frame -> (x, y, speed m/s)


def motorcycle(gt_id: int, t_start: float, v_kmh: float, lane_x: float = 5.2, y_start: float = 66.0,
               brake_at_y: Optional[float] = None, decel: float = 4.0, resume_t: Optional[float] = None,
               resume_accel: float = 1.5, resume_kmh: float = 25.0, duration: float = 60.0,
               colour=(40, 40, 200)) -> ActorTrack:
    a = ActorTrack(gt_id, "motorcycle", colour)
    y, v = y_start, v_kmh / 3.6
    braking = False
    f = int(round(t_start * scene.FPS))
    t = t_start
    while t < duration and y > -6.0:
        a.states[f] = (lane_x, y, v)
        if brake_at_y is not None and not braking and y <= brake_at_y:
            braking = True
        if braking:
            if resume_t is not None and t >= resume_t:
                v = min(resume_kmh / 3.6, v + resume_accel * DT)
            else:
                v = max(0.0, v - decel * DT)
        y -= v * DT
        t += DT
        f += 1
    return a


def pedestrian(gt_id: int, t_start: float, start: Tuple[float, float], plan: Sequence[Tuple], duration: float = 60.0,
               colour=(200, 120, 30)) -> ActorTrack:
    """plan items: ("wait", seconds) | ("walk", (x, y), speed_mps)."""
    a = ActorTrack(gt_id, "person", colour)
    x, y = start
    f = int(round(t_start * scene.FPS))
    t = t_start
    for step in plan:
        if step[0] == "wait":
            end = t + step[1]
            while t < end and t < duration:
                a.states[f] = (x, y, 0.0)
                t += DT
                f += 1
        else:
            (tx, ty), sp = step[1], step[2]
            while t < duration:
                dx, dy = tx - x, ty - y
                d = math.hypot(dx, dy)
                a.states[f] = (x, y, sp)
                if d < sp * DT:
                    x, y = tx, ty
                    break
                x += dx / d * sp * DT
                y += dy / d * sp * DT
                t += DT
                f += 1
    return a


@dataclass
class Scenario:
    name: str
    title: str
    duration_s: float
    actors: List[ActorTrack]
    expect_include: List[str]
    expect_exclude: List[str]
    description: str


def s3_speeding(offset: float = 0.0, id0: int = 1) -> Scenario:
    return Scenario(
        "s3_speeding_empty", "S3 - Speeding approach, crossing empty", 17.0,
        [motorcycle(id0, offset + 0.5, 60.0, duration=offset + 17.0),
         motorcycle(id0 + 1, offset + 6.0, 22.0, lane_x=4.6, duration=offset + 17.0, colour=(30, 120, 30))],
        ["SPEED_CAUTION", "CLEAR"], ["CROSSING_OCCUPIED", "ADVANCE_CAUTION"],
        "Rider at ~60 km/h with nobody at the crossing (SPEED_CAUTION expected), followed by a rider at ~22 km/h "
        "(below the 30 km/h criterion: no warning expected).")


def s1_waiting(offset: float = 0.0, id0: int = 1) -> Scenario:
    d = offset + 21.0
    return Scenario(
        "s1_pedestrian_waiting", "S1 - Pedestrian waiting, rider approaching", 21.0,
        [pedestrian(id0, offset + 0.0, (-2.2, 10.0), [("walk", (-1.0, 5.0), 1.3), ("wait", 8.5),
                                                       ("walk", (8.4, 5.0), 1.3), ("walk", (9.2, 14.0), 1.3)],
                    duration=d),
         motorcycle(id0 + 1, offset + 3.5, 42.0, duration=d)],
        ["ADVANCE_CAUTION", "CLEAR"], ["CROSSING_OCCUPIED", "SPEED_CAUTION"],
        "Pedestrian walks to the kerb and waits while a rider approaches at ~42 km/h (ADVANCE_CAUTION expected). "
        "After the rider has passed the pedestrian crosses with no vehicle present (no warning expected).")


def s2_crossing(offset: float = 0.0, id0: int = 1) -> Scenario:
    d = offset + 20.0
    return Scenario(
        "s2_pedestrian_crossing", "S2 - Pedestrian crossing, rider approaching", 20.0,
        [pedestrian(id0, offset + 0.0, (-1.0, 5.2), [("wait", 1.0), ("walk", (8.3, 5.2), 1.2),
                                                      ("walk", (9.3, 15.0), 1.3)], duration=d),
         motorcycle(id0 + 1, offset + 0.5, 45.0, brake_at_y=33.0, decel=4.0, resume_t=offset + 10.5, duration=d)],
        ["CROSSING_OCCUPIED", "CLEAR"], ["SPEED_CAUTION"],
        "Pedestrian crosses while a rider approaches at ~45 km/h; the estimated stopping margin becomes insufficient "
        "(CROSSING_OCCUPIED, HIGH expected). The rider brakes, stops, and moves off slowly once the pedestrian has "
        "left the crossing.")


def demo_all() -> Scenario:
    parts = [s3_speeding(0.0, 1), s1_waiting(17.0, 10), s2_crossing(38.0, 20)]
    return Scenario(
        "demo_all_scenarios", "Demo - S3, S1, S2 and S4 in sequence", 58.0,
        [a for p in parts for a in p.actors],
        ["SPEED_CAUTION", "ADVANCE_CAUTION", "CROSSING_OCCUPIED", "CLEAR"], [],
        "Concatenation of the S3, S1 and S2 scenarios; every active warning must return to CLEAR (S4).")


ALL_SCENARIOS = {f.__name__: f for f in (s1_waiting, s2_crossing, s3_speeding)}


def build_all() -> List[Scenario]:
    return [s1_waiting(), s2_crossing(), s3_speeding(), demo_all()]


# --------------------------------------------------------------------------
def frame_objects(sc: Scenario, frame: int, rng: np.random.Generator, jitter_px: float = 1.0,
                  miss_prob: float = 0.04) -> List[Dict]:
    objs = []
    for a in sc.actors:
        st = a.states.get(frame)
        if st is None:
            continue
        x, y, v = st
        if y > scene.APPROACH_MAX_Y + 8:  # too far away to be detectable
            continue
        x1, y1, x2, y2 = scene.object_bbox(a.kind, x, y)
        if y1 >= scene.FRAME_H - 4 or (y2 - y1) < 10:
            continue
        j = rng.normal(0, jitter_px * max(1.0, (x2 - x1) / 40.0), 4)
        bbox = [x1 + j[0], y1 + j[1], x2 + j[2], y2 + j[3]]
        bbox = [float(np.clip(bbox[0], 0, scene.FRAME_W - 1)), float(np.clip(bbox[1], 0, scene.FRAME_H - 1)),
                float(np.clip(bbox[2], 0, scene.FRAME_W - 1)), float(np.clip(bbox[3], 0, scene.FRAME_H - 1))]
        objs.append({
            "gt_id": a.gt_id,
            "class_name": a.kind,
            "bbox_xyxy": [round(b, 2) for b in bbox],
            "true_bbox_xyxy": [round(b, 2) for b in (x1, y1, x2, y2)],
            "ground_xy": [round(x, 3), round(y, 3)],
            "speed_kmh": round(v * 3.6, 2),
            "confidence": round(float(rng.uniform(0.55, 0.95)), 3),
            "detected": bool(rng.random() >= miss_prob),
        })
    return objs


def render_scenario(sc: Scenario, seed: int = 42) -> Iterator[Tuple[np.ndarray, Dict]]:
    """Yield (frame, frame_annotation) for every frame of the scenario."""
    import cv2  # local: keep module importable without cv2 for docs tools

    rng = np.random.default_rng(seed)
    bg = scene.render_background()
    n = int(round(sc.duration_s * scene.FPS))
    for f in range(n):
        img = bg.copy()
        objs = frame_objects(sc, f, rng)
        # draw far objects first so near ones overlap them
        for o in sorted(objs, key=lambda o: o["true_bbox_xyxy"][3]):
            actor = next(a for a in sc.actors if a.gt_id == o["gt_id"])
            scene.draw_object(img, o["class_name"], o["true_bbox_xyxy"], actor.colour, phase=f * 0.6)
        cv2.putText(img, "SIMULATION - synthetic scene", (scene.FRAME_W - 300, scene.FRAME_H - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        yield img, {"frame": f, "t": round(f / scene.FPS, 3), "objects": objs}


def annotation_header(sc: Scenario) -> Dict:
    return {
        "video": sc.name + ".mp4",
        "title": sc.title,
        "synthetic": True,
        "licence": "Generated by scripts/generate_sample_videos.py - free to use (no real people or footage).",
        "fps": scene.FPS,
        "frame_size": [scene.FRAME_W, scene.FRAME_H],
        "description": sc.description,
        "expected": {"include_warnings": sc.expect_include, "exclude_warnings": sc.expect_exclude},
        "zones": scene.zones_config(),
        "calibration": scene.calibration_config(),
    }
