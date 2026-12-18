"""Multi-object tracker producing temporary track IDs (FR-03).

A lightweight IoU + centroid tracker with optimal (Hungarian) assignment per
class. Track IDs are temporary integers that only link detections across
nearby frames; they carry no identity and are never stored with imagery.

Tracks are *tentative* until ``min_hits`` matches, may *coast* for
``max_lost_frames`` without a detection (brief occlusion/missed detection)
and are then removed. A reacquired object simply receives a new ID.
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
                 max_lost_frames: int = 12, history_seconds: float = 3.0):
        self.iou_threshold = iou_threshold
        self.max_dist = max_centroid_distance_px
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
        )

    def reset(self) -> None:
        self._tracks.clear()
        self._next_id = 1

    @property
    def tracks(self) -> List[Track]:
        return list(self._tracks.values())

    def _cost(self, trk: Track, det: Detection) -> float:
        ov = iou(trk.bbox_xyxy, det.bbox_xyxy)
        c1, c2 = trk.centroid_px, centroid(det.bbox_xyxy)
        dist = float(np.hypot(c1[0] - c2[0], c1[1] - c2[1]))
        # Allow larger jumps for large boxes and for tracks that coasted.
        size = max(trk.bbox_xyxy[2] - trk.bbox_xyxy[0], trk.bbox_xyxy[3] - trk.bbox_xyxy[1])
        gate = max(self.max_dist, size) * (1 + 0.25 * trk.lost_frames)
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
                cost = np.array([[self._cost(self._tracks[t], detections[d]) for d in det_ids] for t in trk_ids])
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
