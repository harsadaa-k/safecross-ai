"""Multi-object tracker producing temporary track IDs (FR-03).

A lightweight IoU + centroid tracker with optimal (Hungarian) assignment per
class. Track IDs are temporary integers that only link detections across
nearby frames; they carry no identity and are never stored with imagery.

Tracks are *tentative* until ``min_hits`` matches, may *coast* for
``max_lost_frames`` without a detection (brief occlusion/missed detection)
and are then removed. A reacquired object simply receives a new ID.

Association uses a constant-velocity prediction of each track and a gate that scales with
the box size (``gate_scale`` x box size, clamped to ``min_gate_px``..``max_centroid_distance_px``),
plus a box-size consistency check. A fixed pixel gate let small, distant tracks jump to a
neighbouring object in dense traffic (e.g. a queue of scooters), and the speed fit then read
the jump as motion.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..types import Detection, Track, TrackPoint
from .track_history import trim_history


def iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def centroid(b):
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)


def foot(b):
    return ((b[0] + b[2]) / 2.0, float(b[3]))


class Tracker:
    def __init__(self, iou_threshold: float = 0.2, max_centroid_distance_px: float = 120.0, min_hits: int = 3,
                 max_lost_frames: int = 12, history_seconds: float = 3.0, gate_scale: float = 1.5,
                 min_gate_px: float = 25.0, max_size_ratio: float = 3.0):
        self.iou_threshold = iou_threshold
        self.max_dist = max_centroid_distance_px
        self.gate_scale = gate_scale
        self.min_gate = min_gate_px
        self.max_size_ratio = max_size_ratio
        self.min_hits = min_hits
        self.max_lost = max_lost_frames
        self.history_seconds = history_seconds
        self._tracks: Dict[int, Track] = {}
        self._next_id = 1

    @classmethod
    def from_config(cls, cfg: Dict) -> "Tracker":
        return cls(
            iou_threshold=cfg.get("iou_threshold", 0.2),
            max_centroid_distance_px=cfg.get("max_centroid_distance_px", 120),
            min_hits=cfg.get("min_hits", 3),
            max_lost_frames=cfg.get("max_lost_frames", 12),
            history_seconds=cfg.get("history_seconds", 3.0),
            gate_scale=cfg.get("gate_scale", 1.5),
            min_gate_px=cfg.get("min_gate_px", 25.0),
            max_size_ratio=cfg.get("max_size_ratio", 3.0),
        )

    def reset(self) -> None:
        self._tracks.clear()
        self._next_id = 1

    @property
    def tracks(self) -> List[Track]:
        return list(self._tracks.values())

    @staticmethod
    def _predict(trk: Track, ts: float):
        """Constant-velocity prediction of the track centroid at ``ts`` (from the last ~0.5 s)."""
        h = [p for p in trk.history if p.timestamp_s >= trk.timestamp_s - 0.5]
        c = trk.centroid_px
        if len(h) < 2 or h[-1].timestamp_s - h[0].timestamp_s <= 0:
            return c
        dt = h[-1].timestamp_s - h[0].timestamp_s
        vx = (h[-1].centroid_px[0] - h[0].centroid_px[0]) / dt
        vy = (h[-1].centroid_px[1] - h[0].centroid_px[1]) / dt
        ahead = min(max(0.0, ts - trk.timestamp_s), 1.0)
        return (c[0] + vx * ahead, c[1] + vy * ahead)

    def _cost(self, trk: Track, det: Detection, ts: float) -> float:
        b = det.bbox_xyxy
        ov = iou(trk.bbox_xyxy, b)
        px, py = self._predict(trk, ts)
        c2 = centroid(b)
        dist = float(np.hypot(px - c2[0], py - c2[1]))
        tw, th = trk.bbox_xyxy[2] - trk.bbox_xyxy[0], trk.bbox_xyxy[3] - trk.bbox_xyxy[1]
        dw, dh = b[2] - b[0], b[3] - b[1]
        # Gate scales with the object's size; coasting tracks get a little more room.
        size = max(tw, th, dw, dh)
        gate = min(self.max_dist, max(self.min_gate, self.gate_scale * size)) * (1 + 0.05 * min(trk.lost_frames, 10))
        ratio = max(tw * th, 1e-6) / max(dw * dh, 1e-6)
        if ratio > self.max_size_ratio or ratio < 1.0 / self.max_size_ratio:
            return 1e6
        if ov < self.iou_threshold and dist > gate:
            return 1e6
        return (1.0 - ov) + dist / gate

    def update(self, detections: List[Detection], timestamp_s: float) -> List[Track]:
        """Associate detections with tracks; return confirmed tracks (visible or coasting)."""
        unmatched_dets = set(range(len(detections)))
        for cls_name in {d.class_name for d in detections} | {t.class_name for t in self._tracks.values()}:
            trk_ids = [tid for tid, t in self._tracks.items() if t.class_name == cls_name]
            det_ids = [i for i in unmatched_dets if detections[i].class_name == cls_name]
            matched_trk = set()
            if trk_ids and det_ids:
                cost = np.array([[self._cost(self._tracks[t], detections[d], timestamp_s) for d in det_ids]
                                 for t in trk_ids])
                rows, cols = linear_sum_assignment(cost)
                for r, c in zip(rows, cols):
                    if cost[r, c] >= 1e6:
                        continue
                    self._apply(self._tracks[trk_ids[r]], detections[det_ids[c]], timestamp_s)
                    matched_trk.add(trk_ids[r])
                    unmatched_dets.discard(det_ids[c])
            for tid in trk_ids:
                if tid not in matched_trk:
                    self._tracks[tid].lost_frames += 1

        for i in unmatched_dets:
            self._spawn(detections[i], timestamp_s)

        for tid in [tid for tid, t in self._tracks.items() if t.lost_frames > self.max_lost or (not t.confirmed and t.lost_frames > 1)]:
            del self._tracks[tid]
        return [t for t in self._tracks.values() if t.confirmed]

    def _apply(self, trk: Track, det: Detection, ts: float) -> None:
        trk.bbox_xyxy = tuple(det.bbox_xyxy)
        trk.centroid_px = centroid(det.bbox_xyxy)
        trk.foot_px = foot(det.bbox_xyxy)
        trk.timestamp_s = ts
        trk.confidence = det.confidence
        trk.hits += 1
        trk.lost_frames = 0
        if trk.hits >= self.min_hits:
            trk.confirmed = True
        trk.history.append(TrackPoint(ts, trk.centroid_px, trk.foot_px, trk.bbox_xyxy))
        trk.history = trim_history(trk.history, ts, self.history_seconds)

    def _spawn(self, det: Detection, ts: float) -> None:
        trk = Track(
            track_id=self._next_id,
            class_name=det.class_name,
            bbox_xyxy=tuple(det.bbox_xyxy),
            centroid_px=centroid(det.bbox_xyxy),
            foot_px=foot(det.bbox_xyxy),
            timestamp_s=ts,
            confidence=det.confidence,
            hits=1,
            confirmed=self.min_hits <= 1,
        )
        trk.history.append(TrackPoint(ts, trk.centroid_px, trk.foot_px, trk.bbox_xyxy))
        self._tracks[trk.track_id] = trk
        self._next_id += 1
